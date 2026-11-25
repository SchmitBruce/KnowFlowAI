param(
    [switch]$SkipFrontend,
    # Browser smoke test stays opt-in: it reuses the system Edge/Chrome when
    # present, but a CI machine without either needs `playwright install
    # chromium` first, so it must not fail the default gate.
    [switch]$RunE2E
)

# Windows PowerShell 5.1 turns a native program's stderr into an ErrorRecord as
# soon as the caller redirects (`.\check.ps1 2>&1 | tee log.txt`). Under
# ErrorActionPreference = 'Stop' that makes a *passing* step fatal: `npm run
# build` prints a Browserslist "data is old" notice on stderr and the gate dies
# with NativeCommandError. Exit codes are the only contract for native tools, so
# keep this at Continue and check $LASTEXITCODE after every call instead.
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    $Python = "python"
}

Push-Location $Root
try {
    & $Python -m ruff check backend
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    & $Python -m mypy backend/app
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    # pytest puts its per-test directories under `%TEMP%\pytest-of-<user>`, which
    # is outside the repository and can be unusable: a stale run may leave it with
    # an ACL that denies even a directory listing (every tmp_path test then errors
    # with WinError 5), and a delete guard may refuse to wipe it at session start.
    # Both surface as an exception inside the first fixture, which reads like a
    # broken test rather than a broken environment.
    #
    # Pass PYTEST_BASETEMP to point the run at a fresh directory instead. Nothing
    # is set by default, so a healthy machine keeps pytest's normal layout.
    # Coverage matches the CI job, so a local pass means a green pipeline.
    $PytestArgs = @(
        "-m", "pytest",
        "--cov=app", "--cov-report=term-missing", "--cov-fail-under=85"
    )
    if ($env:PYTEST_BASETEMP) {
        $PytestArgs += "--basetemp=$($env:PYTEST_BASETEMP)"
    }
    & $Python @PytestArgs
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    if (-not $SkipFrontend) {
        Push-Location (Join-Path $Root "frontend")
        try {
            $env:CI = "true"
            npm run lint
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

            npm test -- --watchAll=false
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

            npm run build
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

            if ($RunE2E) {
                npm run test:e2e
                if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
            }
        }
        finally {
            Pop-Location
        }
    }
}
finally {
    Pop-Location
}

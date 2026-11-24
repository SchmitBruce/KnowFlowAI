param(
    [switch]$SkipFrontend,
    # Browser smoke test stays opt-in: it reuses the system Edge/Chrome when
    # present, but a CI machine without either needs `playwright install
    # chromium` first, so it must not fail the default gate.
    [switch]$RunE2E
)

$ErrorActionPreference = "Stop"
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

    & $Python -m pytest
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

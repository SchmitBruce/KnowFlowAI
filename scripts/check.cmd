@echo off
rem ---------------------------------------------------------------------------
rem Reason for this file: Windows ships with ExecutionPolicy = Restricted, so
rem `.\scripts\check.ps1` fails with "running scripts is disabled on this
rem system" (PSSecurityException / UnauthorizedAccess).
rem
rem The policy is a machine setting, not something a repository can change, and
rem changing it globally needs an admin shell. `-ExecutionPolicy Bypass` scopes
rem the bypass to this one process, which is the least invasive fix and is what
rem this wrapper does. It is ignored (and the gate still fails) only if a Group
rem Policy enforces AllSigned - in that case sign the script or run check.sh.
rem
rem Usage, same switches as the .ps1:
rem   scripts\check.cmd
rem   scripts\check.cmd -SkipFrontend
rem   scripts\check.cmd -RunE2E
rem ---------------------------------------------------------------------------
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0check.ps1" %*
exit /b %ERRORLEVEL%

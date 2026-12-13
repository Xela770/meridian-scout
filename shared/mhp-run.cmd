@echo off
rem mhp-run.cmd: run any MHP command with its API keys handed over from the vault.
rem Keys go into that one program's environment only: never on screen, never in a file.
rem Usage, from an agent folder (PowerShell or cmd):
rem   ..\shared\mhp-run.cmd .\.venv\Scripts\python.exe -m app.eval_entry --in cases.jsonl --out out.jsonl
rem Which keys: shared\keys.map. The vault: api-gateway (python -m api_gateway list shows names).
setlocal
if "%MHP_GATEWAY_PYTHON%"=="" set "MHP_GATEWAY_PYTHON=E:\770\app\api-gateway\.venv\Scripts\python.exe"
if not exist "%MHP_GATEWAY_PYTHON%" (
  echo mhp-run: api-gateway not found at %MHP_GATEWAY_PYTHON% 1>&2
  exit /b 2
)
"%MHP_GATEWAY_PYTHON%" -m api_gateway run --map "%~dp0keys.map" -- %*
exit /b %ERRORLEVEL%

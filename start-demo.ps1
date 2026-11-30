$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:CUFOOD_SQLITE = '1'
$env:DEBUG = '1'
$projectPython = if (Test-Path -LiteralPath '.venv\Scripts\python.exe') { '.\.venv\Scripts\python.exe' } else { 'python' }
& $projectPython manage.py migrate
if ($LASTEXITCODE -ne 0) { throw 'Migration failed. Install requirements-local.txt first.' }
& $projectPython manage.py seed_demo
if ($LASTEXITCODE -ne 0) { throw 'Demo setup failed.' }
Write-Host 'CU Food is available at http://127.0.0.1:8000'
& $projectPython manage.py runserver 127.0.0.1:8000

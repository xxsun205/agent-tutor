$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location $projectRoot
try {
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw 'uv not found. See the standard venv + pip alternative in README.md.'
    }
    # Keep build paths local; braces in Windows sandbox paths confuse setuptools.
    New-Item -ItemType Directory -Force tmp/build,tmp/userbase | Out-Null
    $env:TEMP = (Resolve-Path tmp/build).Path
    $env:TMP = $env:TEMP
    $env:PYTHONUSERBASE = (Resolve-Path tmp/userbase).Path
    if (-not (Test-Path .venv/Scripts/python.exe)) {
        uv --cache-dir .uv-cache venv --python python .venv
        if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
    }
    & .venv/Scripts/python.exe -c "import sys; assert sys.version_info >= (3,12), 'Python 3.12 or newer is required'"
    if ($LASTEXITCODE -ne 0) { throw 'Unsupported Python version.' }
    uv --cache-dir .uv-cache pip install --python .venv/Scripts/python.exe setuptools==84.2.1
    if ($LASTEXITCODE -ne 0) { throw 'Build dependency installation failed. Check the network.' }
    uv --cache-dir .uv-cache pip install --python .venv/Scripts/python.exe --no-build-isolation -e '.[dev]'
    if ($LASTEXITCODE -ne 0) { throw 'Project installation failed. Check the network.' }
    Write-Output 'Installed. Run: .\.venv\Scripts\python.exe -m agent_tutor index'
} finally {
    Pop-Location
}

# Windows installer: makes sure Python 3.10+ is there, then runs install.py. Options are passed on, see --help.
$ErrorActionPreference = 'Stop'

function Find-Python {
    $found = @(Get-Command py, python, python3 -ErrorAction SilentlyContinue | ForEach-Object { $_.Source })
    $found += @(Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
    foreach ($exe in $found) {
        # The Microsoft Store placeholder is also called python.exe, so test that it really runs.
        try {
            $out = & $exe -c "import sys; print(sys.executable if sys.version_info >= (3, 10) else '')" 2>$null
            if ($LASTEXITCODE -eq 0 -and $out) { return "$out".Trim() }
        } catch { }
    }
}

$python = Find-Python
if (-not $python) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        Write-Host 'Python 3.10+ is missing and winget is not available. Install Python from https://www.python.org and run this again.'
        exit 1
    }
    Write-Host '== Installing Python'
    winget install --id Python.Python.3.13 -e --source winget --accept-package-agreements --accept-source-agreements
    $python = Find-Python
    if (-not $python) {
        Write-Host 'Python was installed but not found yet. Open a new terminal and run this again.'
        exit 1
    }
}
& $python (Join-Path $PSScriptRoot 'install.py') @args
exit $LASTEXITCODE

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
$candidates = @('.\.venv\Scripts\python.exe')
$nodeCommand = Get-Command node -ErrorAction SilentlyContinue
if ($nodeCommand) {
    $bundleDir = (Get-Item $nodeCommand.Source).Directory.Parent.Parent.FullName
    $candidates += Join-Path $bundleDir 'python\python.exe'
}
$systemPython = Get-Command python -ErrorAction SilentlyContinue
if ($systemPython) { $candidates += $systemPython.Source }
foreach ($candidate in $candidates) {
    if (Test-Path -LiteralPath $candidate) {
        & $candidate -c 'import openpyxl,pypdf,reportlab' 2>$null
        if ($LASTEXITCODE -eq 0) {
            Write-Host 'Open http://127.0.0.1:8765/ in your browser. Press Ctrl+C here to stop the desk.'
            & $candidate run.py --with-worker
            exit $LASTEXITCODE
        }
    }
}
Write-Error 'Install the three Python packages listed in README.md, then run this launcher again.'


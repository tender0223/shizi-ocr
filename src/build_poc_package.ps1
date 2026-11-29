# Build zero-install POC package for Win7 testing
# Output: poc_package\ (folder) and shizi-poc-win7.zip
# All paths derived from $PSScriptRoot (ASCII-safe).
Add-Type -AssemblyName System.IO.Compression.FileSystem

$root  = Split-Path -Parent $PSScriptRoot                       # shizi-ocr-poc\
$dl    = Join-Path $root 'download'
$pkg   = Join-Path $root 'poc_package'
$rt    = Join-Path $pkg 'runtime'

if (Test-Path $pkg) { Write-Output "ERROR: $pkg already exists - remove it first."; exit 1 }
New-Item -ItemType Directory -Force -Path $rt | Out-Null

# 1. Extract embeddable python
[IO.Compression.ZipFile]::ExtractToDirectory((Join-Path $dl 'python-3.8.10-embed-amd64.zip'), $rt)

# 2. Enable site-packages in python38._pth
$pth = Join-Path $rt 'python38._pth'
[IO.File]::WriteAllText($pth, "python38.zip`r`n.`r`nLib\site-packages`r`n", (New-Object System.Text.ASCIIEncoding))

# 3. Extract all wheels into runtime\Lib\site-packages (wheel = zip container)
$site = Join-Path $rt 'Lib\site-packages'
New-Item -ItemType Directory -Force -Path $site | Out-Null
$wheels = Get-ChildItem $dl -Filter *.whl
foreach ($w in $wheels) {
    [IO.Compression.ZipFile]::ExtractToDirectory($w.FullName, $site)
    Write-Output ("wheel unpacked: {0}" -f $w.Name)
}

# 4. Copy VC++ runtime DLLs beside python.exe (avoids installing VC++ Redist on Win7)
foreach ($d in 'msvcp140.dll','vcruntime140.dll','vcruntime140_1.dll','concrt140.dll') {
    $s = Join-Path $env:windir "System32\$d"
    if (Test-Path $s) { Copy-Item $s $rt -Force; Write-Output ("vc dll copied: {0}" -f $d) }
    else { Write-Output ("vc dll missing on this machine: {0}" -f $d) }
}

# 5. Copy models / testimages / poc script
Copy-Item (Join-Path $root 'models') $pkg -Recurse -Force
Copy-Item (Join-Path $root 'testimages') $pkg -Recurse -Force
Copy-Item (Join-Path $root 'src\poc_ocr.py') $pkg -Force

# 6. Write run_poc.bat (relative paths only; UTF-8 output to file)
$bat = @(
'@echo off',
'cd /d %~dp0',
'set PYTHONIOENCODING=utf-8',
'echo ===== ShiZi OCR POC - Win7 test =====',
'runtime\python.exe poc_ocr.py --dir testimages --models models > poc_result.txt 2>&1',
'echo Done. Results saved to poc_result.txt (please send it back).',
'pause'
) -join "`r`n"
[IO.File]::WriteAllText((Join-Path $pkg 'run_poc.bat'), $bat, (New-Object System.Text.ASCIIEncoding))

# 7. Zip it
$zip = Join-Path $root 'shizi-poc-win7.zip'
if (Test-Path $zip) { Remove-Item $zip -Force }
[IO.Compression.ZipFile]::CreateFromDirectory($pkg, $zip)
Write-Output ("Package size: {0} MB" -f [math]::Round((Get-Item $zip).Length / 1MB, 1))
Write-Output ("ZIP: {0}" -f $zip)

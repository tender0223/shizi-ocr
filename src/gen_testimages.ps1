# Generate Chinese OCR POC test images (24bit BMP + metadata.json)
# Pure ASCII script; all paths derived from $PSScriptRoot to avoid encoding issues.
# Chinese sentences are loaded from testimages\sentences.txt (UTF-8) explicitly.
Add-Type -AssemblyName System.Drawing

$root     = Split-Path -Parent $PSScriptRoot          # shizi-ocr-poc\
$outDir   = Join-Path $root 'testimages'
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

$enc = New-Object System.Text.UTF8Encoding($false)
$sentences = [System.IO.File]::ReadAllLines((Join-Path $outDir 'sentences.txt'), $enc) | Where-Object { $_ -ne '' }

$fontFamily = 'Microsoft YaHei'
$sizesPx    = @(11, 13, 16, 21, 24, 32)
$themes     = @('light', 'dark')

function New-TestImage([int]$sizePx, [string]$theme, [int]$idx) {
    $w = 640; $h = 200
    $bmp = New-Object System.Drawing.Bitmap($w, $h)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    if ($theme -eq 'light') {
        $bg = [System.Drawing.Color]::White; $fg = [System.Drawing.Color]::Black
    } else {
        $bg = [System.Drawing.Color]::FromArgb(32,32,32); $fg = [System.Drawing.Color]::FromArgb(240,240,240)
    }
    $g.Clear($bg)
    $font = New-Object System.Drawing.Font($fontFamily, $sizePx, [System.Drawing.FontStyle]::Regular, [System.Drawing.GraphicsUnit]::Pixel)
    $brush = New-Object System.Drawing.SolidBrush($fg)
    $lines = @(); $y = 12
    foreach ($s in $sentences) {
        $sf = New-Object System.Drawing.StringFormat
        $sz = $g.MeasureString($s, $font, 600, $sf)
        $g.DrawString($s, $font, $brush, 12, $y)
        $lines += @{ text = $s; box = @(12, [int]$y, [int](12 + $sz.Width), [int]($y + $sizePx + 4)) }
        $y += [int]($sizePx + 12)
        if ($y + $sizePx + 6 -gt $h) { break }
    }
    $name = 't_{0}px_{1}_{2}.bmp' -f $sizePx, $theme, $idx
    $bmp.Save("$outDir\$name", [System.Drawing.Imaging.ImageFormat]::Bmp)
    $g.Dispose(); $bmp.Dispose()
    return @{ file = $name; lines = $lines }
}

$meta = @(); $i = 0
foreach ($sz in $sizesPx) {
    foreach ($th in $themes) {
        $i++
        $meta += New-TestImage -sizePx $sz -theme $th -idx $i
    }
}

# Append 2 blur-simulated images: draw at 50% size then upscale x2 with low-quality interpolation
foreach ($th in $themes) {
    $i++
    $w = 320; $h = 100
    $small = New-Object System.Drawing.Bitmap($w, $h)
    $g1 = [System.Drawing.Graphics]::FromImage($small)
    $g1.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    if ($th -eq 'light') { $bg = [System.Drawing.Color]::White; $fg = [System.Drawing.Color]::Black }
    else { $bg = [System.Drawing.Color]::FromArgb(32,32,32); $fg = [System.Drawing.Color]::FromArgb(240,240,240) }
    $g1.Clear($bg)
    $font = New-Object System.Drawing.Font($fontFamily, 8, [System.Drawing.FontStyle]::Regular, [System.Drawing.GraphicsUnit]::Pixel)
    $brush = New-Object System.Drawing.SolidBrush($fg)
    $lines = @(); $y = 6
    foreach ($s in $sentences) {
        $g1.DrawString($s, $font, $brush, 6, $y)
        $lines += @{ text = $s; box = @(12, [int]($y*2), [int](12 + $s.Length * 12), [int]($y*2 + 16)) }
        $y += 14
        if ($y + 10 -gt $h) { break }
    }
    $g1.Dispose()
    $big = New-Object System.Drawing.Bitmap(640, 200)
    $g2 = [System.Drawing.Graphics]::FromImage($big)
    $g2.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::Low
    $g2.DrawImage($small, 0, 0, 640, 200)
    $name = 't_blur_{0}_{1}.bmp' -f $th, $i
    $big.Save("$outDir\$name", [System.Drawing.Imaging.ImageFormat]::Bmp)
    $g2.Dispose(); $big.Dispose(); $small.Dispose()
    $meta += @{ file = $name; lines = $lines }
}

$json = ConvertTo-Json -InputObject $meta -Depth 4
[System.IO.File]::WriteAllText((Join-Path $outDir 'metadata.json'), $json, $enc)
Write-Output ("Generated: {0} images + metadata.json -> {1}" -f ($meta | Measure-Object).Count, $outDir)

$ErrorActionPreference = 'Stop'
$notice = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'EULA.txt') -Raw -Encoding UTF8
$license = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'LICENSE') -Raw -Encoding UTF8
$terms = $notice.TrimEnd() + "`r`n`r`n" + ('-' * 60) + "`r`n`r`n" + $license
$target = Join-Path $PSScriptRoot 'setup_license.txt'
[System.IO.File]::WriteAllText($target, $terms, [System.Text.UTF8Encoding]::new($true))
Write-Host "Prepared installer license: $target"

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$dest = Join-Path $PSScriptRoot 'dist'
New-Item -ItemType Directory -Force -Path $dest | Out-Null
$temp = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString())
$app = Join-Path $temp 'PMW'
New-Item -ItemType Directory -Path $app -Force | Out-Null
try {
    $runtime = Join-Path $temp 'python.zip'
    Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.13.12/python-3.13.12-embed-amd64.zip' -OutFile $runtime
    if ((Get-FileHash $runtime -Algorithm SHA256).Hash -ne '76f238f606250c87c6beac75dccd35ee99070a13490555936abb6cb64ecce3d0') {
        throw 'Unexpected Python download. Build stopped.'
    }
    Expand-Archive -LiteralPath $runtime -DestinationPath (Join-Path $app 'runtime')
    Copy-Item -Path 'Start-PMW.cmd','server.py','index.html','LICENSE.txt','README.md' -Destination $app
    Compress-Archive -Path $app -DestinationPath (Join-Path $dest 'PMW-Windows-x64.zip') -Force
} finally {
    Remove-Item -LiteralPath $temp -Recurse -Force
}

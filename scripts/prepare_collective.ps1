$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$fixtureRoot = Join-Path $projectRoot '.tools'
New-Item -ItemType Directory -Force $fixtureRoot | Out-Null
$fixtureRepo = Join-Path $fixtureRoot 'collective-git'
if (-not (Test-Path -LiteralPath $fixtureRepo)) {
    git clone --no-checkout https://github.com/DOUAEM449/MSOA-E-com-Microservices.git $fixtureRepo
    if ($LASTEXITCODE -ne 0) { throw 'Collective clone failed' }
}
$archivePath = Join-Path $fixtureRoot 'collective-lab9.zip'
git -C $fixtureRepo archive --format=zip --output=$archivePath 73a76dc services/auth services/orders services/api-gateway
if ($LASTEXITCODE -ne 0) { throw 'Fixture archive failed' }
Expand-Archive -LiteralPath $archivePath -DestinationPath (Join-Path $fixtureRoot 'collective') -Force
Write-Output 'Collective fixtures pinned to 73a76dc; no modification to collective branches'

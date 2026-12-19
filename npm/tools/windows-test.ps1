$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$base = Split-Path $PSScriptRoot
$version = (Get-Content "$base/package.json" -Raw | ConvertFrom-Json).version
$pack = "$base/dist/poe2-skills-$version.tgz"
if (!(Test-Path $pack)) { throw "Missing package" }
$test = Join-Path $env:TEMP ("poe2-" + [guid]::NewGuid())
$env:USERPROFILE = Join-Path $test "Test 玩家"
$env:HOME = $env:USERPROFILE
$env:npm_config_cache = Join-Path $test "npm-cache"
$env:npm_config_audit = 'false'
$env:npm_config_update_notifier = 'false'
New-Item -ItemType Directory "$env:USERPROFILE/.claude" -Force | Out-Null
Copy-Item "$base/ocr/check.png" "$env:USERPROFILE/面板 查数.png"
Set-Location $env:USERPROFILE
$packageArgs = @("--package=$pack")
if ($env:TEST_REGISTRY -eq 'true') {
    $latest = (npm.cmd view poe2-skills@latest version --prefer-online).Trim()
    if ($latest -ne $version) { throw "Unexpected npm latest $latest" }
    $download = npm.cmd pack "poe2-skills@$version" --silent --ignore-scripts
    if ((Get-FileHash $download).Hash -ne (Get-FileHash $pack).Hash) { throw "Registry mismatch" }
    Write-Output "Verified public npm package $latest"
    $packageArgs = @()
}
function Invoke-Lite {
    $result = & npx.cmd --yes @packageArgs poe2-skills @args
    if ($LASTEXITCODE -ne 0) { throw "npx failed: $result" }
    $result | ConvertFrom-Json
}
node -p "process.platform+' '+process.arch+' '+process.version"
$install = Invoke-Lite --json
if (!$install.ok -or $install.platform -ne 'win32-x64' -or $install.ocr -notmatch 'OCR OK' -or $install.skills -ne 12) { throw "Setup failure" }
$install | Select-Object version,platform,skills,pob,ocr
$env:npm_config_offline = 'true'
$doctor = Invoke-Lite doctor --json
if ($doctor.changes -ne 0 -or !$doctor.ok) { throw "Doctor failure" }
$fire = Invoke-Lite ocr --image "面板 查数.png" --save panel --set 1 --query 火抗
$cold = Invoke-Lite ocr --recall panel --set 1 --query 混抗
if ($fire.source -ne 'tesseract-wasm/chi_sim+eng' -or $fire.hits[0].text -notmatch '\+73%' -or $cold.hits[0].text -notmatch '\+24%') { throw "OCR mismatch" }
$fire.hits[0].text
$cold.hits[0].text
if ((Invoke-Lite ocr --forget panel --set 1).deleted -ne 1) { throw "Snapshot deletion" }
$model = "$env:USERPROFILE/.poe2-skills/runtime/$version/ocr/chi_sim.traineddata.gz"
Move-Item $model "$model.backup"
$broken = & npx.cmd --yes @packageArgs poe2-skills doctor --json 2>&1
if ($LASTEXITCODE -eq 0 -or "$broken" -notmatch 'OCR') { throw "Missing data went undetected" }
$repair = Invoke-Lite --json
if ($repair.ocr -notmatch 'OCR OK' -or $repair.changes -ne 0 -or (Get-FileHash $model).Hash -ne (Get-FileHash "$model.backup").Hash) { throw "Repair failure" }
Write-Output 'PASS Windows bilingual OCR, offline recall, deletion, doctor and repair'

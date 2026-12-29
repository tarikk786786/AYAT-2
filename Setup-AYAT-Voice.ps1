# Explicit owner-run portable Windows x64 setup. Does not elevate privileges, modify PATH,
# disable security policies, fetch credentials, install a paid service or auto-start on boot.
param([ValidateSet('Install','Check','Run')][string]$Action='Install')
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$project=$PSScriptRoot
if ($env:OS -ne 'Windows_NT' -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { throw 'Windows x64 is required for this setup. ARM64 and Linux are not supported by this launcher.' }
$principal=New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Run AYAT as your normal Windows user, not as Administrator.' }
$manifest=Get-Content -LiteralPath (Join-Path $project 'host\voice-runtime-manifest.json') -Raw | ConvertFrom-Json
$root=Join-Path $env:LOCALAPPDATA 'AYAT\VoiceRuntime-Rev20'
$cache=Join-Path $root 'downloads'
$models=Join-Path $root 'models'
$ps=Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
function HashMatches([string]$Path,[string]$Hash) {
 return ((Test-Path -LiteralPath $Path -PathType Leaf) -and ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ieq $Hash))
}
function DownloadChecked([string]$Url,[string]$Path,[string]$Hash) {
 if ($Hash -notmatch '^[a-fA-F0-9]{64}$') { throw 'Publisher SHA256 missing or malformed; no download installation.' }
 if (HashMatches $Path $Hash) { Write-Host "Verified cached file: $([IO.Path]::GetFileName($Path))"; return }
 if (Test-Path -LiteralPath $Path) { throw "Existing file does not match publisher checksum: $Path. Move it aside manually." }
 $part="$Path.partial"
 if (Test-Path -LiteralPath $part) { Remove-Item -LiteralPath $part -Force }
 Write-Host "Downloading $([IO.Path]::GetFileName($Path)) from approved publisher..."
 & curl.exe --fail --location --proto '=https' --proto-redir '=https' --retry 2 --connect-timeout 20 --max-time 3600 --output $part $Url
 if ($LASTEXITCODE -ne 0 -or -not (HashMatches $part $Hash)) { throw "Download or checksum failed: $part. No executable started." }
 Move-Item -LiteralPath $part -Destination $Path
}
function PublisherAsset($Entry) {
 $api="https://api.github.com/repos/$($Entry.repo)/releases/tags/$($Entry.tag)"
 $release=Invoke-RestMethod -Uri $api -Headers @{'User-Agent'='AYAT-Voice-Setup';'Accept'='application/vnd.github+json'} -TimeoutSec 30
 $asset=@($release.assets | Where-Object { $_.name -ceq $Entry.name })
 $expected="https://github.com/$($Entry.repo)/releases/download/$($Entry.tag)/$($Entry.name)"
 if ($release.tag_name -cne $Entry.tag -or $asset.Count -ne 1 -or $asset[0].browser_download_url -cne $expected -or $asset[0].digest -notmatch '^sha256:([a-fA-F0-9]{64})$') { throw "Pinned release asset/digest unavailable: $($Entry.repo) $($Entry.tag). Stop; do not substitute an unknown build." }
 return @{Url=$expected; Sha=$asset[0].digest.Substring(7)}
}
function RuntimeFiles([string]$Directory) {
 $items=@(Get-ChildItem -LiteralPath $Directory -Recurse -File | Where-Object { $_.Name -cnotin @('.archive-sha256','.runtime-files.json') })
 return @($items | ForEach-Object { [PSCustomObject]@{path=$_.FullName.Substring($Directory.Length+1);sha256=(Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()} } | Sort-Object path)
}
function CheckRuntime([string]$Directory) {
 $receipt=Join-Path $Directory '.runtime-files.json'
 if (!(Test-Path -LiteralPath $receipt -PathType Leaf)) { throw "Missing runtime file integrity receipt: $Directory" }
 $expected=@(Get-Content -LiteralPath $receipt -Raw | ConvertFrom-Json)
 $actual=@(RuntimeFiles $Directory)
 if ($expected.Count -ne $actual.Count -or $actual.Count -eq 0) { throw "Runtime file count mismatch: $Directory" }
 for($i=0;$i -lt $actual.Count;$i++){
  if ($actual[$i].path -cne $expected[$i].path -or $actual[$i].sha256 -cne $expected[$i].sha256) { throw "Runtime file integrity check failed: $Directory" }
 }
}
function ExtractChecked($Entry,[string]$Name,[string]$Url,[string]$Hash) {
 $zip=Join-Path $cache $Entry.name
 DownloadChecked $Url $zip $Hash
 $dest=Join-Path $root $Name
 if (Test-Path -LiteralPath $dest) {
  $marker=Join-Path $dest '.archive-sha256'
  if (!(Test-Path -LiteralPath $marker -PathType Leaf) -or ((Get-Content -LiteralPath $marker -Raw).Trim() -ine $Hash)) { throw "Existing runtime has no matching receipt: $dest. Move it aside manually." }
 } else {
  $stage=Join-Path $root ($Name+'.stage-'+[Guid]::NewGuid().ToString('N'))
  Expand-Archive -LiteralPath $zip -DestinationPath $stage
  $bins=@(Get-ChildItem -LiteralPath $stage -Recurse -File -Filter $Entry.binary)
  if ($bins.Count -ne 1) { throw "Expected one $($Entry.binary), got $($bins.Count). Runtime not promoted." }
  ConvertTo-Json -InputObject @(RuntimeFiles $stage) -Depth 3 | Set-Content -LiteralPath (Join-Path $stage '.runtime-files.json') -Encoding UTF8
  Set-Content -LiteralPath (Join-Path $stage '.archive-sha256') -Value $Hash -Encoding ASCII
  Move-Item -LiteralPath $stage -Destination $dest
 }
 CheckRuntime $dest
 $binary=@(Get-ChildItem -LiteralPath $dest -Recurse -File -Filter $Entry.binary)
 if ($binary.Count -ne 1) { throw "Missing/ambiguous runtime binary: $($Entry.binary)" }
 return $binary[0].FullName
}
function FindRuntime([string]$Folder,[string]$Binary) {
 $dir=Join-Path $root $Folder
 if (!(Test-Path -LiteralPath (Join-Path $dir '.archive-sha256') -PathType Leaf)) { throw "Missing setup: $Folder. Run Install-AYAT-Voice.cmd first." }
 CheckRuntime $dir
 $b=@(Get-ChildItem -LiteralPath $dir -Recurse -File -Filter $Binary)
 if ($b.Count -ne 1) { throw "Missing/ambiguous binary: $Binary. Run setup again after fixing the cache." }
 return $b[0].FullName
}
function ShowVoices {
 Add-Type -AssemblyName System.Speech
 $speaker=New-Object System.Speech.Synthesis.SpeechSynthesizer
 try {
  $all=@($speaker.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Gender.ToString() -ceq 'Female' })
  foreach ($lang in @('hi-IN','ur-IN','en-IN')) {
   $voices=@($all | Where-Object { $_.VoiceInfo.Culture.Name -ceq $lang } | ForEach-Object { $_.VoiceInfo.Name })
   if ($voices.Count -eq 0) { Write-Warning "No exact local female $lang voice visible to System.Speech. Voice mode for this locale is BLOCKED." }
   else { Write-Host "Available female $lang : $($voices -join ', ')" -ForegroundColor Green }
  }
  if (@($all | Where-Object { $_.VoiceInfo.Culture.Name -cin @('hi-IN','ur-IN','en-IN') }).Count -eq 0) { Write-Warning 'No supported female SAPI voice installed. Add Hindi or Indian English in Windows Speech settings.' }
 } finally { $speaker.Dispose() }
}
if ($Action -eq 'Install') {
 Write-Host 'AYAT voice-only runtime: installs Node and multilingual speech recognition, plus optional Windows female voices. Reserve at least 1 GB free. No text LLM, model server, account or API key.'
 Write-Host 'This installs user-local runtime files, not system-wide programs; Windows voice installation is performed through Settings.'
 if ((Read-Host 'Type INSTALL to download the pinned voice runtime and STT weights') -cne 'INSTALL') { Write-Host 'Cancelled; nothing installed.'; exit 0 }
 $drive=Get-PSDrive -Name ([IO.Path]::GetPathRoot($root).Substring(0,1))
 if ($drive.Free -lt 1GB) { throw 'At least 1 GB free disk required for voice setup.' }
 New-Item -ItemType Directory -Path $cache,$models -Force | Out-Null
 $ProgressPreference='SilentlyContinue'
 $node=ExtractChecked $manifest.node 'node' $manifest.node.url $manifest.node.sha256
 $entry=$manifest.whisper
 $asset=PublisherAsset $entry
 $null=ExtractChecked $entry 'whisper' $asset.Url $asset.Sha
 $entry=$manifest.sttModel
 DownloadChecked $entry.url (Join-Path $models $entry.name) $entry.sha256
 & $node --version
 if ($LASTEXITCODE -ne 0) { throw 'Portable Node failed to start.' }
 ShowVoices
 Write-Host 'Voice runtime files and STT weights downloaded and checksum verified. Physical microphone, transcription and synthesis still need the local test. No conversational model installed.'
 Write-Host 'To add supported Windows voices: Win+Ctrl+N > Add legacy voices > Manage voices > Add voices > Hindi / English (India).'
 if ((Read-Host 'Type VOICES to open Windows Speech settings now, or Enter to finish') -ceq 'VOICES') { Start-Process 'ms-settings:speech' }
 exit 0
}
$node=FindRuntime 'node' $manifest.node.binary
$whisper=FindRuntime 'whisper' $manifest.whisper.binary
$stt=Join-Path $models $manifest.sttModel.name
if (!(HashMatches $stt $manifest.sttModel.sha256)) { throw 'Speech recognition weight checksum failed. Install verified STT files first.' }
ShowVoices
& $node --version
if ($LASTEXITCODE -ne 0) { throw 'Node failed.' }
if ($Action -eq 'Check') { Write-Host 'Speech runtime and recognition weights found. This is not physical voice acceptance. No LLM needed for voice diagnostics.'; exit 0 }
Push-Location $project
try {
 Write-Host 'Starting voice-only AYAT. Open the printed local URL and enter the temporary owner fixture token.'
 Write-Host 'Voice recording, reviewed transcription, and selected Windows speech can be tested. Conversation requires a separately authorized model connection.'
 & $node virtual/main.mjs --desktop --owner-local-stt $whisper $stt --owner-windows-tts $ps
 if ($LASTEXITCODE -ne 0) { throw 'AYAT controller stopped with an error.' }
} finally {
 Pop-Location
}

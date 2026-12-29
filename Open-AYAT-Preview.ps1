# Isolated preview browser, never the normal signed-in profile.
$ErrorActionPreference='Stop'
$roots=@(${env:ProgramFiles(x86)},$env:ProgramFiles,$env:LOCALAPPDATA) | Where-Object { $_ }
$browser=$null
foreach($root in $roots) {
 foreach($relative in @('Microsoft\Edge\Application\msedge.exe','Google\Chrome\Application\chrome.exe')) {
  $path=Join-Path $root $relative
  if(Test-Path -LiteralPath $path -PathType Leaf) { $browser=$path; break }
 }
 if($browser) { break }
}
if(!$browser) { throw 'No supported installed Edge or Chrome executable found.' }
$profile=Join-Path $env:LOCALAPPDATA 'AYAT\PreviewOnly'
Write-Host 'This launches a separate debug browser, locally on port 9222. Do not sign in or open private pages. Close it when done.'
if((Read-Host 'Type PREVIEW to continue') -cne 'PREVIEW') { exit 0 }
Start-Process -FilePath $browser -ArgumentList @('--remote-debugging-address=127.0.0.1','--remote-debugging-port=9222',("--user-data-dir=`"$profile`""),'--no-first-run','about:blank')
Write-Host 'In AYAT Canvas > Browser, click Find isolated browser tabs and select your tab.'

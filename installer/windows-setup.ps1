# Owner-only per-user installer checks and one non-destructive Start menu shortcut.
param(
 [Parameter(Mandatory=$true)][ValidateSet('CheckOwner','Shortcut')][string]$Mode,
 [string]$LaunchPath,
 [ValidateSet('Rev24','Rev25','Rev26','Rev27','Rev28','Rev29','Rev30')][string]$Version='Rev24'
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT -or -not [Environment]::Is64BitProcess) { throw '64-bit Windows process required.' }
$principal=New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Use a normal Windows user.' }
if ($Mode -eq 'CheckOwner') { Write-Output 'Normal user confirmed.'; exit 0 }
if (-not $LaunchPath -or -not (Test-Path -LiteralPath $LaunchPath -PathType Leaf) -or [IO.Path]::GetFileName($LaunchPath) -cne 'Start-AYAT.cmd') { throw 'Verified application launcher required.' }
$menu=[Environment]::GetFolderPath('Programs')
if (-not $menu -or -not (Test-Path -LiteralPath $menu -PathType Container)) { throw 'User Start menu folder unavailable.' }
$path=Join-Path $menu ('AYAT Next ' + $Version + '.lnk')
$shell=New-Object -ComObject WScript.Shell
if (Test-Path -LiteralPath $path) { if ($Version -ceq 'Rev24') { Write-Output 'Existing AYAT Next Rev24 shortcut preserved.' } elseif ($Version -ceq 'Rev25') { Write-Output 'Existing AYAT Next Rev25 shortcut preserved.' } elseif ($Version -ceq 'Rev26') { Write-Output 'Existing AYAT Next Rev26 shortcut preserved.' } elseif ($Version -ceq 'Rev27') { Write-Output 'Existing AYAT Next Rev27 shortcut preserved.' } elseif ($Version -ceq 'Rev28') { Write-Output 'Existing AYAT Next Rev28 shortcut preserved.' } elseif ($Version -ceq 'Rev29') { Write-Output 'Existing AYAT Next Rev29 shortcut preserved.' } else { Write-Output 'Existing AYAT Next Rev30 shortcut preserved.' }; exit 0 }
$link=$shell.CreateShortcut($path)
$link.TargetPath=$LaunchPath
$link.WorkingDirectory=[IO.Path]::GetDirectoryName($LaunchPath)
$link.Description='AYAT Next local personal assistant candidate'
$link.Save()
Write-Output ('AYAT Next ' + $Version + ' Start menu shortcut created.')

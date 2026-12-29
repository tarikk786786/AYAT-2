# Enumerate only enabled exact-locale female voices. No microphone or synthesis.
param([Parameter(Mandatory=$true)][string]$OutputFile)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
 $voices=@($synth.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Gender.ToString() -ceq 'Female' -and $_.VoiceInfo.Culture.Name -cin @('hi-IN','ur-IN','en-IN') } | ForEach-Object { [PSCustomObject]@{name=$_.VoiceInfo.Name;locale=$_.VoiceInfo.Culture.Name;gender=$_.VoiceInfo.Gender.ToString()} })
 [System.IO.File]::WriteAllText($OutputFile,(ConvertTo-Json -InputObject $voices -Compress -Depth 3),[System.Text.UTF8Encoding]::new($false))
} finally { $synth.Dispose() }

# Optional Windows PowerShell staging helper; not a live speech loop.
param(
 [Parameter(Mandatory=$true)][ValidateSet('inventory','speak')][string]$Mode,
 [ValidateSet('hi-IN','ur-IN','en-IN')][string]$Locale='en-IN',
 [string]$TextFile,
 [string]$OutputFile
)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
 $voices = @($synth.GetInstalledVoices() | ForEach-Object {
  [PSCustomObject]@{name=$_.VoiceInfo.Name;culture=$_.VoiceInfo.Culture.Name;gender=$_.VoiceInfo.Gender.ToString();enabled=$_.Enabled}
 })
 if ($Mode -eq 'inventory') { ConvertTo-Json -InputObject $voices -Compress; exit 0 }
 $voice = $voices | Where-Object { $_.enabled -eq $true -and $_.gender -ceq 'Female' -and $_.culture -ceq $Locale } | Select-Object -First 1
 if ($null -eq $voice) { exit 3 }
 if (-not $TextFile -or -not $OutputFile) { exit 4 }
 $synth.SelectVoice($voice.name)
 if ($synth.Voice.Gender.ToString() -cne 'Female' -or $synth.Voice.Culture.Name -cne $Locale) { exit 3 }
 $synth.SetOutputToWaveFile($OutputFile)
 $synth.Speak((Get-Content -LiteralPath $TextFile -Raw -Encoding UTF8))
 $synth.SetOutputToNull()
 ConvertTo-Json -InputObject ([PSCustomObject]@{culture=$synth.Voice.Culture.Name;gender=$synth.Voice.Gender.ToString()}) -Compress
} finally { $synth.Dispose() }

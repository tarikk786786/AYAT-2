# Exact-locale female SAPI one-shot WAV. Invoked only by explicitly configured local controller.
param(
 [Parameter(Mandatory=$true)][ValidateSet('hi-IN','ur-IN','en-IN')][string]$Locale,
 [Parameter(Mandatory=$true)][string]$TextFile,
 [Parameter(Mandatory=$true)][string]$OutputFile,
 [Parameter(Mandatory=$true)][string]$MetadataFile,
 [string]$VoiceName=''
)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
 $voice = $synth.GetInstalledVoices() | Where-Object { $_.Enabled -eq $true -and $_.VoiceInfo.Gender.ToString() -ceq 'Female' -and $_.VoiceInfo.Culture.Name -ceq $Locale -and ($VoiceName -eq '' -or $_.VoiceInfo.Name -ceq $VoiceName) } | Select-Object -First 1
 if ($null -eq $voice) { exit 3 }
 $synth.SelectVoice($voice.VoiceInfo.Name)
 if ($synth.Voice.Gender.ToString() -cne 'Female' -or $synth.Voice.Culture.Name -cne $Locale -or ($VoiceName -ne '' -and $synth.Voice.Name -cne $VoiceName)) { exit 3 }
 $text = Get-Content -LiteralPath $TextFile -Raw -Encoding UTF8
 if ([string]::IsNullOrWhiteSpace($text) -or $text.Length -gt 500) { exit 4 }
 $format = [System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(16000,[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,[System.Speech.AudioFormat.AudioChannel]::Mono)
 $synth.SetOutputToWaveFile($OutputFile,$format)
 $synth.Speak($text)
 $synth.SetOutputToNull()
 $metadata = [PSCustomObject]@{culture=$synth.Voice.Culture.Name;gender=$synth.Voice.Gender.ToString();name=$synth.Voice.Name}
 [System.IO.File]::WriteAllText($MetadataFile,(ConvertTo-Json -InputObject $metadata -Compress),[System.Text.UTF8Encoding]::new($false))
} finally { $synth.Dispose() }

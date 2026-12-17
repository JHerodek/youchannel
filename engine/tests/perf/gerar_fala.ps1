<#
Gera a fala sintética da medição do RNF-04 (F2-2-T03) com o TTS do Windows (System.Speech).
Só roda no runner Windows do workflow medicao.yml. Nenhum áudio é versionado no repositório.
#>
param(
    [Parameter(Mandatory = $true)][string]$Saida,
    [int]$Repeticoes = 12
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech

$frase = 'This is a synthetic speech sample for measuring the transcription time of YouChannel. ' +
    'The video has spoken words, pauses between sentences, and numbers such as one, two and three. '
$texto = ($frase * $Repeticoes).Trim()

$sintetizador = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $sintetizador.Rate = 0
    $sintetizador.SetOutputToWaveFile($Saida)
    $sintetizador.Speak($texto)
}
finally {
    $sintetizador.Dispose()
}
Write-Host "Fala gerada em $Saida"

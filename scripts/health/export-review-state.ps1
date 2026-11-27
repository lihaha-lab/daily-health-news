#Requires -Version 7.0
param(
    [Parameter(Mandatory)][string]$OutputPath,
    [string]$EnvFile = (Join-Path $PSScriptRoot '../../.env')
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'feishu-session.ps1')
$session = Open-HealthFeishuSession $EnvFile
$daily = @(Read-FeishuPages "$($session.DailyUrl)/records" $session.Headers)
$reference = @(Read-FeishuPages "$($session.ReviewUrl)/records" $session.Headers)
$fields = @(Read-FeishuPages "$($session.DailyUrl)/fields" $session.Headers)
$snapshot = @{
    capturedAt = [DateTimeOffset]::UtcNow.ToString('o')
    daily = $daily
    reference = $reference
    dailyFields = $fields
}
ConvertTo-Json -InputObject $snapshot -Depth 24 | Out-File -LiteralPath $OutputPath -Encoding utf8 -NoClobber
[pscustomobject]@{daily = $daily.Count; reference = $reference.Count}

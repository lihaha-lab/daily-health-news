#Requires -Version 7.0
param(
    [Parameter(Mandatory)][ValidateSet('snapshot','assign')][string]$Mode,
    [Parameter(Mandatory)][string]$Repo,
    [Parameter(Mandatory)][string]$OutputPath,
    [string]$InputPath
)

$ErrorActionPreference = 'Stop'
. (Join-Path $Repo 'scripts/health/feishu-session.ps1')
$session = Open-HealthFeishuSession (Join-Path $Repo '.env')
$dailyUrl = $session.DailyUrl
$headers = $session.Headers
if ($dailyUrl -cnotmatch '/apps/([A-Za-z0-9]+)/tables/([A-Za-z0-9]+)$') { throw 'Unexpected Feishu table URL.' }
$tableLink = "https://my.feishu.cn/base/$($Matches[1])?table=$($Matches[2])"

function Save-Json($value) {
    ConvertTo-Json -InputObject $value -Depth 35 | Out-File -LiteralPath $OutputPath -Encoding utf8 -NoClobber
}

$daily = @(Read-FeishuPages "$dailyUrl/records" $headers)
$review = @(Read-FeishuPages "$($session.ReviewUrl)/records" $headers)
if ($Mode -eq 'snapshot') {
    Save-Json @{
        daily = $daily
        reference = $review
        tableLink = $tableLink
        capturedAt = [DateTimeOffset]::UtcNow.ToString('o')
    }
    return
}

$plan = Get-Content -LiteralPath $InputPath -Raw -Encoding utf8 | ConvertFrom-Json
if ($plan.issueName -cnotmatch "^`u{7b2c}[`u{4e00}`u{4e8c}`u{4e09}`u{56db}`u{4e94}`u{516d}`u{4e03}`u{516b}`u{4e5d}`u{5341}`u{767e}`u{96f6}]+`u{671f}`$" -or @($plan.articles).Count -ne 5) { throw 'Expected one issue with five articles.' }
if (@($plan.articles.recordId | Select-Object -Unique).Count -ne 5) { throw 'Duplicate record in the requested issue.' }
if (@($review | Where-Object { $_.fields."`u{5c55}`u{793a}`u{671f}`u{53f7}" -ceq $plan.issueName }).Count) { throw 'Issue already exists in the review table.' }

$dailyIndex = @{}
foreach ($record in $daily) { $dailyIndex[$record.record_id] = $record }
$updates = @()
foreach ($article in $plan.articles) {
    $row = $dailyIndex[$article.recordId]
    if (-not $row -or $article.recordId -cnotmatch '^rec[A-Za-z0-9]+$' -or
        $row.fields."`u{5ba1}`u{6838}`u{72b6}`u{6001}" -cnotin "`u{5165}`u{9009}","`u{81ea}`u{52a8}`u{9009}`u{5165}" -or $row.fields."`u{6765}`u{6e90}`u{94fe}`u{63a5}" -cne $article.url -or
        ($row.fields."`u{5c55}`u{793a}`u{671f}`u{53f7}" -and $row.fields."`u{5c55}`u{793a}`u{671f}`u{53f7}" -cne $plan.issueName)) {
        throw 'A scheduled article is no longer eligible or does not match its original link.'
    }
    if ($row.fields."`u{5c55}`u{793a}`u{671f}`u{53f7}" -cne $plan.issueName) {
        $updates += @{ record_id = $row.record_id; fields = @{ "`u{5c55}`u{793a}`u{671f}`u{53f7}" = $plan.issueName } }
    }
}
$collisions = @($daily | Where-Object { $_.fields."`u{5c55}`u{793a}`u{671f}`u{53f7}" -ceq $plan.issueName -and $_.record_id -cnotin $plan.articles.recordId })
if ($collisions.Count) { throw 'Issue already has other daily news records.' }
if ($updates.Count) {
    $field = @(Read-FeishuPages "$dailyUrl/fields" $headers | Where-Object field_name -CEQ "`u{5c55}`u{793a}`u{671f}`u{53f7}")
    if ($field.Count -ne 1 -or $field[0].type -ne 3) { throw 'Issue field must be a single-select field.' }
    $options = @($field[0].property.options)
    if ($plan.issueName -cnotin $options.name) {
        $options += @{name = $plan.issueName}
        Invoke-FeishuJson Put "$dailyUrl/fields/$($field[0].field_id)" @{
            field_name = $field[0].field_name
            type = 3
            property = @{ options = $options }
        } $headers | Out-Null
    }
    Invoke-FeishuJson Post "$dailyUrl/records/batch_update" @{ records = $updates } $headers | Out-Null
}
$confirmed = @(Read-FeishuPages "$dailyUrl/records" $headers | Where-Object { $_.fields."`u{5c55}`u{793a}`u{671f}`u{53f7}" -ceq $plan.issueName })
if ($confirmed.Count -ne 5 -or @($confirmed | Where-Object { $_.record_id -cnotin $plan.articles.recordId }).Count) {
    throw 'Feishu issue readback does not match the planned records.'
}
Save-Json @{ issueName = $plan.issueName; verified = $true; recordIds = @($confirmed.record_id); tableLink = $tableLink }

#Requires -Version 7.0
param(
    [Parameter(Mandatory)][string]$CandidatePath,
    [Parameter(Mandatory)][string]$ReceiptPath,
    [Parameter(Mandatory)][string]$CollectedOn,
    [string]$FromDate = '2026-11-01',
    [string]$EnvFile = (Join-Path $PSScriptRoot '../../.env'),
    [switch]$CopyFromReview
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'feishu-session.ps1')

function Get-ArticleKey([string]$Link) {
    if ($Link -cmatch '^https://mp\.weixin\.qq\.com/s/([A-Za-z0-9_-]+)(?:[?#]|$)') {
        return $Matches[1]
    }
    if ($Link -cmatch '^https://mp\.weixin\.qq\.com/s\?') {
        $params = @{}
        foreach ($match in [regex]::Matches($Link, '[?&](__biz|mid|idx)=([^&#]+)')) {
            $params[$match.Groups[1].Value] = [uri]::UnescapeDataString($match.Groups[2].Value)
        }
        if ($params.__biz -and $params.mid -and $params.idx) {
            return "$($params.__biz)|$($params.mid)|$($params.idx)"
        }
    }
    return $Link
}

function Get-HeadlineKey([string]$Title) {
    return ($Title -replace '[^\p{L}\p{N}]', '').ToLowerInvariant()
}

$articles = ConvertFrom-Json -InputObject (Get-Content -LiteralPath $CandidatePath -Raw -Encoding utf8) -NoEnumerate
$firstDate = [DateOnly]::ParseExact($FromDate, 'yyyy-MM-dd')
$lastDate = [DateOnly]::ParseExact($CollectedOn, 'yyyy-MM-dd')
if ($articles -isnot [array] -or $firstDate -gt $lastDate) { throw 'Expected a JSON array and a valid date window.' }
foreach ($article in $articles) {
    $date = [DateOnly]::ParseExact($article.date, 'yyyy-MM-dd')
    if ($date -lt $firstDate -or $date -gt $lastDate -or
        $article.url -cnotmatch '^https://mp\.weixin\.qq\.com/s(?:/[A-Za-z0-9_-]+|\?__biz=[^&#\s]+&mid=\d+&idx=\d+&sn=[a-fA-F0-9]+)$' -or
        -not (Get-HeadlineKey $article.title) -or [string]::IsNullOrWhiteSpace($article.source) -or
        [string]::IsNullOrWhiteSpace($article.excerpt)) {
        throw 'Candidate requires an in-window date, headline, publisher, excerpt and verified WeChat original link.'
    }
}

# A run owns its receipt. If interrupted, rerun with a new receipt and live deduplication.
if (Test-Path -LiteralPath $ReceiptPath) { throw 'Use a new receipt path for each run.' }
'[]' | Out-File -LiteralPath $ReceiptPath -Encoding utf8 -NoClobber
if ($articles.Count -eq 0) {
    return [pscustomobject]@{added = 0; skipped = 0}
}

$session = Open-HealthFeishuSession $EnvFile
$dailyUrl = $session.DailyUrl
$headers = $session.Headers
$status = "`u{81ea}`u{52a8}`u{9009}`u{5165}"
$statusField = @(Read-FeishuPages "$dailyUrl/fields" $headers | Where-Object field_name -CEQ "`u{5ba1}`u{6838}`u{72b6}`u{6001}")
if ($statusField.Count -ne 1 -or $statusField[0].type -ne 3) {
    throw 'Expected one single-select review field in the daily-news table.'
}
$options = @($statusField[0].property.options | ForEach-Object { $_.name })
foreach ($required in "`u{5f85}`u{5ba1}", "`u{5165}`u{9009}", "`u{6dd8}`u{6c70}") {
    if ($required -cnotin $options) { throw "Missing review option $required." }
}

$dailyRows = @(Read-FeishuPages "$dailyUrl/records" $headers)
$reviewRows = @(Read-FeishuPages "$($session.ReviewUrl)/records" $headers)
$receipt = @()
$skipped = 0
foreach ($article in $articles) {
    $linkKey = Get-ArticleKey $article.url
    $headline = Get-HeadlineKey $article.title
    $duplicate = {
        (Get-ArticleKey $_.fields."`u{6765}`u{6e90}`u{94fe}`u{63a5}") -ceq $linkKey -or
        (Get-HeadlineKey $_.fields."`u{6587}`u{672c}") -ceq $headline
    }
    if (@($dailyRows | Where-Object $duplicate).Count) {
        $skipped++
        continue
    }
    $known = @($reviewRows | Where-Object $duplicate)
    if ($CopyFromReview) {
        $pending = @($known | Where-Object {
            $_.fields."`u{6765}`u{6e90}`u{94fe}`u{63a5}" -ceq $article.url -and $_.fields."`u{6587}`u{672c}" -ceq $article.title -and
            $_.fields."`u{5ba1}`u{6838}`u{72b6}`u{6001}" -ceq "`u{5f85}`u{5ba1}"
        })
        if ($known.Count -ne 1 -or $pending.Count -ne 1) { throw 'Expected one exact pending reference record.' }
    } elseif ($known.Count) {
        $skipped++
        continue
    }
    $fields = @{
        "`u{6587}`u{672c}" = $article.title
        "`u{53d1}`u{5e03}`u{65e5}`u{671f}" = $article.date
        "`u{6765}`u{6e90}`u{94fe}`u{63a5}" = $article.url
        "`u{5185}`u{5bb9}`u{6458}`u{5f55}" = $article.excerpt
        "`u{5ba1}`u{6838}`u{72b6}`u{6001}" = $status
        "`u{521d}`u{7b5b}`u{63d0}`u{793a}" = "Publisher: $($article.source). Original reviewed in WeChat. $($article.topic)"
    }
    $created = Invoke-FeishuJson Post "$dailyUrl/records" @{fields = $fields} $headers
    $recordId = $created.data.record.record_id
    if (-not $recordId) { throw 'Feishu did not return the created record ID.' }
    $verified = (Invoke-FeishuJson Get "$dailyUrl/records/$recordId" -Headers $headers).data.record
    foreach ($key in $fields.Keys) {
        if ($verified.fields.$key -cne $fields[$key]) { throw "Feishu readback mismatch for field $key." }
    }
    $receipt += @{id = $recordId; title = $article.title; source = $article.source; date = $article.date; status = $status}
    ConvertTo-Json -InputObject $receipt -Depth 6 | Set-Content -LiteralPath $ReceiptPath -Encoding utf8
    $dailyRows += $verified
}
[pscustomobject]@{added = $receipt.Count; skipped = $skipped}

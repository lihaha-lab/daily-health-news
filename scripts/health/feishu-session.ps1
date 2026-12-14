function Invoke-FeishuJson($Method, $Uri, $Body = $null, $Headers = @{}) {
    $request = @{Method = $Method; Uri = $Uri; Headers = $Headers; TimeoutSec = 25}
    if ($null -ne $Body) {
        $request.ContentType = 'application/json; charset=utf-8'
        $request.Body = ConvertTo-Json -InputObject $Body -Depth 20 -Compress
    }
    $response = Invoke-RestMethod @request
    if ($response.code -ne 0) { throw "Feishu API error $($response.code): $($response.msg)" }
    return $response
}

function Read-FeishuPages($Url, $Headers) {
    $token = ''
    do {
        $request = "${Url}?page_size=100"
        if ($token) { $request += '&page_token=' + [uri]::EscapeDataString($token) }
        $response = Invoke-FeishuJson Get $request -Headers $Headers
        $response.data.items | Where-Object { $null -ne $_ }
        if (-not $response.data.has_more) { return }
        $next = $response.data.page_token
        if (-not $next -or $next -ceq $token) { throw 'Feishu pagination did not advance.' }
        $token = $next
    } while ($true)
}

function Open-HealthFeishuSession([string]$EnvFile) {
    $config = @{}
    if (Test-Path -LiteralPath $EnvFile -PathType Leaf) {
        foreach ($line in (Get-Content -LiteralPath $EnvFile -Encoding utf8)) {
            if ($line -match '^\s*([A-Z0-9_]+)\s*=\s*(.*)$') {
                $config[$Matches[1]] = $Matches[2].Trim().Trim('"').Trim("'")
            }
        }
    }
    foreach ($name in 'FEISHU_APP_ID', 'FEISHU_APP_SECRET', 'FEISHU_BITABLE_APP_TOKEN', 'FEISHU_REVIEW_TABLE_ID') {
        $value = [Environment]::GetEnvironmentVariable($name)
        if ($value) { $config[$name] = $value }
        if (-not $config[$name]) { throw "Missing $name in the environment or .env." }
    }
    $api = 'https://open.feishu.cn/open-apis'
    $auth = Invoke-FeishuJson Post "$api/auth/v3/tenant_access_token/internal" @{
        app_id = $config.FEISHU_APP_ID
        app_secret = $config.FEISHU_APP_SECRET
    }
    if (-not $auth.tenant_access_token) { throw 'Feishu did not return a tenant access token.' }
    $headers = @{Authorization = "Bearer $($auth.tenant_access_token)"}
    $root = "$api/bitable/v1/apps/$($config.FEISHU_BITABLE_APP_TOKEN)/tables"
    $tables = @(Read-FeishuPages $root $headers)
    $daily = @($tables | Where-Object name -CEQ "`u{6bcf}`u{65e5}`u{65b0}`u{95fb}")
    $review = @($tables | Where-Object name -CEQ "`u{65b0}`u{95fb}`u{8c03}`u{8bd5}`u{8868}`u{683c}")
    if ($daily.Count -ne 1 -or $review.Count -ne 1 -or
        $review[0].table_id -cne $config.FEISHU_REVIEW_TABLE_ID -or
        $daily[0].table_id -ceq $review[0].table_id) {
        throw 'Cannot uniquely identify the configured Feishu news tables.'
    }
    return @{
        Headers = $headers
        DailyUrl = "$root/$($daily[0].table_id)"
        ReviewUrl = "$root/$($review[0].table_id)"
    }
}

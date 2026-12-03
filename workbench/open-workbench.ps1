$ErrorActionPreference = 'Stop'
$port = 8765
if ($env:WORKBENCH_PORT) { $port = [int]$env:WORKBENCH_PORT }
$url = "http://127.0.0.1:$port"

function Get-Workbench {
    try { Invoke-RestMethod -Uri "$url/api/state" -TimeoutSec 2 }
    catch { $null }
}

if ((Get-Workbench).app -ne 'health-brief-workbench') {
    $node = (Get-Command node.exe -ErrorAction Stop).Source
    if (-not $env:WORKBENCH_CODEX) {
        $cli = Get-Command codex.exe -ErrorAction SilentlyContinue
        if ($cli) { $env:WORKBENCH_CODEX = $cli.Source }
        else {
            $package = Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1
            if ($package) { $env:WORKBENCH_CODEX = Join-Path $package.InstallLocation 'app/resources/codex.exe' }
        }
    }
    if (-not $env:WORKBENCH_PWSH -and -not (Get-Command pwsh.exe -ErrorAction SilentlyContinue)) {
        $package = Get-AppxPackage -Name 'OpenAI.CodexPrimaryRuntime.*' | Select-Object -First 1
        if ($package) {
            $pwsh = Join-Path $package.InstallLocation 'dependencies/native/powershell/pwsh.exe'
            if (Test-Path -LiteralPath $pwsh) { $env:WORKBENCH_PWSH = $pwsh }
        }
    }
    $data = Join-Path $PSScriptRoot 'data'
    New-Item -Path $data -ItemType Directory -Force | Out-Null
    $script = Join-Path $PSScriptRoot 'server.mjs'
    $options = @{
        FilePath = $node
        ArgumentList = '"' + $script + '"'
        WorkingDirectory = $PSScriptRoot
        WindowStyle = 'Hidden'
        PassThru = $true
        RedirectStandardOutput = Join-Path $data 'server.log'
        RedirectStandardError = Join-Path $data 'server-error.log'
    }
    $process = Start-Process @options
    for ($attempt = 0; $attempt -lt 15; $attempt++) {
        if ((Get-Workbench).app -eq 'health-brief-workbench') { break }
        if ($process.HasExited) { throw "Workbench could not start. Check $data/server-error.log" }
        Start-Sleep -Milliseconds 300
    }
    if ((Get-Workbench).app -ne 'health-brief-workbench') { throw 'Workbench did not respond.' }
}
Start-Process -FilePath $url

# ir-dash: start the relay server, cloudflared and the collector in one go.
# Double-click start.cmd (or run: powershell -ExecutionPolicy Bypass -File start.ps1).
# Press Ctrl+C or close the window to stop everything.

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$port = 8080
$logs = Join-Path $root 'logs'
$rec  = Join-Path $root 'recordings'
New-Item -ItemType Directory -Force -Path $logs, $rec | Out-Null

# Re-read PATH so py / cloudflared are found even right after installing them
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
            [Environment]::GetEnvironmentVariable('Path', 'User')

foreach ($cmd in 'py', 'cloudflared') {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) {
        throw "$cmd was not found. Install it first (see README: Setup)."
    }
}

# Run python.exe directly (not through the py launcher) so it can be stopped cleanly
$python = (& py -c "import sys; print(sys.executable)").Trim()
$cloudflared = (Get-Command cloudflared).Source

# Fresh secrets on every start (the quick-tunnel URL changes every time anyway)
$env:COLLECTOR_TOKEN = [guid]::NewGuid().ToString('N')
$env:VIEW_KEY        = [guid]::NewGuid().ToString('N').Substring(0, 12)
$env:PORT            = "$port"
$env:PYTHONUNBUFFERED = '1'

$server = $null
$cf = $null
try {
    # 1. Relay server
    Write-Host 'Starting relay server...'
    $server = Start-Process -FilePath $python -ArgumentList "`"$root\server.py`"" `
        -WorkingDirectory $root -NoNewWindow -PassThru `
        -RedirectStandardOutput "$logs\server.log" -RedirectStandardError "$logs\server.err.log"

    $ready = $false
    for ($i = 0; $i -lt 30 -and -not $server.HasExited; $i++) {
        try {
            Invoke-WebRequest "http://127.0.0.1:$port/?key=$($env:VIEW_KEY)" -UseBasicParsing -TimeoutSec 2 | Out-Null
            $ready = $true
            break
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    if (-not $ready) {
        Get-Content "$logs\server.err.log" -Tail 20 -ErrorAction SilentlyContinue
        throw "The relay server did not start. Port $port may already be in use (is another copy running?)."
    }

    # 2. Cloudflare quick tunnel
    Write-Host 'Opening Cloudflare tunnel...'
    $cfLog = "$logs\cloudflared.log"
    Remove-Item $cfLog -ErrorAction SilentlyContinue
    $cf = Start-Process -FilePath $cloudflared -ArgumentList "tunnel --url http://127.0.0.1:$port" `
        -NoNewWindow -PassThru `
        -RedirectStandardOutput "$logs\cloudflared.out.log" -RedirectStandardError $cfLog

    $url = $null
    for ($i = 0; $i -lt 120 -and -not $url -and -not $cf.HasExited; $i++) {
        Start-Sleep -Milliseconds 500
        # cloudflared keeps the log open for writing, so open it with FileShare.ReadWrite
        # ([IO.File]::ReadAllText fails on a file another process is writing to)
        $text = ''
        foreach ($f in $cfLog, "$logs\cloudflared.out.log") {
            try {
                $fs = [IO.File]::Open($f, 'Open', 'Read', 'ReadWrite')
                try { $text += (New-Object IO.StreamReader($fs)).ReadToEnd() } finally { $fs.Dispose() }
            } catch {}
        }
        $m = [regex]::Match($text, 'https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com')
        if ($m.Success) { $url = $m.Value }
    }
    if (-not $url) {
        Get-Content $cfLog -Tail 20 -ErrorAction SilentlyContinue
        throw 'Could not get a tunnel URL from cloudflared.'
    }

    $share = "$url/?key=$($env:VIEW_KEY)"
    Set-Content -Path "$logs\share-url.txt" -Value $share
    try { Set-Clipboard -Value $share } catch {}

    Write-Host ''
    Write-Host '  Share this URL (copied to clipboard):' -ForegroundColor Cyan
    Write-Host "  $share" -ForegroundColor Yellow
    Write-Host '  (A new tunnel can take ~10-30 s before it opens.)'
    Write-Host ''
    Start-Process $share

    # 3. Collector in the foreground; CSVs go to .\recordings
    Push-Location $rec
    try {
        & $python "$root\collector.py" --token $env:COLLECTOR_TOKEN `
            --server "ws://127.0.0.1:$port/ws/collector" --record
    } finally {
        Pop-Location
    }
}
finally {
    foreach ($p in $cf, $server) {
        if ($p -and -not $p.HasExited) {
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        }
    }
    Write-Host 'Stopped.'
}

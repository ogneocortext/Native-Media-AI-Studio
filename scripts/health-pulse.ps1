#!/usr/bin/env pwsh
# Health pulse loop for a service: probes /api/health every 30s and logs to a file.
# Usage: health-pulse.ps1 -ServiceName <name> -Port <port> -HealthPath <path> -LogFile <path> -IntervalSec <sec>
param(
    [string]$ServiceName,
    [int]$Port,
    [string]$HealthPath,
    [string]$LogFile,
    [int]$IntervalSec = 30
)

while ($true) {
    try {
        $start = Get-Date
        $r = Invoke-RestMethod -Uri ("http://127.0.0.1:{0}{1}" -f $Port, $HealthPath) -Method Get -TimeoutSec 4 -ErrorAction Stop
        $ok = 'OK'
    } catch {
        $ok = 'FAIL'
    }
    $elapsedMs = [math]::Round(((Get-Date) - $start).TotalMilliseconds, 0)
    $line = "{0:yyyy-MM-dd HH:mm:ss} {1} health {2} ({3}ms)" -f $start, $ok, ("http://127.0.0.1:{0}{1}" -f $Port, $HealthPath), $elapsedMs
    Add-Content -Path $LogFile -Value $line
    Start-Sleep -Seconds $IntervalSec
}

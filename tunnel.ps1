param([Parameter(Mandatory)][string]$Remote)
$ErrorActionPreference = 'Stop'
while ($true) {
    ssh.exe -N -o BatchMode=yes -o ConnectTimeout=20 -o ExitOnForwardFailure=yes -o ServerAliveInterval=8 -o ServerAliveCountMax=3 -L 127.0.0.1:18765:127.0.0.1:18765 $Remote
    if (Get-NetTCPConnection -LocalPort 18765 -State Listen -ErrorAction SilentlyContinue) { break }
    Start-Sleep -Seconds 3
}

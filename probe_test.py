import subprocess
import json
import re
import urllib.request
import ssl

ps_script = """
Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'language_server|agy' } | ForEach-Object {
    $p = $_.ProcessId
    $cmd = $_.CommandLine
    $ports = (Get-NetTCPConnection -State Listen -OwningProcess $p -ErrorAction SilentlyContinue | Select-Object -ExpandProperty LocalPort -Unique) -join ','
    [PSCustomObject]@{ pid = $p; cmd = $cmd; ports = $ports }
} | ConvertTo-Json -Compress
"""

proc = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps_script], capture_output=True, text=True, creationflags=0x08000000, timeout=6)
print('RC:', proc.returncode)
print('OUT:', proc.stdout[:300])

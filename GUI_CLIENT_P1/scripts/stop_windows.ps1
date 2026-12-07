$ErrorActionPreference = "Stop"
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*GUI_CLIENT_P1*run.py*" } | ForEach-Object {
    Stop-Process -Id $_.ProcessId -ErrorAction SilentlyContinue
}
Write-Host "GUI_CLIENT_P1 detenido."

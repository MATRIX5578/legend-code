# The real thing: the previous release updates itself to the latest one, then starts again.
$ErrorActionPreference = "Stop"
$h = "$env:RUNNER_TEMP\uh"; New-Item -ItemType Directory -Force $h | Out-Null
$env:USERPROFILE = $h; $env:HOME = $h
'{"name_asked":true,"account_choice":"guest","tour_done":true,"recent_files":["x"],"whatsnew_seen":45,"greeting":false,"animations":false}' | Set-Content "$h\.legend_ide.json" -Encoding ascii
Invoke-WebRequest "https://github.com/MATRIX5578/legend-code/releases/download/$env:FROM/Legend-Code-Windows.zip" -OutFile a.zip
Expand-Archive a.zip -DestinationPath app
$main = "app\Legend Code\app\legend_code_main.py"; $exe = (Resolve-Path "app\Legend Code\Legend Code.exe").Path
$want = (Invoke-RestMethod "https://github.com/MATRIX5578/legend-code/releases/latest/download/version.json")
if ($want -is [string]) { $want = $want | ConvertFrom-Json }
Write-Host "latest build $($want.build); starting $env:FROM"
$p = Start-Process $exe -PassThru
for ($i = 0; $i -lt 60; $i++) { Start-Sleep 2; if ((Get-FileHash $main -Algorithm SHA256).Hash -eq $want.sha256) { break } }
Write-Host "updated after $($i*2)s: $((Get-FileHash $main -Algorithm SHA256).Hash -eq $want.sha256)"
Stop-Process $p -Force; Start-Sleep 2; Remove-Item "$h\.legend_code_boot" -ErrorAction SilentlyContinue
$p = Start-Process $exe -PassThru
for ($i = 0; $i -lt 40; $i++) { Start-Sleep 1; if (Test-Path "$h\.legend_instance.json") { break } }
Write-Host "new version started: $(Test-Path "$h\.legend_instance.json")"
Start-Sleep 6; Write-Host "news remembered: $(Test-Path "$h\.legend_news")"
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
$q = Start-Process $exe -PassThru; $done = $q.WaitForExit(15000); Write-Host "second start hands over: $done"
if (Test-Path "$h\.legend_ide_crash.log") { Get-Content "$h\.legend_ide_crash.log" -Tail 20 }
$ok = (Test-Path "$h\.legend_instance.json") -and (Test-Path "$h\.legend_news") -and $done -and -not $p.HasExited
Get-Process "Legend Code" -ErrorAction SilentlyContinue | Stop-Process -Force
if (-not $ok) { exit 1 }
Write-Host "UPDATE E2E PASSED"

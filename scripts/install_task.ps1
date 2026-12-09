# Registra la ejecución diaria de nbavalue en el Programador de tareas de Windows.
# Uso:  powershell -ExecutionPolicy Bypass -File scripts\install_task.ps1 [-Time 18:00]
param([string]$Time = "18:00")

$script = Join-Path $PSScriptRoot "daily.cmd"
$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$script`""
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
# Si el PC estaba apagado a esa hora, se ejecuta en cuanto se encienda; solo con conexión a internet.
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
Register-ScheduledTask -TaskName "nba-value diario" -Action $action -Trigger $trigger -Settings $settings `
    -Description "Liquida apuestas, genera el informe NBA y lo publica en GitHub Pages" -Force | Out-Null
Get-ScheduledTask -TaskName "nba-value diario" | Select-Object TaskName, State,
    @{n = "Siguiente"; e = { (Get-ScheduledTaskInfo $_).NextRunTime } }

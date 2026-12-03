# Status of the final run, in plain Danish, for the person who looks after the PC.
# Started by "STATUS elpris-kørsel.bat" on the Desktop. Read-only: it looks at
# the day files, the logs and the running processes and changes nothing.
#
#   powershell -ExecutionPolicy Bypass -File status_final.ps1
#   powershell -ExecutionPolicy Bypass -File status_final.ps1 -Out <folder> -DaysFolder <name>   (trial runs)

param(
    [string]$Out = (Join-Path $PSScriptRoot 'ml\output\final_run'),
    [string]$DaysFolder = 'optimization_days',
    [string]$Period = 'test',
    [int]$TotalDays = 363
)

[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Days = Join-Path $Out $DaysFolder
$Logs = Join-Path $Out 'logs'
$Config = Get-Content (Join-Path $PSScriptRoot 'ml\final_run_config.json') -Raw | ConvertFrom-Json

function Danish-Duration([string]$Text) {
    # "12.3 h", "45 min", "30 s" as the run writes them
    return ($Text -replace ' h$', ' timer' -replace ' min$', ' minutter' -replace ' s$', ' sekunder').Replace('.', ',')
}

# ---- is the run alive? ----
$procs = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
    $_.CommandLine -and $_.ProcessId -ne $PID -and $_.CommandLine -notmatch 'status_final' -and (
        ($_.Name -like 'python*' -and $_.CommandLine -match 'ml\\final\\f\d\d\w*\.py' -and $_.CommandLine -match '--final-run') -or
        ($_.Name -like 'powershell*' -and $_.CommandLine -match 'run_final\.ps1' -and $_.CommandLine -notmatch 'CheckOnly'))
})
$python = @($procs | Where-Object { $_.Name -like 'python*' })
$alive = $procs.Count -gt 0
$step = ''
if ($python.Count -gt 0) { if ($python[0].CommandLine -match 'ml\\final\\(f\d\d\w*)\.py') { $step = $Matches[1] } }

# ---- how far? ----
$rn = @(Get-ChildItem $Days -Filter '*_rn.parquet' -ErrorAction SilentlyContinue | Sort-Object Name)
$cvar = @(Get-ChildItem $Days -Filter '*_cvar.parquet' -ErrorAction SilentlyContinue)
$step2Total = [int][math]::Ceiling($TotalDays / $Config.cvar_day_step)
$step3Total = if ($null -ne $Config.stage3_kappas) { $TotalDays - $step2Total } else { 0 }
$done2 = 0; $done3 = 0
if ($rn.Count -ge $TotalDays -and $cvar.Count -gt 0) {
    # Stage 2 is every third day in date order; the rest is stage 3
    $dates = $rn | ForEach-Object { $_.Name.Substring(0, 10) }
    $stage2 = @{}
    for ($i = 0; $i -lt $dates.Count; $i += $Config.cvar_day_step) { $stage2[$dates[$i]] = $true }
    foreach ($f in $cvar) { if ($stage2.ContainsKey($f.Name.Substring(0, 10))) { $done2++ } else { $done3++ } }
}
$forecast = ''
$f03 = Join-Path $Logs 'f03_forecasts.log'
if (Test-Path $f03) {
    # Only the lines after the last start for this period (the log also holds the earlier periods)
    $all = @(Get-Content $f03)
    $from = -1
    for ($i = 0; $i -lt $all.Count; $i++) { if ($all[$i] -match "  ${Period}: \d+ days") { $from = $i } }
    if ($from -ge 0) {
        $forecast = 'lige startet'
        $line = $all[$from..($all.Count - 1)] | Where-Object { $_ -match 'saved through batch' } | Select-Object -Last 1
        if ($line -match 'saved through batch (\d+)/(\d+)') { $forecast = "omgang $($Matches[1]) af $($Matches[2])" }
    }
}

# ---- the run's own estimate, and problems ----
$estimate = ''; $fallback = 0; $failedTries = 0
$f09 = Join-Path $Logs "f09_optimize_$Period.log"
if (Test-Path $f09) {
    $lines = Get-Content $f09
    $last = $lines | Where-Object { $_ -match 'about (.+?) left' -or $_ -match 'Estimated time left: ' } | Select-Object -Last 1
    if ($last -match 'about (.+?) left') { $estimate = Danish-Duration $Matches[1] }
    elseif ($last -match 'Estimated time left: ([^,]+)') { $estimate = Danish-Duration $Matches[1].Trim() }
    foreach ($l in $lines) { if ($l -match ', (\d+) FALLBACK') { $fallback += [int]$Matches[1] } }
}
$failedFile = Join-Path $Days 'failed_days.csv'
if (Test-Path $failedFile) { $failedTries = [math]::Max(0, @(Get-Content $failedFile).Count - 1) }
$newest = @($rn) + @($cvar) | Sort-Object LastWriteTime | Select-Object -Last 1
$finished = $false
$runLog = Join-Path $Logs 'run_final.log'
if (Test-Path $runLog) { $finished = [bool]((Get-Content $runLog | Select-Object -Last 1) -match 'finished: the run is complete') }
$allDone = ($rn.Count -ge $TotalDays) -and ($done2 -ge $step2Total) -and ($done3 -ge $step3Total)

# ---- which stage ----
if ($finished -and -not $alive) { $stage = 'FÆRDIG. Kørslen er slut.' }
elseif ($rn.Count -eq 0 -and ($step -eq 'f03_forecasts' -or -not (Test-Path (Join-Path $Out "scenarios_$Period.npz")))) { $stage = 'Forberedelse: prisprognoser (før trin 1)' }
elseif ($rn.Count -lt $TotalDays) { $stage = 'Trin 1 af 3' }
elseif ($done2 -lt $step2Total) { $stage = 'Trin 2 af 3' }
elseif ($done3 -lt $step3Total) { $stage = 'Trin 3 af 3' }
else { $stage = 'Alle dage er regnet. Resultaterne skrives eller er skrevet.' }

Write-Host ''
Write-Host '  STATUS FOR ELPRIS-KØRSLEN' -ForegroundColor Cyan
Write-Host ('  Set {0:dd-MM-yyyy} kl. {0:HH:mm}' -f (Get-Date))
Write-Host ''
if ($alive) { Write-Host '  KØRER DEN?      JA, kørslen er i gang.' -ForegroundColor Green }
elseif ($finished) { Write-Host '  KØRER DEN?      Nej, den er FÆRDIG. Det er helt i orden.' -ForegroundColor Green }
else { Write-Host '  KØRER DEN?      NEJ, kørslen er IKKE i gang. Dobbeltklik på START-filen.' -ForegroundColor Red }
Write-Host ''
Write-Host "  HVOR LANGT?     $stage"
if ($forecast -and $rn.Count -eq 0) { Write-Host "                  Prisprognoser: $forecast" }
Write-Host ('                  Trin 1: {0,3} af {1} dage' -f [math]::Min($rn.Count, $TotalDays), $TotalDays)
Write-Host ('                  Trin 2: {0,3} af {1} dage' -f $done2, $step2Total)
if ($step3Total -gt 0) {
    Write-Host ('                  Trin 3: {0,3} af {1} dage   (trin 3 stopper senest {2})' -f $done3, $step3Total, $Config.stage3_deadline)
}
Write-Host ''
if ($estimate -and -not $finished) { Write-Host "  TID TILBAGE     ca. $estimate (kørslens eget skøn; det ændrer sig undervejs)" }
elseif (-not $finished) { Write-Host '  TID TILBAGE     kendes ikke endnu' }
if ($newest) {
    $minutes = [int]((Get-Date) - $newest.LastWriteTime).TotalMinutes
    Write-Host ('  SENESTE DAG     blev færdig {0:dd-MM-yyyy} kl. {0:HH:mm} (for {1} minutter siden)' -f $newest.LastWriteTime, $minutes)
    if ($alive -and $minutes -gt 180) {
        Write-Host '                  Det er længe siden. Send et billede af dette vindue.' -ForegroundColor Yellow
    }
} else { Write-Host '  SENESTE DAG     ingen dag er færdig endnu' }
Write-Host ''
$colour = if ($failedTries -gt 0) { 'Yellow' } else { 'Gray' }
Write-Host "  FEJL            $failedTries mislykkede forsøg på en dag (de prøves igen automatisk)" -ForegroundColor $colour
Write-Host "                  $fallback nødløsninger (fallback)"
Write-Host ''
if (-not $alive -and -not $finished -and -not $allDone) {
    Write-Host '  HVAD NU?        Dobbeltklik på "START elpris-kørsel" på skrivebordet.' -ForegroundColor Red
} elseif ($finished) {
    Write-Host '  HVAD NU?        Send et billede af dette vindue. Lad pc''en stå.'
} else {
    Write-Host '  HVAD NU?        Ingenting. Lad pc''en stå, og brug den ikke til andet.'
}
Write-Host ''

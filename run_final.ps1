# The final run: test-period forecasts, scenarios, optimization and results.
#
# Everything is decided in ml\final_run_config.json and described in
# ml\output\final_run\plan_and_decisions.md. This script only runs the steps in
# order. It can be stopped at any time (Ctrl+C) and started again with the same
# command: finished forecast days and finished optimization days are skipped.
#
#   powershell -ExecutionPolicy Bypass -File run_final.ps1              (runs until everything is done)
#   powershell -ExecutionPolicy Bypass -File run_final.ps1 -Hours 10    (one night)
#
# Without -Hours the run goes on, for days if need be, until stage 3 is complete
# or the stage 3 date of the configuration has passed. It then writes the
# results and stops by itself. No stage 3 day is started after that date.
#
# Options:
#   -Hours <n>     stop starting new optimization days after n hours. Default 0 = no limit.
#   -CheckOnly     run the checks and print what is left, without solving anything
#
# Steps:
#   1  ml\final\f03_forecasts.py     daily recalibrated forecasts for the test days    about 45 minutes
#   2  ml\final\f04_forecast_eval.py accuracy against naive and v1                     seconds
#   3  ml\final\f06_scenarios.py     scenarios for the test days                       seconds
#   4  ml\final\f08_imbalance.py     imbalance prices (the v1 file, hash-checked)      seconds
#   5  ml\final\f09_optimize.py      risk-neutral part, then CVaR part                 several nights
#   6  ml\final\f10_results.py       tables, numbers and figures                       a minute
#
# The scripts refuse to touch the test period if tracked files have uncommitted
# changes, so the commit hash written into every output identifies the code.
# The log of each step is in ml\output\final_run\logs\, and run_final.log there
# has one line per step with start, end and exit code. Everything the window
# shows is also written to logs\console_<start time>.log.
#
# The PC is kept awake for as long as this script runs: the script itself asks
# Windows not to sleep (SetThreadExecutionState, below), and so do the long
# Python steps (common.keep_awake). The request ends when the script ends,
# however it ends, and Windows is back on its normal sleep settings. The
# screen may turn off; that does not stop anything. The messages at the end are in Danish, for the person who looks
# after the PC (see "SÅDAN PASSER DU KØRSLEN.txt" on the Desktop).

param(
    [double]$Hours = 0,
    [switch]$CheckOnly
)

$RunFolder = $PSScriptRoot
Set-Location $RunFolder
$env:ELPRIS_RUN_CONFIG = Join-Path $RunFolder 'ml\final_run_config.json'
$Out = Join-Path $RunFolder 'ml\output\final_run'
$LogFile = Join-Path $Out 'logs\run_final.log'
New-Item -ItemType Directory -Force (Join-Path $Out 'logs') | Out-Null

function Write-Log([string]$Message) {
    $line = '{0:yyyy-MM-dd HH:mm:ss}  {1}' -f (Get-Date), $Message
    Write-Host $line
    Add-Content -Path $LogFile -Value $line -Encoding utf8
}

function Stop-Run([int]$Code, [string]$Danish) {
    [void][Elpris.Power]::SetThreadExecutionState([uint32]'0x80000000')   # ES_CONTINUOUS alone: sleep is allowed again
    Write-Host ''
    Write-Host $Danish
    try { Stop-Transcript | Out-Null } catch {}
    exit $Code
}

function Invoke-Step([string]$Name, [string[]]$Arguments, [int[]]$Allowed = @(0)) {
    Write-Log "START $Name : python $($Arguments -join ' ')"
    & python @Arguments
    $code = $LASTEXITCODE
    Write-Log "END   $Name : exit code $code"
    if ($Allowed -notcontains $code) {
        Write-Log "Stopped at $Name. Fix the cause and start run_final.ps1 again; finished work is kept."
        Stop-Run $code "KØRSLEN ER STOPPET (trin: $Name, kode $code). Intet færdigt arbejde er tabt. Start igen med START-filen. Hvis det sker igen: send et billede af dette vindue."
    }
    # The exit code is kept in a variable and not returned, so that the output of python goes
    # straight to the window (a returned value would make PowerShell collect it instead)
    $script:StepCode = $code
}

# ---- checks ----
$commit = (git rev-parse HEAD).Trim()
$dirty = git status --porcelain --untracked-files=no
Write-Log "run_final.ps1  commit $commit  config sha256 $((Get-FileHash $env:ELPRIS_RUN_CONFIG -Algorithm SHA256).Hash.ToLower())"
if ($dirty) {
    Write-Log "Uncommitted changes in tracked files:`n$($dirty -join "`n")"
    Write-Log 'Commit them first. Nothing was run.'
    exit 1
}
foreach ($needed in @('features.parquet', 'params_tuned.json', 'daily_forecasts.parquet')) {
    if (-not (Test-Path (Join-Path $Out $needed))) { Write-Log "Missing $needed in $Out. Nothing was run."; exit 1 }
}
# Stage 3 needs its stopping date, in the configuration and in the preregistration
$config = Get-Content $env:ELPRIS_RUN_CONFIG -Raw | ConvertFrom-Json
if ($null -ne $config.stage3_kappas) {
    $deadline = [datetime]::MinValue
    if (-not [datetime]::TryParseExact([string]$config.stage3_deadline, 'yyyy-MM-dd', [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::None, [ref]$deadline)) {
        Write-Log "stage3_deadline in ml\final_run_config.json is '$($config.stage3_deadline)', not a date (YYYY-MM-DD)."
        Write-Log 'Fill it in there and in ml\output\final_run\validation\preregistration.md (Amendment 2), commit, and start again. Nothing was run.'
        exit 1
    }
    $prereg = Get-Content (Join-Path $Out 'validation\preregistration.md') -Raw
    if ($prereg -match '<DATE>' -or $prereg -notmatch [regex]::Escape([string]$config.stage3_deadline)) {
        Write-Log "preregistration.md does not state the stage 3 date $($config.stage3_deadline) (Amendment 2 still has <DATE>, or another date)."
        Write-Log 'Write the same date there, commit, and start again. Nothing was run.'
        exit 1
    }
    Write-Log "Stage 3 runs until it is complete or until $($config.stage3_deadline), whichever comes first."
}
& python -c "import gurobipy as gp; m = gp.Model(); m.addVars(5000, vtype='B'); m.update(); print('Gurobi', gp.gurobi.version(), 'accepts a model of the size of the MILP')"
if ($LASTEXITCODE -ne 0) { Write-Log 'Gurobi cannot build a model of this size (license?). Nothing was run.'; exit 1 }
if ($CheckOnly) {
    $days = Join-Path $Out 'optimization_days'
    $rn = @(Get-ChildItem $days -Filter '*_rn.parquet' -ErrorAction SilentlyContinue).Count
    $cvar = @(Get-ChildItem $days -Filter '*_cvar.parquet' -ErrorAction SilentlyContinue).Count
    Write-Log "Checks passed. Saved so far: $rn risk-neutral days, $cvar CVaR days. Nothing was run (-CheckOnly)."
    exit 0
}

# ---- the run ----
# No sleep while the run is going. ES_CONTINUOUS | ES_SYSTEM_REQUIRED holds until it is cleared or
# this process ends (Windows drops the request of a process that is gone).
# https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setthreadexecutionstate
Add-Type -Namespace Elpris -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint esFlags);'
[void][Elpris.Power]::SetThreadExecutionState([uint32]'0x80000001')
Write-Log 'Sleep is blocked while the run is going.'
# Everything the window shows also goes to a log file. Python must not buffer its output for that.
$env:PYTHONUNBUFFERED = '1'
try { Start-Transcript -Path (Join-Path $Out ('logs\console_{0:yyyyMMdd_HHmmss}.log' -f (Get-Date))) | Out-Null } catch {}
Invoke-Step 'forecasts' @('ml\final\f03_forecasts.py', '--period', 'test', '--final-run')
Invoke-Step 'forecast evaluation' @('ml\final\f04_forecast_eval.py', '--period', 'test', '--final-run')
if (-not (Test-Path (Join-Path $Out 'scenarios_test.npz'))) {
    Invoke-Step 'scenarios' @('ml\final\f06_scenarios.py', '--period', 'test', '--final-run')
}
if (-not (Test-Path (Join-Path $Out 'imbalance_prices_test.parquet'))) {
    Invoke-Step 'imbalance prices' @('ml\final\f08_imbalance.py', '--period', 'test', '--final-run')
}
# f09_optimize.py ends with 0 when it has nothing left to do or a limit was reached (hours, stage 3
# date), and with 3 when a day raised an error. Such a day is tried again, up to three times in all.
$optimize = @('ml\final\f09_optimize.py', '--period', 'test', '--final-run')
if ($Hours -gt 0) { $optimize += @('--hours', "$Hours") }
$code = 3
for ($attempt = 1; $attempt -le 3 -and $code -eq 3; $attempt++) {
    Invoke-Step "optimization (attempt $attempt)" $optimize @(0, 3)
    $code = $script:StepCode
}
# The results are written from whatever is saved
Invoke-Step 'results' @('ml\final\f10_results.py', '--period', 'test', '--final-run')
if ($code -eq 3) {
    Write-Log 'run_final.ps1 stopped: a day failed three times (see failed_days.csv). The results cover what is saved.'
    Stop-Run 3 'KØRSLEN ER STOPPET, FORDI EN DAG BLEV VED MED AT FEJLE. Send et billede af dette vindue. Lad pc''en stå.'
}
if ($Hours -gt 0) {
    Write-Log 'run_final.ps1 finished this session. If optimization days are left, start it again.'
    Stop-Run 0 'DENNE OMGANG ER SLUT (tidsgrænse). Start igen med START-filen for at fortsætte.'
}
Write-Log 'run_final.ps1 finished: the run is complete or the stage 3 date has passed. The results are written.'
Stop-Run 0 'KØRSLEN ER FÆRDIG. Send et billede af dette vindue og af STATUS-vinduet. Lad pc''en stå.'

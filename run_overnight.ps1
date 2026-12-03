# Overnight run of the recentred scenarios on the remaining test days.
#
# Step 1 runs ml\diagnostics\15_demeaned_run.py --step 1. Days that are already
# saved are skipped, so this only solves the days that are missing.
# Step 2 runs ml\diagnostics\16_demeaned_summary.py on whatever is saved. It runs
# even if step 1 stopped early or failed, so there is always a summary.
#
# Start and end times and the exit code of each step are written to
# ml\output\diagnostics\overnight.log. The per-day progress of step 1 is in
# ml\output\diagnostics\optimization_days_demeaned\run_demeaned.log.
#
# Start it from any folder with:
#   powershell -ExecutionPolicy Bypass -File C:\Users\Alex\Desktop\elpris_run\run_overnight.ps1
#
# If it stops, start it again with the same command. It continues with the days
# that are not saved yet.
#
# Options:
#   -CheckOnly            run the checks and stop, without solving anything
#   -RunArgs "<arguments>" arguments for step 1 instead of "--step 1", in one
#                         quoted string, for example -RunArgs "--step 1 --hours 8"

param(
    [switch]$CheckOnly,
    [string[]]$RunArgs = @('--step', '1')
)

# With -File the arguments arrive as one string, so split it into separate arguments
$RunArgs = @($RunArgs | ForEach-Object { $_ -split '[,\s]+' } | Where-Object { $_ })

# The run folder is the folder this script is in, whatever folder it was started from
$RunFolder = $PSScriptRoot
Set-Location $RunFolder

$DiagFolder = Join-Path $RunFolder 'ml\output\diagnostics'
$DayFolder = Join-Path $DiagFolder 'optimization_days_demeaned'
$LogFile = Join-Path $DiagFolder 'overnight.log'

function Write-Log([string]$Message) {
    $line = '{0:yyyy-MM-dd HH:mm:ss}  {1}' -f (Get-Date), $Message
    Write-Host $line
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
}

function Stop-WithMessage([string]$Message) {
    Write-Host ''
    Write-Host "CANNOT START: $Message" -ForegroundColor Red
    if (Test-Path $DiagFolder) { Write-Log "CANNOT START: $Message" }
    exit 2
}

function Get-SavedDays {
    if (-not (Test-Path $DayFolder)) { return 0 }
    return @(Get-ChildItem $DayFolder -Filter '*_rn.parquet').Count
}

Write-Host "Run folder: $RunFolder"
Write-Host 'Checking the folder and the Python environment ...'

# The files the two steps need
$needed = @(
    'ml\diagnostics\15_demeaned_run.py',
    'ml\diagnostics\16_demeaned_summary.py',
    'ml\diagnostics\run_tools.py',
    'ml\diagnostics\diag_common.py',
    'ml\optimization_runs.py',
    'ml\battery_models.py',
    'ml\config.py',
    'ml\output\scenarios_test.npz',
    'ml\output\imbalance_prices_test.parquet'
)
foreach ($file in $needed) {
    if (-not (Test-Path (Join-Path $RunFolder $file))) {
        Stop-WithMessage "$file is missing in $RunFolder. This script must sit in the elpris_run folder, next to ml\."
    }
}

# The summary compares with the original run, so its day files must be there
$originalDays = @(Get-ChildItem (Join-Path $RunFolder 'ml\output\optimization_days') -Filter '*_rn.parquet' -ErrorAction SilentlyContinue).Count
if ($originalDays -ne 363) {
    Stop-WithMessage "ml\output\optimization_days has $originalDays risk-neutral day files, 363 expected."
}

# Python must be on the PATH
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    Stop-WithMessage 'python was not found on the PATH. Open a terminal where "python --version" works.'
}

# The packages must import and the Gurobi license must allow the full model.
# A 3000-variable model is above the limit of the size-limited pip license,
# the same check as in ml\check_setup.py.
$checkCode = @'
import sys
import numpy, pandas, pyarrow, scipy
import gurobipy as gp
with gp.Env(params={'OutputFlag': 0}) as env, gp.Model(env=env) as m:
    x = m.addVars(3000, vtype=gp.GRB.BINARY)
    m.setObjective(x.sum(), gp.GRB.MAXIMIZE)
    m.optimize()
    assert m.Status == gp.GRB.OPTIMAL
print('Python', sys.version.split()[0], '| Gurobi', '.'.join(str(v) for v in gp.gurobi.version()), '| full license OK')
'@
$checkOutput = & python -c $checkCode
if ($LASTEXITCODE -ne 0) {
    Stop-WithMessage 'The Python check failed (a package does not import, or the Gurobi license is missing or size-limited). See the error above. Run "python ml\check_setup.py" for details.'
}
Write-Host "  $checkOutput"

# Two optimization runs at the same time would share the processor and both
# would get less done within the 300 s limit
$running = @(Get-CimInstance Win32_Process | Where-Object {
    $_.Name -match '^python' -and $_.CommandLine -match '15_demeaned_run|09_optimize_days|17_tight_gap_check'
})
if ($running.Count -gt 0) {
    Stop-WithMessage "An optimization run is already going (process id $($running[0].ProcessId)). Wait for it or stop it first."
}

$savedBefore = Get-SavedDays
Write-Host "  Recentred days saved so far: $savedBefore of 363"
Write-Host 'All checks passed.'
if ($CheckOnly) {
    Write-Host 'Check only: nothing was started.'
    exit 0
}

$started = Get-Date
$exit15 = $null
$exit16 = $null
Write-Log "=== OVERNIGHT RUN START. Folder $RunFolder. $checkOutput. Days saved: $savedBefore of 363."

try {
    Write-Log "STEP 1 START: python ml\diagnostics\15_demeaned_run.py $($RunArgs -join ' ')"
    & python ml\diagnostics\15_demeaned_run.py @RunArgs
    $exit15 = $LASTEXITCODE
}
finally {
    # This block also runs when step 1 fails or the script is stopped with Ctrl+C
    $savedAfter = Get-SavedDays
    $code15 = if ($null -eq $exit15) { 'none (interrupted before it ended)' } else { $exit15 }
    Write-Log "STEP 1 END: exit code $code15. Days saved: $savedAfter of 363 ($($savedAfter - $savedBefore) new)."

    Write-Log 'STEP 2 START: python ml\diagnostics\16_demeaned_summary.py'
    # The summary is long, so it goes to the markdown file and not to the screen
    & python ml\diagnostics\16_demeaned_summary.py | Out-Null
    $exit16 = $LASTEXITCODE
    Write-Log "STEP 2 END: exit code $exit16. Summary in ml\output\diagnostics\demeaned_summary.md"

    $hours = ((Get-Date) - $started).TotalHours.ToString('0.0', [cultureinfo]::InvariantCulture)
    Write-Log "=== OVERNIGHT RUN END after $hours h. Step 1 exit code $code15, step 2 exit code $exit16. Days saved: $savedAfter of 363."
    if ($savedAfter -lt 363) {
        Write-Log 'Not all days are saved. Start this script again with the same command to continue.'
    }
}

if ($null -eq $exit15 -or $exit15 -ne 0) { exit 1 }
exit $exit16

# foc_ref_c11 编译与仿真回归脚本（Windows PowerShell）
$ErrorActionPreference = "Stop"
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$exe = Join-Path $dir "_tmp_foc_ref_test.exe"

$srcs = @(
    (Join-Path $dir "iq_math.c"),
    (Join-Path $dir "svpwm_1r.c"),
    (Join-Path $dir "flux_obs.c"),
    (Join-Path $dir "foc_ctrl.c"),
    (Join-Path $dir "pmsm_sim.c"),
    (Join-Path $dir "main_test.c")
)

& gcc -std=c11 -O2 -Wall -Wextra -Werror -pedantic @srcs -o $exe -lm
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

try {
    & $exe
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    if (Test-Path $exe) { Remove-Item $exe -Force }
}

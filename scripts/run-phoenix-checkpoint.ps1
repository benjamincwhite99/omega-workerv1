param(
    [string]$SourceRoot = 'C:\Users\Ben\Desktop\3d Model Pipeline Worker\vggt-dsine-refiner',
    [string]$OutputDirectory = 'artifacts\omega-phoenix-v1'
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$wslRepo = (wsl.exe -d Ubuntu-24.04 -- wslpath -a $repo).Trim()
$wslSource = (wsl.exe -d Ubuntu-24.04 -- wslpath -a $SourceRoot).Trim()

wsl.exe -d Ubuntu-24.04 -- bash -lc @"
set -euo pipefail
cd '$wslRepo'
export PYTHONPATH=src
PY=/home/ben/aiworker/.venv/bin/python

`$PY workers/run_omega_checkpoint.py \
  --carrier '$wslSource/artifacts/phoenix/fresh_video_run_v2/recon_clean_patch76_newdonor_patch17_final500k_20260721_001/model_500k_native.ply' \
  --validated-donor-patches '$wslSource/artifacts/phoenix/fresh_video_run_v2/depth_donor_masked_vs_clean_patch17_evenvalidated_s2_c2_f050_20260721_001/validated_depth_donor_patches.npz' \
  --output-dir '$OutputDirectory' \
  --verify-phoenix-inputs
"@

#!/usr/bin/env bash
set -euo pipefail

if [[ $# -gt 1 || (${1:-} != "" && ${1:-} != "--check") ]]; then
  echo "Usage: bash run-on-pc.sh [--check]" >&2
  exit 2
fi

bundle=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd "$bundle"
if [[ $(uname -s) != Linux || $(uname -m) != x86_64 ]]; then
  echo "This handoff is for x86-64 Linux and an AMD ROCm-capable GPU." >&2
  exit 2
fi
if [[ ! -r /dev/kfd || ! -w /dev/kfd ]]; then
  echo "Your user cannot access /dev/kfd. Check AMD driver/ROCm access before installing model packages." >&2
  echo "https://rocm.docs.amd.com/projects/radeon-ryzen/en/latest/" >&2
  exit 2
fi
if [[ ! -f SHA256SUMS || ! -f code/memesurv/prompts.py || ! -f run/outputs/html_provenance.json ]]; then
  echo "Run from the extracted PC handoff, not directly from the Git checkout." >&2
  exit 2
fi
sha256sum --quiet -c SHA256SUMS

interpreter="$bundle/.venv/bin/python"
if [[ ! -x "$interpreter" ]]; then
  interpreter=${PYTHON_BIN:-python3}
  if [[ -z ${PYTHON_BIN:-} ]] && command -v python3.12 >/dev/null; then
    interpreter=python3.12
  fi
fi
if ! "$interpreter" -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))'; then
  echo "Use Python 3.12 for these pinned dependencies; set PYTHON_BIN to its executable." >&2
  echo "If .venv already exists with a different Python, use a fresh handoff directory." >&2
  exit 2
fi
if [[ ! -x .venv/bin/python ]]; then
  "$interpreter" -m venv .venv
fi
py="$bundle/.venv/bin/python"
if ! "$py" -c 'import torch; assert torch.version.hip' >/dev/null 2>&1; then
  "$py" -m pip install 'torch==2.14.1' --index-url https://download.pytorch.org/whl/rocm7.2
fi
if [[ ! -f .venv/.memecoin-rocm-deps ]]; then
  "$py" -m pip install -r requirements-rocm.txt
  touch .venv/.memecoin-rocm-deps
fi

export PYTHONPATH="$bundle/code"
export PYTHONUNBUFFERED=1 TOKENIZERS_PARALLELISM=false
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}" MKL_NUM_THREADS="${MKL_NUM_THREADS:-4}"
export HF_HUB_DISABLE_XET="${HF_HUB_DISABLE_XET:-1}"

# This runs an actual small NF4 GPU operation, without any model downloads.
"$py" -m memesurv.fixed_horizon_models rocm-preflight | tee run/outputs/rocm_preflight.json
if [[ ${1:-} == "--check" ]]; then
  exit 0
fi

# The first run downloads the pinned weights. Each prompted setting journals
# scores separately; rerun this command to resume on the same backend.
"$py" -m memesurv.fixed_horizon_models suite --root "$bundle/run" --backend rocm

archive="$bundle/memecoin-pc-results.tar.gz"
tar -czf "$archive.tmp" -C "$bundle/run" outputs name_only/outputs masked/outputs
mv "$archive.tmp" "$archive"
echo "Finished. Return $archive for the independent metric review."

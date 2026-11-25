# Run the frozen website study on the AMD PC

Use the **private PC handoff bundle linked from PR #23**. No source checkout is needed
to run it. The archive includes the code, prompts, frozen October website text and
split, and the already-completed indicator, TF-IDF and FinBERT predictions.
The exact prompt templates are in `code/memesurv/prompts.py` in the extracted bundle.

On the Linux PC, after downloading the bundle:

```bash
tar -xzf memecoin-pc-handoff.tar.gz
cd memecoin-pc-handoff
bash run-on-pc.sh
```

The script uses only a local `.venv`, expects a working AMD Linux driver and access to
`/dev/kfd`, and checks a real ROCm 4-bit NF4 operation before downloading model weights.
Python **3.12 is required** for this pinned handoff. Do not default to a newer system Python:
pandas 2.3.3 has no Python 3.15 wheel. Set `PYTHON_BIN` to the full executable path if it is
not on `PATH`; with an existing uv-managed installation, use
`PYTHON_BIN="$(uv python find 3.12)" bash run-on-pc.sh --check`.
`bash run-on-pc.sh --check` checks the bundle and ROCm setup without downloading model
weights. The AMD GPU check has to run on the PC; the Mac cannot verify the AMD driver.
No system drivers are installed by this script.
Check free VRAM before loading models; an already-running Ollama model can occupy most of
a 16 GiB card. Ask its user before unloading it, and do not delete installed weights.

Expect roughly 30 GB of pinned Hugging Face weights on the first run, plus ROCm packages,
and allow at least 45 GB of free disk space. No paid service or Hugging Face key is required.
The run repeats **all four prompted comparisons** on the same ROCm/NF4 backend. Do not
copy over the Mac's partial MLX scores or run this in the old Mac results directory.
The frozen splits, labels and precomputed CPU scores stay the same.

If interrupted, run `bash run-on-pc.sh` again in the same extracted folder. Complete
prediction files are reused and partial prompted runs resume from the per-coin journal.
When it finishes, return `memecoin-pc-results.tar.gz`. That archive contains results,
scores and controls, not model weights or raw website archives. It is still a
checkpoint until the independent metrics review passes.

When continuing from a source checkout, keep the downloaded archive and extracted original
unchanged. Copy only its `run/` directory into a new, gitignored data root and invoke the
checkout's `memesurv.fixed_horizon_models` with that root. Never patch code inside a checksummed
handoff or reuse prompted predictions from a different scoring implementation. The source
runner records a prompt/scorer/retrieval code hash and refuses such reuse.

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
If necessary, choose a Python 3.12 interpreter with `PYTHON_BIN=python3.12 bash run-on-pc.sh`.
`bash run-on-pc.sh --check` checks the bundle and ROCm setup without downloading model
weights. The AMD GPU check has to run on the PC; the Mac cannot verify the AMD driver.
No system drivers are installed by this script.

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

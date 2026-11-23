"""Command-line entry point.

  python run.py demo                      # offline smoke test on synthetic data
  python run.py prepare --root /path      # then: pilot, snapshot-a, snapshot-b, labels, stage1,
                                          #       text, split, baseline, finbert, lm, groq, evaluate
  python run.py lm --model qwen --mode rag --root /path
"""
import argparse

from memesurv import pipeline as P

STAGES = ["demo", "status", "prepare", "pilot", "snapshot-a", "snapshot-b", "labels", "stage1", "text",
          "split", "baseline", "finbert", "lm", "groq", "evaluate"]

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=STAGES)
    ap.add_argument("--root", default="project_data")
    ap.add_argument("--model", default="qwen", choices=["fingpt", "finma", "qwen"])
    ap.add_argument("--mode", default="zero", choices=["zero", "icl", "rag"])
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    if a.stage == "demo":
        P.run_demo(a.root)
    else:
        cfg = P.setup(a.root)
        {"status": lambda: P.status(cfg), "prepare": lambda: P.prepare(cfg), "pilot": lambda: P.pilot(cfg),
         "snapshot-a": lambda: P.snapshot(cfg, "a"), "snapshot-b": lambda: P.snapshot(cfg, "b"),
         "labels": lambda: P.make_labels(cfg), "stage1": lambda: P.stage1(cfg),
         "text": lambda: P.website_text(cfg), "split": lambda: P.split(cfg), "baseline": lambda: P.baseline(cfg),
         "finbert": lambda: P.finbert(cfg), "lm": lambda: P.lm(cfg, a.model, a.mode, a.limit),
         "groq": lambda: P.groq(cfg, limit=a.limit), "evaluate": lambda: P.evaluate(cfg)}[a.stage]()

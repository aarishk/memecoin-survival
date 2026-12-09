"""Fine-tune FinBERT to predict survival from website text (Assignment 2 style)."""
from __future__ import annotations

import copy

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from .config import Config
from .webtext import truncate_words


def _texts(df: pd.DataFrame, max_words: int) -> list[str]:
    return [f"{n} ({s}). {truncate_words(t, max_words)}" for n, s, t in zip(df["name"], df["symbol"], df["text"])]


def run_finbert(cfg: Config, df: pd.DataFrame, name: str = "finbert",
                selection=roc_auc_score) -> pd.DataFrame:
    """Train on the train split, pick the best epoch on validation, score val and test.

    Writes predictions/finbert.csv and outputs/finbert_training_log.csv.
    """
    import torch
    from torch.utils.data import DataLoader
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    spec = cfg.models[name]
    torch.manual_seed(cfg.seed)
    np.random.seed(cfg.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    tok = AutoTokenizer.from_pretrained(spec["model_id"], revision=spec.get("revision"))
    model = AutoModelForSequenceClassification.from_pretrained(
        spec["model_id"], revision=spec.get("revision"), use_safetensors=spec.get("use_safetensors"),
        num_labels=2, ignore_mismatched_sizes=True).to(device)
    max_len = min(cfg.finbert_max_len, getattr(model.config, "max_position_embeddings", 512))

    parts = {s: df[df["split"] == s].reset_index(drop=True) for s in ("train", "val", "test")}

    def encode(frame):
        enc = tok(_texts(frame, cfg.max_words), truncation=True, max_length=max_len,
                  padding="max_length", return_tensors="pt")
        return enc["input_ids"], enc["attention_mask"]

    def loader(frame, shuffle):
        ids, mask = encode(frame)
        y = torch.tensor(frame["survive"].values, dtype=torch.long)
        ds = torch.utils.data.TensorDataset(ids, mask, y)
        return DataLoader(ds, batch_size=cfg.finbert_batch, shuffle=shuffle)

    def predict(frame):
        model.eval()
        out = []
        with torch.no_grad():
            for ids, mask, _ in loader(frame, False):
                logits = model(input_ids=ids.to(device), attention_mask=mask.to(device)).logits.float()
                out.append(torch.softmax(logits, -1)[:, 1].cpu().numpy())
        return np.concatenate(out) if out else np.array([])

    y_train = parts["train"]["survive"].values
    n_pos, n_neg = max(1, int(y_train.sum())), max(1, int((1 - y_train).sum()))
    weights = torch.tensor([len(y_train) / (2 * n_neg), len(y_train) / (2 * n_pos)], dtype=torch.float, device=device)
    loss_fn = torch.nn.CrossEntropyLoss(weight=weights)
    opt = torch.optim.AdamW(model.parameters(), lr=cfg.finbert_lr, weight_decay=0.01)
    train_loader = loader(parts["train"], True)
    total_steps = max(1, cfg.finbert_epochs * len(train_loader))
    sched = torch.optim.lr_scheduler.LinearLR(opt, start_factor=1.0, end_factor=0.0, total_iters=total_steps)
    use_amp = device.type == "cuda"
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    best_metric, best_state, log = -1.0, None, []
    for epoch in range(1, cfg.finbert_epochs + 1):
        model.train()
        losses = []
        for ids, mask, y in train_loader:
            opt.zero_grad()
            with torch.autocast(device_type=device.type, enabled=use_amp):
                logits = model(input_ids=ids.to(device), attention_mask=mask.to(device)).logits
            loss = loss_fn(logits.float(), y.to(device))
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt)
            scaler.update()
            sched.step()
            losses.append(loss.item())
        val_p = predict(parts["val"])
        y_val = parts["val"]["survive"].values
        auc = roc_auc_score(y_val, val_p) if len(set(y_val)) == 2 else float("nan")
        ap = average_precision_score(y_val, val_p) if len(set(y_val)) == 2 else float("nan")
        value = selection(y_val, val_p) if len(set(y_val)) == 2 else float("nan")
        log.append({"epoch": epoch, "train_loss": float(np.mean(losses)), "val_auroc": auc, "val_ap": ap})
        print(f"  [finbert] epoch {epoch}: train loss {np.mean(losses):.4f}, val AUROC {auc:.3f}, val AP {ap:.3f}")
        if best_state is None or value > best_metric:
            best_metric = value if np.isfinite(value) else best_metric
            best_state = copy.deepcopy({k: v.detach().cpu() for k, v in model.state_dict().items()})
    model.load_state_dict(best_state)

    frames = []
    for s in ("val", "test"):
        o = parts[s][["token_id", "split"]].copy()
        o["score"] = predict(parts[s])
        frames.append(o)
    out = pd.concat(frames, ignore_index=True)
    out.to_csv(cfg.preds_dir / f"{name}.csv", index=False)
    pd.DataFrame(log).to_csv(cfg.out_dir / "finbert_training_log.csv", index=False)
    print(f"[finbert] best validation {selection.__name__}: {best_metric:.3f}; scored {len(out)} coins.")
    return out

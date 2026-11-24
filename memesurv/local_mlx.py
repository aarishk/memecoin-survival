"""Optional Apple Silicon backend for the pinned Qwen and FinGPT checkpoints."""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .lm import YesNoScorer, answer_token_ids


def merge_fingpt(model, path: Path) -> None:
    """Fold the original PEFT q/k/v updates into the floating-point base weights."""
    import mlx.core as mx
    import torch

    spec = json.loads((path / "adapter_config.json").read_text())
    if (spec["peft_type"] != "LORA" or spec["bias"] != "none" or spec["fan_in_fan_out"]
            or spec.get("use_rslora") or spec.get("use_dora") or spec.get("modules_to_save")):
        raise ValueError("Unexpected FinGPT adapter configuration.")
    targets = set(spec["target_modules"])
    if targets != {"q_proj", "k_proj", "v_proj"}:
        raise ValueError("Unexpected FinGPT LoRA target layers.")
    tensors = torch.load(path / "adapter_model.bin", map_location="cpu", weights_only=True)
    projections = {f"model.layers.{i}.self_attn.{target}": getattr(layer.self_attn, target)
                   for i, layer in enumerate(model.layers) for target in targets}
    key = lambda name, side: f"base_model.model.{name}.lora_{side}.weight"
    if set(tensors) != {key(name, side) for name in projections for side in ("A", "B")}:
        raise ValueError("FinGPT adapter does not match the base weights.")
    for name, layer in projections.items():
        a, b = (mx.array(tensors[key(name, side)].float().numpy()) for side in ("A", "B"))
        out_features, in_features = layer.weight.shape
        if a.shape != (spec["r"], in_features) or b.shape != (out_features, spec["r"]):
            raise ValueError(f"Invalid LoRA shape for {name}.")
        weight = layer.weight
        layer.weight = (weight.astype(mx.float32) + (b @ a) * (spec["lora_alpha"] / spec["r"])).astype(weight.dtype)


def checkpoint(spec: dict, cache: Path) -> Path:
    """Quantize a pinned HF snapshot locally and cache it without editing the originals."""
    from huggingface_hub import snapshot_download
    from mlx_lm import load
    from mlx_lm.utils import quantize_model, save

    revisions = [spec["revision"], spec.get("adapter_revision") or "no-adapter"]
    path = cache / ("mlx-affine4-g64-" + "-".join(revisions))
    if path.is_dir():
        return path
    source = snapshot_download(spec["model_id"], revision=spec["revision"],
                               allow_patterns=["*.safetensors", "*.json", "*.model", "*.txt"])
    model, tokenizer, config = load(source, lazy=True, return_config=True)
    if spec.get("adapter_id"):
        adapter = snapshot_download(spec["adapter_id"], revision=spec["adapter_revision"],
                                    allow_patterns=["adapter_config.json", "adapter_model.bin"])
        merge_fingpt(model, Path(adapter))
    model, config = quantize_model(model, config, group_size=64, bits=4)
    with TemporaryDirectory(dir=cache, prefix="mlx-convert-") as scratch:
        temp = Path(scratch) / "model"
        save(temp, source, model, tokenizer, config)
        temp.rename(path)
    return path


class MLXYesNoScorer(YesNoScorer):
    def __init__(self, spec: dict, cache: Path):
        import mlx.core as mx
        from mlx_lm import load

        if not mx.metal.is_available():
            raise RuntimeError("The MLX backend requires an Apple Silicon GPU.")
        self.mx = mx
        self.model, self.tok = load(str(checkpoint(spec, cache)))
        self.style = spec["style"]
        self.max_prompt_tokens = spec["max_prompt_tokens"]
        self.yes_ids, self.no_ids = answer_token_ids(self.tok)
        self.model.eval()

    def encode(self, user_prompt):
        from .prompts import as_instruction_prompt

        if self.style == "chat":
            ids = self.tok.apply_chat_template([{"role": "user", "content": user_prompt}],
                                               tokenize=True, add_generation_prompt=True)
            if hasattr(ids, "input_ids"):
                ids = ids.input_ids
        else:
            ids = self.tok.encode(as_instruction_prompt(user_prompt), add_special_tokens=True)
        return {"input_ids": self.mx.array([ids])}

    def score(self, build_prompt):
        mx = self.mx
        ids = self._fit_prompt(build_prompt)["input_ids"]
        last = self.model.model(ids)[:, -1:, :]
        head = self.model.model.embed_tokens.as_linear if self.model.args.tie_word_embeddings else self.model.lm_head
        prob = mx.softmax(head(last)[0, 0].astype(mx.float32))
        yes_ids, no_ids = mx.array(self.yes_ids), mx.array(self.no_ids)
        yes = prob[yes_ids].sum().item()
        mass = yes + prob[no_ids].sum().item()
        return yes / mass if np.isfinite(mass) and mass > 0 else float("nan"), mass, ids.shape[1]

    def close(self):
        del self.model
        self.mx.clear_cache()

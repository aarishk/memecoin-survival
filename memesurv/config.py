"""Project settings. Everything a teammate may want to change lives here."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# Data source: MemeChain (Mongardini & Mei, 2026), Zenodo record 18246856
# ---------------------------------------------------------------------------
ZENODO_URL = "https://zenodo.org/records/18246856/files/data.zip?download=1"
ZENODO_MD5 = "ee341d14684471ce1da6a8599b422e6e"

# MemeChain's market snapshot was taken in mid-October 2024.
SNAPSHOT_DATE = "2024-10-15"

# MemeChain `platform` values -> DexScreener chain ids. Unknown values raise an
# error that lists what was found, so add any missing spelling here.
CHAIN_ALIASES = {
    "ethereum": "ethereum", "eth": "ethereum", "erc20": "ethereum", "erc-20": "ethereum",
    "bsc": "bsc", "bnb": "bsc", "binance": "bsc", "binance-smart-chain": "bsc",
    "binance smart chain": "bsc", "bnb smart chain": "bsc", "bnb-smart-chain": "bsc",
    "bnb chain": "bsc", "bep20": "bsc",
    "base": "base",
    "solana": "solana", "sol": "solana", "spl": "solana",
}
EVM_CHAINS = {"ethereum", "bsc", "base"}  # addresses are case-insensitive here

# ---------------------------------------------------------------------------
# Models. Swap ids here if your course notebook uses different ones.
# ---------------------------------------------------------------------------
MODELS = {
    # Fine-tuned encoder (Assignment 2 style).
    "finbert": {"model_id": "ProsusAI/finbert"},
    # FinGPT = Llama-2 base + FinGPT LoRA adapter. The NousResearch mirror of the
    # base weights is not gated; replace with the ids in the course notebook if
    # they differ.
    "fingpt": {
        "model_id": "NousResearch/Llama-2-7b-chat-hf",
        "adapter_id": "FinGPT/fingpt-mt_llama2-7b_lora",
        "style": "instruction", "max_prompt_tokens": 3500,
    },
    # FinMA (PIXIU). Full-precision weights, a download of tens of GB; see README.
    "finma": {"model_id": "TheFinAI/finma-7b-full", "style": "instruction",
              "tokenizer_fallback": "TheFinAI/finma-7b-nlp", "max_prompt_tokens": 1900},   # LLaMA-1 context is 2,048 tokens
    # Open general-purpose model used for zero-shot, in-context learning and RAG.
    "qwen": {"model_id": "Qwen/Qwen2.5-7B-Instruct", "style": "chat", "max_prompt_tokens": 6000},
}
GROQ_MODEL = "llama-3.3-70b-versatile"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


@dataclass
class Config:
    """Paths and experiment settings.

    root : folder that holds data, caches and outputs (on Colab: a Drive folder).
    demo : True runs the whole pipeline on a small synthetic dataset with a mock
           DexScreener and tiny random models. Demo results are written to a
           separate folder and are meaningless except as a plumbing check.
    """
    root: Path
    demo: bool = False
    seed: int = 42

    # Survival label (applied to each DexScreener snapshot)
    vol_threshold: float = 100.0      # 24-hour volume, USD
    liq_threshold: float = 1000.0     # pool liquidity, USD
    snapshot_tags: tuple = ("a", "b")  # two checks a few days apart

    # Website text
    min_words: int = 40               # fewer visible words = not readable
    max_words: int = 350              # words of website text shown to a model
    example_words: int = 110          # words per in-context / retrieved example

    # Splits (coins with a readable website)
    test_size: float = 0.5   # share of readable-site coins held out for testing (or a count if >= 1)
    val_size: int = 300

    # Prompting
    n_icl_examples: int = 8
    n_rag_neighbours: int = 5
    retriever: str = "minilm"         # "minilm" or "tfidf"
    max_prompt_tokens: int = 3500

    # FinBERT fine-tuning
    finbert_epochs: int = 4
    finbert_lr: float = 2e-5
    finbert_batch: int = 16
    finbert_max_len: int = 512

    # Evaluation
    n_boot: int = 2000

    models: dict = field(default_factory=lambda: {k: dict(v) for k, v in MODELS.items()})

    def __post_init__(self):
        self.root = Path(self.root)
        for d in (self.raw_dir, self.cache_dir, self.out_dir, self.preds_dir, self.fig_dir):
            d.mkdir(parents=True, exist_ok=True)

    # -- folders -----------------------------------------------------------
    @property
    def _suffix(self) -> str:
        return "_demo" if self.demo else ""

    @property
    def raw_dir(self) -> Path:        # unzipped MemeChain files
        return self.root / f"data{self._suffix}"

    @property
    def cache_dir(self) -> Path:      # intermediate tables, API responses
        return self.root / f"cache{self._suffix}"

    @property
    def out_dir(self) -> Path:        # tables and figures for the slides
        return self.root / f"outputs{self._suffix}"

    @property
    def preds_dir(self) -> Path:      # one CSV of scores per model
        return self.out_dir / "predictions"

    @property
    def fig_dir(self) -> Path:
        return self.out_dir / "figures"

    def cache(self, name: str) -> Path:
        return self.cache_dir / name


from datasets import load_dataset
import pandas as pd

DATASET = "HYUKI5/StephanAkkerman__financial-tweets-crypto"

print("Loading tweet dataset...")

dataset = load_dataset(DATASET, split="train")

df = dataset.to_pandas()

print("\nDATASET SHAPE")
print(df.shape)

print("\nCOLUMNS")
print(df.columns.tolist())

print("\nSAMPLE RECORDS")
print(df[[
    "created_at",
    "text",
    "tickers",
    "sentiment_label",
    "source"
]].head(10).to_string())

# Convert timestamps to UTC
df["created_at"] = pd.to_datetime(
    df["created_at"], utc=True, errors="coerce"
)

print("\nDATE COVERAGE")
print("Start:", df["created_at"].min())
print("End:", df["created_at"].max())

print("\nSOURCE COUNTS")
print(df["source"].value_counts(dropna=False))

print("\nTOP TICKERS")
print(
    df["tickers"]
    .dropna()
    .explode()
    .value_counts()
    .head(30)
)

df.to_parquet(
    "data/raw/crypto_tweets_original.parquet",
    index=False
)

print("\nSaved original dataset.")


import pandas as pd

df = pd.read_parquet("data/raw/crypto_tweets_original.parquet")

web = df[df["source"].isin(["web", "both"])].copy()

print("WEB RECORDS:", len(web))

for col in [
    "created_at",
    "url",
    "user_name",
    "user_screen_name",
    "tweet_type",
    "categories",
    "channels",
    "tickers",
    "text",
]:
    if col in web.columns:
        print(f"\n--- {col} ---")
        print(web[col].dropna().head(10).to_string(index=False))

print("\nURL DOMAIN COUNTS")
web["url_domain"] = (
    web["url"].dropna()
    .astype(str)
    .str.extract(r"https?://(?:www\\.)?([^/]+)")[0]
)
print(web["url_domain"].value_counts().head(20))

print("\nWEB TWEET TYPES")
print(web["tweet_type"].value_counts(dropna=False))

print("\nWEB CATEGORIES")
print(web["categories"].explode().value_counts().head(20))

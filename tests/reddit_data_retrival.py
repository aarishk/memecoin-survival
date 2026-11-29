
import requests
import pandas as pd

BASE_URL = "https://arctic-shift.photon-reddit.com"

params = {
    "subreddit": "ethtrader",
    "query": "PEPE",  # Replace with a token's verified search term
    "after": "2024-10-15",
    "before": "2024-11-15",
    "sort": "asc",
    "limit": 100,
    "fields": (
        "id,created_utc,subreddit,title,selftext,"
        "num_comments,score,retrieved_on"
    )
}

response = requests.get(
    f"{BASE_URL}/api/posts/search",
    params=params,
    timeout=60
)

response.raise_for_status()

records = response.json().get("data", [])
df = pd.DataFrame(records)

print("Posts collected:", len(df))
print(df.head())

import snscrape.modules.twitter as sntwitter
import pandas as pd

# Kata kunci yang mau dicek (nanti bisa kita ganti-ganti / pakai watchlist)
QUERY = "airdrop lang:en"   # cari tweet yang ada kata "airdrop" dan bahasa Inggris
LIMIT = 50                  # ambil maksimal 50 tweet dulu

tweets = []

print(f"Mengambil maksimal {LIMIT} tweet untuk query: {QUERY!r} ...")

for i, tweet in enumerate(sntwitter.TwitterSearchScraper(QUERY).get_items()):
    if i >= LIMIT:
        break
    tweets.append({
        "date": tweet.date,
        "user": tweet.user.username,
        "content": tweet.content,
        "like": tweet.likeCount,
        "retweet": tweet.retweetCount,
        "reply": tweet.replyCount,
        "url": tweet.url,
    })

df = pd.DataFrame(tweets)
print(f"Berhasil ambil {len(df)} tweet")

# Tampilkan 5 baris pertama di terminal
print(df.head())

# Simpan ke file CSV biar bisa dilihat di Excel / VS Code
df.to_csv("sample_tweets.csv", index=False)
print("Data disimpan ke file: sample_tweets.csv")

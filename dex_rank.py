import glob
import pandas as pd

# ==============================
# 1. Pilih chain yang mau difokuskan
#    Kosongkan list = semua chain
# ==============================
FOCUS_CHAINS = [
    # contoh:
    # "base",
    # "eth",
    # "solana",
    # "bsc",
]

# ==============================
# 2. Ambil file hasil scrape terbaru
# ==============================
files = sorted(glob.glob("dex_boosted_*.csv"))
if not files:
    print("Tidak ada file dex_boosted_*.csv, jalankan dulu: python dex_scrape.py")
    raise SystemExit

latest = files[-1]
print(f"Memakai file: {latest}")

df = pd.read_csv(latest)

# Kalau mau fokus chain tertentu
if FOCUS_CHAINS:
    before = len(df)
    df = df[df["chainId"].isin(FOCUS_CHAINS)]
    print(f"Filter chain {FOCUS_CHAINS}: {before} -> {len(df)} baris")

if df.empty:
    print("Setelah filter, tidak ada data.")
    raise SystemExit

# ==============================
# 3. Kalau belum ada kolom 'score', buat lagi (cadangan)
# ==============================
if "score" not in df.columns:
    df["score"] = (
        df["volumeH24"].fillna(0) * 0.0005
        + (df["buysH24"].fillna(0) + df["sellsH24"].fillna(0)) * 1.0
        + df["liquidityUsd"].fillna(0) * 0.0002
        + df["priceChangeH24"].fillna(0) * 2.0
    )

df_sorted = df.sort_values("score", ascending=False)

# ==============================
# 4. Tampilkan TOP 20 di terminal
# ==============================
cols = [
    "chainId",
    "dexId",
    "baseSymbol",
    "quoteSymbol",
    "volumeH24",
    "liquidityUsd",
    "priceChangeH24",
    "buysH24",
    "sellsH24",
    "score",
    "pairUrl",
]

cols = [c for c in cols if c in df_sorted.columns]

print("\n🔥 TOP 20 PAIR BERDASARKAN SCORE:")
print(df_sorted[cols].head(20).to_string(index=False))

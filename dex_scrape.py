import time
from datetime import datetime

import pandas as pd
import requests

# --------- FUNGSI PANGGIL API DEXSCREENER --------- #

def get_top_boosted(limit_tokens: int = 30):
    """
    Ambil daftar token yang punya boost paling aktif di Dexscreener.
    Sumber: /token-boosts/top/v1 (tanpa API key, tapi ada rate limit resmi).
    """
    url = "https://api.dexscreener.com/token-boosts/top/v1"
    resp = requests.get(url, timeout=10)
    resp.raise_for_status()
    data = resp.json()

    # Bentuk respons bisa dictionary atau list, jadi kita handle dua-duanya
    if isinstance(data, dict):
        # Coba beberapa nama field yang mungkin dipakai Dexscreener
        items = data.get("tokens") or data.get("boosts") or data.get("data") or []
    elif isinstance(data, list):
        items = data
    else:
        items = []

    print(f"Berhasil ambil {len(items)} token boost (sebelum limit).")
    return items[:limit_tokens]


def get_pools_for_token(chain_id: str, token_address: str):
    """
    Ambil semua pool untuk 1 token pada 1 chain.
    Endpoint: /token-pairs/v1/{chainId}/{tokenAddress}
    Dok: lihat Dexscreener API reference.:contentReference[oaicite:0]{index=0}
    """
    url = f"https://api.dexscreener.com/token-pairs/v1/{chain_id}/{token_address}"
    resp = requests.get(url, timeout=10)

    if resp.status_code != 200:
        print(f"  Gagal ambil pools untuk {chain_id} {token_address}: HTTP {resp.status_code}")
        return []

    data = resp.json()

    # Di dokumen, response bisa berupa list objek pool
    if isinstance(data, list):
        pools = data
    elif isinstance(data, dict) and "pairs" in data:
        pools = data["pairs"]
    else:
        pools = []

    print(f"  Dapat {len(pools)} pool untuk {chain_id}:{token_address}")
    return pools


# --------- MAIN PIPELINE SEDERHANA --------- #

def main():
    boosted_tokens = get_top_boosted(limit_tokens=25)

    rows = []

    for idx, t in enumerate(boosted_tokens, start=1):
        chain_id = t.get("chainId")
        token_address = t.get("tokenAddress")

        if not chain_id or not token_address:
            continue

        print(f"[{idx}/{len(boosted_tokens)}] Token {token_address} di {chain_id}")
        pools = get_pools_for_token(chain_id, token_address)

        for p in pools:
            base = p.get("baseToken", {}) or {}
            quote = p.get("quoteToken", {}) or {}
            liquidity = (p.get("liquidity") or {}).get("usd")
            volume = (p.get("volume") or {}).get("h24")
            txns = (p.get("txns") or {}).get("h24") or {}
            buys = txns.get("buys")
            sells = txns.get("sells")
            price_change = (p.get("priceChange") or {}).get("h24")
            fdv = p.get("fdv")
            pair_url = p.get("url")

            rows.append({
                "chainId": p.get("chainId"),
                "dexId": p.get("dexId"),
                "pairAddress": p.get("pairAddress"),

                "baseSymbol": base.get("symbol"),
                "baseName": base.get("name"),
                "baseAddress": base.get("address"),

                "quoteSymbol": quote.get("symbol"),
                "quoteAddress": quote.get("address"),

                "liquidityUsd": liquidity,
                "volumeH24": volume,
                "buysH24": buys,
                "sellsH24": sells,
                "priceChangeH24": price_change,
                "fdv": fdv,
                "pairUrl": pair_url,
            })

        # kecilkan kecepatan supaya sopan ke API (rate limit 300 req/min).:contentReference[oaicite:1]{index=1}
        time.sleep(0.2)

    if not rows:
        print("Tidak ada data pool yang berhasil dikumpulkan.")
        return

    df = pd.DataFrame(rows)

    # --------- Skor sederhana buat ranking degen --------- #
    # Ini cuma heuristik awal, nanti bisa kita tune lagi.
    df["score"] = (
        df["volumeH24"].fillna(0) * 0.0005
        + (df["buysH24"].fillna(0) + df["sellsH24"].fillna(0)) * 1.0
        + df["liquidityUsd"].fillna(0) * 0.0002
        + df["priceChangeH24"].fillna(0) * 2.0
    )

    df_sorted = df.sort_values("score", ascending=False)

    # Tampilkan 15 teratas di terminal
    print("\n🔥 Top 15 pair menurut skor sederhana:")
    cols_show = [
        "chainId", "dexId", "baseSymbol", "quoteSymbol",
        "volumeH24", "liquidityUsd", "priceChangeH24", "score"
    ]
    print(df_sorted[cols_show].head(15))

    # Simpan ke CSV dengan timestamp
    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    out_name = f"dex_boosted_{ts}.csv"
    df_sorted.to_csv(out_name, index=False)
    print(f"\nData lengkap disimpan ke file: {out_name}")


if __name__ == "__main__":
    main()

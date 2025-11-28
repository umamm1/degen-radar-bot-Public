import glob
import os

import pandas as pd
import requests

# ====== ISI TOKEN & CHAT ID DI SINI ======
BOT_TOKEN = "8300502350:AAHboAAF-kJVhAxsQPn7BDTyFZpfXYCharA"
CHAT_ID = "5880404293"  # biarkan sebagai string, walau angka

TOP_N = 10  # berapa banyak pair teratas yg mau dikirim


def load_latest_file():
    files = sorted(glob.glob("dex_boosted_*.csv"))
    if not files:
        raise SystemExit("Tidak ada file dex_boosted_*.csv, jalankan dulu: python dex_scrape.py")
    latest = files[-1]
    print(f"Memakai file: {latest}")
    return pd.read_csv(latest)


def build_message(df: pd.DataFrame) -> str:
    cols = [
        "chainId",
        "dexId",
        "baseSymbol",
        "quoteSymbol",
        "volumeH24",
        "liquidityUsd",
        "priceChangeH24",
        "score",
        "pairUrl",
    ]
    cols = [c for c in cols if c in df.columns]

    lines = []
    lines.append("🔥 *Degen Radar – Top Pair terbaru*")
    lines.append("")

    for i, (_, row) in enumerate(df[cols].head(TOP_N).iterrows(), start=1):
        chain = row.get("chainId", "?")
        dex = row.get("dexId", "?")
        base = row.get("baseSymbol", "?")
        quote = row.get("quoteSymbol", "?")
        vol = row.get("volumeH24", 0) or 0
        liq = row.get("liquidityUsd", 0) or 0
        pc = row.get("priceChangeH24", 0) or 0
        score = row.get("score", 0) or 0
        url = row.get("pairUrl", "")

        lines.append(
            f"*{i}. {base}/{quote}*  ({chain} · {dex})\n"
            f"  Vol24h: ${vol:,.0f} | Liq: ${liq:,.0f}\n"
            f"  Δ24h: {pc:.1f}% | Score: {score:.1f}\n"
            f"  {url}"
        )
        lines.append("")

    return "\n".join(lines)


def send_message(text: str):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": text,
        "parse_mode": "Markdown",
        "disable_web_page_preview": True,
    }
    resp = requests.post(url, data=payload, timeout=10)
    if not resp.ok:
        print("Gagal kirim pesan:", resp.status_code, resp.text)
    else:
        print("Pesan terkirim ke Telegram ✅")


def main():
    df = load_latest_file()
    msg = build_message(df)
    send_message(msg)


if __name__ == "__main__":
    main()

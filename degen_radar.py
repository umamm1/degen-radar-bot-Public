import os
import time
import glob
from datetime import datetime

import numpy as np
import pandas as pd
import requests

# ==========================
# CONFIG TELEGRAM
# ==========================

# Kalau sebelumnya kamu sudah pakai ENV:
#   setx TELEGRAM_BOT_TOKEN "xxx"
#   setx TELEGRAM_CHAT_ID "123"
# maka tidak perlu edit apa-apa di bawah.
#
# Kalau belum, ganti tulisan PUT_... dengan punyamu sendiri.

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8300502350:AAHboAAF-kJVhAxsQPn7BDTyFZpfXYCharA")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "5880404293")


def send_telegram_message(text: str) -> None:
    """Kirim pesan ke Telegram, diam kalau token/chat belum diisi."""
    if not TELEGRAM_BOT_TOKEN or "PUT_YOUR" in TELEGRAM_BOT_TOKEN:
        print("[WARN] TELEGRAM_BOT_TOKEN belum diisi.")
        return
    if not TELEGRAM_CHAT_ID or "PUT_YOUR" in TELEGRAM_CHAT_ID:
        print("[WARN] TELEGRAM_CHAT_ID belum diisi.")
        return

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "disable_web_page_preview": True,
    }
    try:
        r = requests.post(url, json=payload, timeout=15)
        if r.status_code != 200:
            print("[ERROR] Gagal kirim Telegram:", r.text)
    except Exception as e:
        print("[ERROR] Exception kirim Telegram:", e)


# ==========================
# CLEANUP FILE CSV LAMA
# ==========================

def cleanup_old_csvs(keep_last: int = 10):
    """
    Hapus file dex_boosted_filtered_*.csv lama.
    Hanya menyisakan N file terbaru (default 10).
    """
    pattern = "dex_boosted_filtered_*.csv"
    files = glob.glob(pattern)

    # sort dari yang terbaru ke yang paling lama
    files_sorted = sorted(files, key=os.path.getmtime, reverse=True)

    # file yang akan dihapus = semua kecuali N terbaru
    to_delete = files_sorted[keep_last:]

    for f in to_delete:
        try:
            os.remove(f)
            print(f"[CLEANUP] Hapus file lama: {f}")
        except Exception as e:
            print(f"[CLEANUP] Gagal hapus {f}: {e}")


# ==========================
# FETCH DATA DEXSCREENER
# ==========================

DEX_BASE_URL = "https://api.dexscreener.com"


def _get_json(url: str):
    resp = requests.get(url, timeout=20)
    resp.raise_for_status()
    return resp.json()


def fetch_top_boosted_tokens(max_tokens: int = 40):
    """
    Ambil daftar token yang lagi di-boost (biasanya lagi hype).
    Return list[(chainId, tokenAddress)].
    """
    url = f"{DEX_BASE_URL}/token-boosts/top/v1"
    try:
        data = _get_json(url)
    except Exception as e:
        print("[ERROR] Gagal ambil token-boosts/top:", e)
        return []

    boosts = []
    if isinstance(data, list):
        boosts = data
    elif isinstance(data, dict):
        # cari kemungkinan field list
        for key in ("tokens", "items", "data", "results"):
            if key in data and isinstance(data[key], list):
                boosts = data[key]
                break
        if not boosts:
            boosts = [data]
    else:
        return []

    tokens = []
    seen = set()
    for b in boosts:
        chain = b.get("chainId")
        addr = b.get("tokenAddress")
        if not chain or not addr:
            continue
        key = (chain, addr)
        if key in seen:
            continue
        seen.add(key)
        tokens.append(key)
        if len(tokens) >= max_tokens:
            break

    print(f"[INFO] Dapat {len(tokens)} token boosted.")
    return tokens


def fetch_pairs_for_token(chain_id: str, token_address: str):
    """
    Ambil semua pairs untuk 1 token (di setiap DEX) via token-pairs endpoint.
    """
    url = f"{DEX_BASE_URL}/token-pairs/v1/{chain_id}/{token_address}"
    try:
        data = _get_json(url)
    except Exception as e:
        print(f"[WARN] Gagal token-pairs {chain_id} {token_address}:", e)
        return []

    if isinstance(data, list):
        return data
    elif isinstance(data, dict) and "pairs" in data and isinstance(data["pairs"], list):
        return data["pairs"]
    else:
        return []


def flatten_pairs(pairs):
    """
    Ubah list pair DexScreener menjadi list dict datar untuk DataFrame.
    """
    rows = []

    for p in pairs:
        base = p.get("baseToken", {}) or {}
        quote = p.get("quoteToken", {}) or {}
        txns = p.get("txns", {}) or {}
        volume = p.get("volume", {}) or {}
        price_change = p.get("priceChange", {}) or {}
        liquidity = p.get("liquidity", {}) or {}
        boosts = p.get("boosts", {}) or {}

        def get_txn(window, field):
            wn = txns.get(window, {}) or {}
            return wn.get(field)

        row = {
            "chainId": p.get("chainId"),
            "dexId": p.get("dexId"),
            "pairAddress": p.get("pairAddress"),
            "pairUrl": p.get("url"),

            "baseSymbol": base.get("symbol"),
            "baseName": base.get("name"),
            "baseAddress": base.get("address"),

            "quoteSymbol": quote.get("symbol"),
            "quoteName": quote.get("name"),
            "quoteAddress": quote.get("address"),

            "priceNative": p.get("priceNative"),
            "priceUsd": p.get("priceUsd"),

            "txnsM5Buys": get_txn("m5", "buys"),
            "txnsM5Sells": get_txn("m5", "sells"),
            "txnsH1Buys": get_txn("h1", "buys"),
            "txnsH1Sells": get_txn("h1", "sells"),
            "txnsH24Buys": get_txn("h24", "buys"),
            "txnsH24Sells": get_txn("h24", "sells"),

            "buysH24": get_txn("h24", "buys"),
            "sellsH24": get_txn("h24", "sells"),

            "volumeM5": volume.get("m5"),
            "volumeH1": volume.get("h1"),
            "volumeH6": volume.get("h6"),
            "volumeH24": volume.get("h24"),

            "priceChangeM5": price_change.get("m5"),
            "priceChangeH1": price_change.get("h1"),
            "priceChangeH6": price_change.get("h6"),
            "priceChangeH24": price_change.get("h24"),

            "liquidityUsd": liquidity.get("usd"),
            "liquidityBase": liquidity.get("base"),
            "liquidityQuote": liquidity.get("quote"),

            "fdv": p.get("fdv"),
            "marketCap": p.get("marketCap"),
            "pairCreatedAtMs": p.get("pairCreatedAt"),

            "boostsActive": boosts.get("active"),
        }

        rows.append(row)

    return rows


# ==========================
# SCORING
# ==========================

def apply_scoring(df: pd.DataFrame) -> pd.DataFrame:
    """
    Tambahkan:
    - score (raw)
    - liqScore, momScore, riskScore, safetyScore
    - scoreBaseNorm, degenScoreV2, grade
    """

    # pastikan numeric untuk kolom utama
    for col in [
        "liquidityUsd",
        "volumeH24",
        "volumeH1",
        "priceChangeH24",
        "priceChangeH1",
        "priceChangeM5",
        "boostsActive",
        "fdv",
    ]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # raw score sederhana untuk ranking awal
    def raw_score(row):
        vol1h = row.get("volumeH1", 0) or 0
        liq = row.get("liquidityUsd", 0) or 0
        pc1h = row.get("priceChangeH1", 0) or 0
        pcm5 = row.get("priceChangeM5", 0) or 0
        boosts = row.get("boostsActive", 0) or 0

        try:
            vol1h = float(vol1h)
        except Exception:
            vol1h = 0.0
        try:
            liq = float(liq)
        except Exception:
            liq = 0.0
        try:
            pc1h = float(pc1h)
        except Exception:
            pc1h = 0.0
        try:
            pcm5 = float(pcm5)
        except Exception:
            pcm5 = 0.0
        try:
            boosts = float(boosts)
        except Exception:
            boosts = 0.0

        s = 0.0
        s += min(vol1h / 10_000, 40)       # volume 1h
        s += min(liq / 10_000, 30)         # liquidity
        s += max(pc1h, 0) * 0.2            # price change 1h positif
        s += max(pcm5, 0) * 0.2            # price change 5m positif
        s += min(boosts * 5, 10)           # aktif boost

        return s

    df["score"] = df.apply(raw_score, axis=1)

    # hitung ageHours
    if "pairCreatedAtMs" in df.columns:
        now_ms = datetime.utcnow().timestamp() * 1000
        df["ageMinutes"] = (now_ms - df["pairCreatedAtMs"].astype("float64")) / 60000.0
        df["ageHours"] = df["ageMinutes"] / 60.0
    else:
        df["ageHours"] = np.nan

    def liq_score(row):
        liq = row.get("liquidityUsd", 0) or 0
        try:
            liq = float(liq)
        except Exception:
            liq = 0.0

        if liq >= 50000:
            return 100
        if liq >= 25000:
            return 90
        if liq >= 15000:
            return 75
        if liq >= 8000:
            return 60
        if liq >= 4000:
            return 45
        if liq > 0:
            return 30
        return 0

    def mom_score(row):
        vol24 = row.get("volumeH24", 0) or 0
        vol1h = row.get("volumeH1", 0) or 0
        buys = row.get("buysH24", 0) or 0
        sells = row.get("sellsH24", 0) or 0

        try:
            vol24 = float(vol24)
        except Exception:
            vol24 = 0.0
        try:
            vol1h = float(vol1h)
        except Exception:
            vol1h = 0.0

        base = 10
        if vol24 >= 200000 or vol1h >= 60000:
            base = 95
        elif vol24 >= 80000 or vol1h >= 30000:
            base = 80
        elif vol24 >= 30000 or vol1h >= 12000:
            base = 65
        elif vol24 >= 8000 or vol1h >= 5000:
            base = 50
        elif vol24 > 0 or vol1h > 0:
            base = 35

        total_trades = (buys or 0) + (sells or 0)
        if total_trades > 0:
            ratio = buys / total_trades
        else:
            ratio = 0.5

        bonus = 0
        if ratio > 0.65:
            bonus += 10
        elif ratio > 0.55:
            bonus += 5
        elif ratio < 0.4:
            bonus -= 5

        score = np.clip(base + bonus, 0, 100)
        return float(score)

    def risk_score(row):
        liq = row.get("liquidityUsd", 0) or 0
        pc24 = row.get("priceChangeH24", 0) or 0
        age = row.get("ageHours", np.nan)

        try:
            liq = float(liq)
        except Exception:
            liq = 0.0
        try:
            pc24 = float(pc24)
        except Exception:
            pc24 = 0.0
        try:
            age = float(age)
        except Exception:
            age = np.nan

        r = 0

        if liq < 2000:
            r += 45
        elif liq < 5000:
            r += 25

        if abs(pc24) > 300:
            r += 40
        elif abs(pc24) > 200:
            r += 30
        elif abs(pc24) > 120:
            r += 18

        if not np.isnan(age):
            if age < 1:
                r += 25
            elif age < 4:
                r += 10

        return float(np.clip(r, 0, 100))

    df["liqScore"] = df.apply(liq_score, axis=1)
    df["momScore"] = df.apply(mom_score, axis=1)
    df["riskScore"] = df.apply(risk_score, axis=1)
    df["safetyScore"] = 100 - df["riskScore"]

    if "score" in df.columns and df["score"].notna().any():
        df["scoreBaseNorm"] = df["score"].rank(pct=True) * 100.0
    else:
        df["scoreBaseNorm"] = 50.0

    df["degenScoreV2"] = (
        0.45 * df["scoreBaseNorm"]
        + 0.25 * df["liqScore"]
        + 0.20 * df["momScore"]
        + 0.10 * df["safetyScore"]
    ).clip(0, 100)

    def to_grade(s):
        try:
            v = float(s)
        except Exception:
            v = 0.0
        if v >= 88:
            return "A"
        if v >= 78:
            return "B"
        if v >= 65:
            return "C"
        if v >= 50:
            return "D"
        return "F"

    df["grade"] = df["degenScoreV2"].apply(to_grade)

    return df


# ==========================
# TELEGRAM AUTO-GRADE
# ==========================

def build_auto_grade_message(df: pd.DataFrame):
    """
    Ambil sinyal paling efisien dan tambahkan rekomendasi otomatis:
    - OPPORTUNITIES: Grade A/B, skor tinggi, liq & momentum kuat
    - EARLY NEW   : token baru <= 1 jam, A/B
    - RISK ALERT  : riskScore tinggi banget
    Balikkan 1 string pesan Telegram, atau None kalau tidak ada sinyal.
    """
    if df.empty:
        return None

    for col in ["degenScoreV2", "liqScore", "momScore", "riskScore",
                "liquidityUsd", "volumeH1", "volumeH24",
                "priceChangeM5", "priceChangeH24",
                "ageHours", "fdv"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # =========================
    # 1) PILIH KANDIDAT
    # =========================

    # OPPORTUNITIES – sinyal utama
    opp = df[
        df["grade"].isin(["A", "B"])
        & (df["degenScoreV2"] >= 82)
        & (df["liquidityUsd"] >= 25000)
        & (df["volumeH1"] >= 15000)
    ].copy()
    if "degenScoreV2" in opp.columns and not opp.empty:
        opp = opp.sort_values("degenScoreV2", ascending=False).head(2)

    # EARLY NEW – token baru, lumayan OP
    early = df[
        df["grade"].isin(["A", "B"])
        & (df["degenScoreV2"] >= 75)
        & (df["liquidityUsd"] >= 7000)
        & (df["ageHours"] <= 1.0)
    ].copy()
    if "momScore" in early.columns and not early.empty:
        early = early.sort_values("momScore", ascending=False).head(2)

    # RISK ALERT – biar kamu aware, mostly untuk “jangan masuk”
    risk = df[
        (df["riskScore"] >= 80)
        & (df["liquidityUsd"] > 0)
    ].copy()
    if "riskScore" in risk.columns and not risk.empty:
        risk = risk.sort_values("riskScore", ascending=False).head(2)

    if opp.empty and early.empty and risk.empty:
        return None

    # =========================
    # 2) HELPER FORMAT & REKOMENDASI
    # =========================

    def fmt_main_row(r):
        sym = f"{r.get('baseSymbol','?')}/{r.get('quoteSymbol','?')}"
        ch = r.get("chainId", "?")
        grade = r.get("grade", "?")
        ds = r.get("degenScoreV2", 0.0)
        liq = r.get("liquidityUsd", 0.0)
        vol1h = r.get("volumeH1", 0.0)
        vol24h = r.get("volumeH24", 0.0)
        pc5 = r.get("priceChangeM5", 0.0)
        fdv = r.get("fdv", 0.0)
        age = r.get("ageHours", None)

        age_txt = "unknown"
        try:
            if age is not None and not np.isnan(age):
                if age < 1:
                    age_txt = f"{age*60:.0f} min"
                else:
                    age_txt = f"{age:.1f} h"
        except Exception:
            pass

        return (
            f"{sym} · {ch} · Grade {grade} ({ds:.1f})\n"
            f"  Liq: ${liq:,.0f} · Vol1h: ${vol1h:,.0f} · Vol24h: ${vol24h:,.0f} · M5: {pc5:.1f}% · Age: {age_txt} · FDV: ${fdv:,.0f}"
        )

    def make_recommendation(r, category: str) -> str:
        """Bikin teks rekomendasi singkat per token."""
        grade = r.get("grade", "?")
        liq = float(r.get("liquidityUsd", 0) or 0)
        fdv = float(r.get("fdv", 0) or 0)
        risk = float(r.get("riskScore", 0) or 0)
        age = r.get("ageHours", None)
        m5 = float(r.get("priceChangeM5", 0) or 0)
        vol24 = float(r.get("volumeH24", 0) or 0)

        try:
            age_val = float(age) if age is not None else None
        except Exception:
            age_val = None

        # kategori utama
        if category == "OPP":
            if grade == "A" and liq >= 30000 and 0 < fdv <= 5_000_000 and risk < 60 and m5 > -5:
                return "✅ BUY SETUP moderat. Entry bertahap, fokus TP 20–40%, tetap lihat chart."
            if risk >= 70:
                return "⚠️ POTENSI BAGUS tapi risk tinggi. Kalau masuk wajib size kecil & siap cutloss cepat."
            return "ℹ️ Secara data menarik, cek struktur chart & liquidity pool sebelum entry."

        if category == "EARLY":
            if age_val is not None and age_val < 1 and grade == "A" and liq >= 15000 and 0 < fdv <= 2_000_000:
                return "🚀 EARLY GEM. High reward & high risk. Cocok untuk entry kecil + TP agresif."
            if risk >= 70:
                return "⚠️ EARLY tapi sangat berisiko. Hanya untuk scalp sangat cepat kalau kamu paham chart-nya."
            return "ℹ️ Bisa dipantau. Tunggu konfirmasi trend (higher low / breakout) sebelum masuk."

        if category == "RISK":
            if liq < 5000 or risk >= 85 or abs(float(r.get('priceChangeH24', 0) or 0)) > 400:
                return "⛔ AVOID. Indikasi kuat pump-dump / LP terlalu tipis."
            return "⚠️ WATCH ONLY. Jangan entry besar, lebih cocok dipantau saja."

        return ""

    # =========================
    # 3) BANGUN PESAN
    # =========================

    lines = []
    now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    lines.append(f"⏱ DegenRadar Scan {now_str}")
    lines.append("")

    # OPPORTUNITIES
    if not opp.empty:
        lines.append("🔥 OPPORTUNITIES (A/B, liq & momentum kuat)")
        for _, r in opp.iterrows():
            lines.append("- " + fmt_main_row(r))
            rec = make_recommendation(r, "OPP")
            if rec:
                lines.append(f"  Rekomendasi: {rec}")
            url = r.get("pairUrl", None)
            if isinstance(url, str) and url:
                lines.append(f"  Pair: {url}")
        lines.append("")

    # EARLY NEW
    if not early.empty:
        lines.append("🆕 EARLY NEW (<= 1h, A/B, skor bagus)")
        for _, r in early.iterrows():
            lines.append("- " + fmt_main_row(r))
            rec = make_recommendation(r, "EARLY")
            if rec:
                lines.append(f"  Rekomendasi: {rec}")
            url = r.get("pairUrl", None)
            if isinstance(url, str) and url:
                lines.append(f"  Pair: {url}")
        lines.append("")

    # RISK ALERT
    if not risk.empty:
        lines.append("⚠️ RISK ALERT (LP tipis / pump-dump ekstrem)")
        for _, r in risk.iterrows():
            sym = f"{r.get('baseSymbol','?')}/{r.get('quoteSymbol','?')}"
            ch = r.get("chainId", "?")
            liq = r.get("liquidityUsd", 0.0)
            pc24 = r.get("priceChangeH24", 0.0)
            rs = r.get("riskScore", 0.0)
            age = r.get("ageHours", None)

            age_txt = "unknown"
            try:
                if age is not None and not np.isnan(age):
                    if age < 1:
                        age_txt = f"{age*60:.0f} min"
                    else:
                        age_txt = f"{age:.1f} h"
            except Exception:
                pass

            lines.append(
                f"- {sym} · {ch}\n"
                f"  Liq: ${liq:,.0f} · Δ24h: {float(pc24):.1f}% · RiskScore: {float(rs):.0f} · Age: {age_txt}"
            )
            rec = make_recommendation(r, "RISK")
            if rec:
                lines.append(f"  Rekomendasi: {rec}")
            url = r.get("pairUrl", None)
            if isinstance(url, str) and url:
                lines.append(f"  Pair: {url}")
        lines.append("")

    return "\n".join(lines).strip()


# ==========================
# MAIN
# ==========================

def main():
    print("[INFO] Mulai scan DexScreener boosted tokens...")

    tokens = fetch_top_boosted_tokens(max_tokens=40)
    all_rows = []

    for chain_id, token_addr in tokens:
        pairs = fetch_pairs_for_token(chain_id, token_addr)
        rows = flatten_pairs(pairs)
        all_rows.extend(rows)
        time.sleep(0.2)  # sedikit jeda untuk jaga rate limit

    if not all_rows:
        print("[WARN] Tidak ada pair yang berhasil diambil.")
        return

    df = pd.DataFrame(all_rows)

    # buang rows yang tidak ada liquidity sama sekali
    if "liquidityUsd" in df.columns:
        df["liquidityUsd"] = pd.to_numeric(df["liquidityUsd"], errors="coerce")
        df = df[df["liquidityUsd"].fillna(0) > 0]

    if df.empty:
        print("[WARN] Setelah filter liquidity > 0, tidak ada data.")
        return

    # terapkan scoring
    df = apply_scoring(df)

    # simpan CSV (dipakai dashboard.py)
    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    filename = f"dex_boosted_filtered_{ts}.csv"
    df.to_csv(filename, index=False)
    print(f"[INFO] Data tersimpan di: {filename} (rows: {len(df)})")

    # bersihkan file lama, sisakan 10 terbaru
    cleanup_old_csvs(keep_last=10)

    # buat pesan telegram
    msg = build_auto_grade_message(df)

    if msg:
        send_telegram_message(msg)
        print("[INFO] Pesan Telegram terkirim.")
    else:
        print("[INFO] Tidak ada sinyal kuat, tidak kirim Telegram.")


if __name__ == "__main__":
    main()

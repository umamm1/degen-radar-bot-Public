import glob
import os
from datetime import datetime

import numpy as np
import pandas as pd
import streamlit as st


# ==========================
# Explorer & Bubblemap map
# ==========================

EXPLORER_MAP = {
    # EVM
    "ethereum": {
        "name": "Etherscan",
        "token_url": "https://etherscan.io/token/{addr}",
        "holders_suffix": "#balances",
        "bubble_chain": "eth",
    },
    "eth": {
        "name": "Etherscan",
        "token_url": "https://etherscan.io/token/{addr}",
        "holders_suffix": "#balances",
        "bubble_chain": "eth",
    },
    "bsc": {
        "name": "BscScan",
        "token_url": "https://bscscan.com/token/{addr}",
        "holders_suffix": "#balances",
        "bubble_chain": "bsc",
    },
    "base": {
        "name": "BaseScan",
        "token_url": "https://basescan.org/token/{addr}",
        "holders_suffix": "#balances",
        "bubble_chain": "base",
    },
    "arbitrum": {
        "name": "Arbiscan",
        "token_url": "https://arbiscan.io/token/{addr}",
        "holders_suffix": "#balances",
        "bubble_chain": "arb",
    },
    "optimism": {
        "name": "OptiScan",
        "token_url": "https://optimistic.etherscan.io/token/{addr}",
        "holders_suffix": "#balances",
        "bubble_chain": "op",
    },
    "polygon": {
        "name": "Polygonscan",
        "token_url": "https://polygonscan.com/token/{addr}",
        "holders_suffix": "#balances",
        "bubble_chain": "poly",
    },
    # non-EVM: Solana
    "solana": {
        "name": "Solscan",
        "token_url": "https://solscan.io/token/{addr}",
        "holders_suffix": "",
        "bubble_chain": "sol",
    },
}


def build_explorer_links(chain_id: str, token_address: str):
    """
    Menghasilkan list (label, url) untuk:
    - explorer utama
    - tab holders (kalau ada suffix)
    - bubblemap.io (kalau chain didukung)
    """
    links = []
    if not chain_id or not token_address:
        return links

    cid = str(chain_id).lower()
    info = EXPLORER_MAP.get(cid)

    if info:
        token_url = info["token_url"].format(addr=token_address)
        links.append((f"{info['name']} – token", token_url))

        suffix = info.get("holders_suffix", "")
        if suffix:
            links.append((f"{info['name']} – holders", token_url + suffix))

        bubble_chain = info.get("bubble_chain")
        if bubble_chain:
            bubble_url = f"https://app.bubblemaps.io/{bubble_chain}/token/{token_address}"
            links.append(("Bubblemap.io", bubble_url))

    return links


# ==========================
# Helper data & scoring
# ==========================

def load_latest_file(pattern="dex_boosted_filtered_*.csv"):
    files = sorted(glob.glob(pattern))
    if not files:
        st.error(
            "Tidak ditemukan file `dex_boosted_filtered_*.csv`.\n"
            "Jalankan dulu: `python degen_radar.py` untuk membuat data."
        )
        st.stop()
    latest = files[-1]
    df = pd.read_csv(latest)
    return latest, df


def format_time_from_filename(filename: str) -> str:
    try:
        base = os.path.basename(filename)
        ts_part = base.replace("dex_boosted_filtered_", "").replace(".csv", "")
        dt = datetime.strptime(ts_part, "%Y%m%d_%H%M%S")
        return dt.strftime("%d %b %Y • %H:%M:%S")
    except Exception:
        return "Unknown"


def apply_scoring(df: pd.DataFrame) -> pd.DataFrame:
    """Tambahkan liqScore, momScore, riskScore, safetyScore, degenScoreV2, grade."""

    def liq_score(row):
        liq = row.get("liquidityUsd", 0) or 0
        try:
            liq = float(liq)
        except Exception:
            liq = 0.0

        if liq >= 50000:
            return 100
        if liq >= 20000:
            return 85
        if liq >= 10000:
            return 70
        if liq >= 5000:
            return 55
        if liq >= 2000:
            return 40
        if liq > 0:
            return 25
        return 0

    def mom_score(row):
        vol24 = row.get("volumeH24", 0) or 0
        buys = row.get("buysH24", 0) or 0
        sells = row.get("sellsH24", 0) or 0

        try:
            vol24 = float(vol24)
        except Exception:
            vol24 = 0.0

        # base by volume 24h
        if vol24 >= 200000:
            base = 95
        elif vol24 >= 50000:
            base = 80
        elif vol24 >= 20000:
            base = 65
        elif vol24 >= 5000:
            base = 50
        elif vol24 > 0:
            base = 30
        else:
            base = 10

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
        try:
            liq = float(liq)
        except Exception:
            liq = 0.0

        pc24 = row.get("priceChangeH24", 0) or 0
        try:
            pc24 = float(pc24)
        except Exception:
            pc24 = 0.0

        age = row.get("ageHours", np.nan)
        try:
            age = float(age)
        except Exception:
            age = np.nan

        r = 0

        # liquidity risk
        if liq < 2000:
            r += 40
        elif liq < 5000:
            r += 25

        # overextended price
        if abs(pc24) > 250:
            r += 35
        elif abs(pc24) > 150:
            r += 25
        elif abs(pc24) > 100:
            r += 15

        # age risk (baru banget)
        if not np.isnan(age):
            if age < 1:
                r += 25
            elif age < 4:
                r += 10

        return float(np.clip(r, 0, 100))

    # liquidity + momentum + risk
    df["liqScore"] = df.apply(liq_score, axis=1)
    df["momScore"] = df.apply(mom_score, axis=1)
    # ageHours mungkin dihitung belakangan; untuk sementara isi nan aman
    if "ageHours" not in df.columns:
        df["ageHours"] = np.nan
    df["riskScore"] = df.apply(risk_score, axis=1)
    df["safetyScore"] = 100 - df["riskScore"]

    # normalisasi score bawaan
    if "score" in df.columns and df["score"].notna().any():
        df["scoreBaseNorm"] = df["score"].rank(pct=True) * 100.0
    else:
        df["scoreBaseNorm"] = 50.0

    # kombinasi akhir: bisa kamu tweakin nanti
    # 40% dari score lama, 25% liq, 25% momentum, 10% safety
    df["degenScoreV2"] = (
        0.40 * df["scoreBaseNorm"]
        + 0.25 * df["liqScore"]
        + 0.25 * df["momScore"]
        + 0.10 * df["safetyScore"]
    )
    df["degenScoreV2"] = df["degenScoreV2"].clip(0, 100)

    def to_grade(s):
        try:
            v = float(s)
        except Exception:
            v = 0.0
        if v >= 85:
            return "A"
        if v >= 75:
            return "B"
        if v >= 60:
            return "C"
        if v >= 45:
            return "D"
        return "F"

    df["grade"] = df["degenScoreV2"].apply(to_grade)

    return df


# ==========================
# Main app
# ==========================

def main():
    st.set_page_config(
        page_title="Degen Radar",
        page_icon="⚡",
        layout="wide",
    )

    # ---- Global style ala terminal / bloomberg ----
    st.markdown(
        """
        <style>
        body {
            background-color: #050816;
        }
        .big-title {
            font-size: 2rem;
            font-weight: 700;
            letter-spacing: 0.04em;
        }
        .sub-title {
            font-size: 0.9rem;
            color: #9ca3af;
        }
        .card-row {
            display: flex;
            gap: 0.75rem;
            margin-top: 0.8rem;
            margin-bottom: 0.8rem;
        }
        .stat-card {
            flex: 1;
            padding: 0.9rem 1.1rem;
            border-radius: 0.7rem;
            background: linear-gradient(135deg,#020617,#020617);
            border: 1px solid #1e293b;
        }
        .stat-label {
            font-size: 0.75rem;
            color: #9ca3af;
            text-transform: uppercase;
            letter-spacing: 0.08em;
        }
        .stat-value {
            font-size: 1.2rem;
            font-weight: 600;
            margin-top: 0.2rem;
        }
        .positive {
            color: #22c55e;
        }
        .negative {
            color: #ef4444;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    latest_file, df = load_latest_file()

    # Pastikan tipe numeric
    numeric_cols = [
        "score",
        "liquidityUsd",
        "volumeH24",
        "volumeH1",
        "volumeM5",
        "buysH24",
        "sellsH24",
        "priceChangeH24",
        "priceChangeH1",
        "priceChangeM5",
        "fdv",
        "pairCreatedAtMs",
    ]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Hitung ageHours di df (dipakai Risk View & scoring)
    if "pairCreatedAtMs" in df.columns:
        now_ms = datetime.utcnow().timestamp() * 1000
        df["ageMinutes"] = (now_ms - df["pairCreatedAtMs"]) / 60000.0
        df["ageHours"] = df["ageMinutes"] / 60.0
    else:
        df["ageHours"] = np.nan

    # Terapkan sistem scoring otomatis
    df = apply_scoring(df)

    # ---------- Header statistik ----------
    last_update = format_time_from_filename(latest_file)
    total_pairs = len(df)
    total_chains = df["chainId"].nunique() if "chainId" in df.columns else 0

    hottest_chain = "-"
    hottest_score = 0.0
    top_gainer = "-"
    top_gainer_change = 0.0

    if "score" in df.columns and "chainId" in df.columns:
        chain_stats_tmp = (
            df.groupby("chainId")["score"].sum().sort_values(ascending=False)
        )
        if not chain_stats_tmp.empty:
            hottest_chain = chain_stats_tmp.index[0]
            hottest_score = chain_stats_tmp.iloc[0]

    if "priceChangeH24" in df.columns and "baseSymbol" in df.columns:
        tmp = df.sort_values("priceChangeH24", ascending=False).head(1)
        if not tmp.empty:
            r = tmp.iloc[0]
            top_gainer = f"{r.get('baseSymbol','?')}/{r.get('quoteSymbol','?')} · {r.get('chainId','?')}"
            top_gainer_change = float(r.get("priceChangeH24", 0))

    st.markdown('<div class="big-title">⚡ Degen Radar Dashboard</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="sub-title">Snapshot market degen versi pribadi kamu · data Dexscreener + bot (score, spike, chain trend, auto grading).</div>',
        unsafe_allow_html=True,
    )

    # Row statistik 1
    st.markdown(
        f"""
        <div class="card-row">
          <div class="stat-card">
            <div class="stat-label">File terbaru</div>
            <div class="stat-value">{os.path.basename(latest_file)}</div>
          </div>
          <div class="stat-card">
            <div class="stat-label">Last update (UTC)</div>
            <div class="stat-value">{last_update}</div>
          </div>
          <div class="stat-card">
            <div class="stat-label">Total pairs / chains</div>
            <div class="stat-value">{total_pairs} · {total_chains}</div>
          </div>
          <div class="stat-card">
            <div class="stat-label">Hottest chain (total score)</div>
            <div class="stat-value">{hottest_chain} · {hottest_score:,.0f}</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Row statistik 2
    st.markdown(
        f"""
        <div class="card-row">
          <div class="stat-card">
            <div class="stat-label">Top gainer 24h</div>
            <div class="stat-value">{top_gainer}</div>
          </div>
          <div class="stat-card">
            <div class="stat-label">Δ price 24h</div>
            <div class="stat-value {'positive' if top_gainer_change>=0 else 'negative'}">{top_gainer_change:.1f}%</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.write("")

    # ---------- Sidebar Filter ----------
    st.sidebar.header("Filter")
    st.sidebar.write("Dipakai ke semua tabel *kecuali* Risk View (liat catatan di bawah).")

    min_score = float(df["score"].min()) if "score" in df.columns else 0.0
    max_score = float(df["score"].max()) if "score" in df.columns else 0.0
    max_liq = float(df["liquidityUsd"].max()) if "liquidityUsd" in df.columns else 0.0

    score_filter = st.sidebar.slider(
        "Minimal score (raw Dexscreener/bot)",
        min_value=float(round(min_score, 1)),
        max_value=float(round(max_score, 1)) if max_score > min_score else float(round(min_score + 1, 1)),
        value=float(round(min_score, 1)),
    )

    liq_filter = st.sidebar.slider(
        "Minimal liquidity (USD)",
        min_value=0.0,
        max_value=float(round(max_liq, -2)) if max_liq > 0 else 10000.0,
        value=5000.0,
        step=1000.0,
    )

    search = st.sidebar.text_input(
        "Cari simbol (base/quote)",
        "",
        placeholder="contoh: SOL, WIF, DAVINCI",
    ).strip().upper()

    st.sidebar.caption("Catatan: Risk View selalu pakai data full dari file (tidak pakai slider liquidity di atas).")

    # Terapkan filter global → untuk Chain / Pairs / New & Early
    view = df.copy()
    if "score" in view.columns:
        view = view[view["score"] >= score_filter]
    if "liquidityUsd" in view.columns:
        view = view[view["liquidityUsd"] >= liq_filter]
    if search:
        mask = False
        if "baseSymbol" in view.columns:
            mask = mask | view["baseSymbol"].fillna("").str.upper().str.contains(search)
        if "quoteSymbol" in view.columns:
            mask = mask | view["quoteSymbol"].fillna("").str.upper().str.contains(search)
        view = view[mask]

    # ageHours di view sudah ada dari df

    # ---------- Tabs ----------
    tab_chain, tab_pairs, tab_new, tab_risk = st.tabs(
        ["🌐 Chain Overview", "🔥 Pairs Detail", "🆕 New & Early", "⚠️ Risk View"]
    )

    # ===== TAB: CHAIN OVERVIEW =====
    with tab_chain:
        st.subheader("🌐 Chain Heat")

        if "score" in view.columns and "chainId" in view.columns:
            chain_stats = (
                view.groupby("chainId")
                .agg(
                    scoreSum=("score", "sum"),
                    scoreMean=("score", "mean"),
                    pairs=("score", "size"),
                    avgDegen=("degenScoreV2", "mean"),
                )
                .sort_values("scoreSum", ascending=False)
            )

            def color_chain(val):
                if chain_stats["scoreSum"].max() <= 0:
                    return ""
                if val >= chain_stats["scoreSum"].max() * 0.7:
                    return "background-color: rgba(34,197,94,0.16); color:#e5e7eb;"
                if val >= chain_stats["scoreSum"].max() * 0.4:
                    return "background-color: rgba(234,179,8,0.12); color:#e5e7eb;"
                return ""

            styled = (
                chain_stats[["scoreSum", "scoreMean", "avgDegen", "pairs"]]
                .style.format(
                    {
                        "scoreSum": "{:.1f}",
                        "scoreMean": "{:.1f}",
                        "avgDegen": "{:.1f}",
                        "pairs": "{:.0f}",
                    }
                )
                .applymap(color_chain, subset=["scoreSum"])
            )

            st.dataframe(styled, use_container_width=True)
        else:
            st.info("Kolom `score` atau `chainId` tidak ditemukan di CSV.")

    # ===== TAB: PAIRS DETAIL =====
    with tab_pairs:
        st.subheader("🔥 Top Pairs (dengan auto grade)")

        if view.empty:
            st.info("Tidak ada pair setelah filter. Longgarkan filter di sidebar.")
        else:
            chains = (
                sorted(view["chainId"].dropna().unique().tolist())
                if "chainId" in view.columns
                else []
            )
            selected_chains = st.multiselect(
                "Filter chain (opsional)", chains, default=chains
            )

            pairs_view = view.copy()
            if selected_chains:
                pairs_view = pairs_view[pairs_view["chainId"].isin(selected_chains)]

            if "degenScoreV2" in pairs_view.columns:
                pairs_view = pairs_view.sort_values("degenScoreV2", ascending=False)
            elif "score" in pairs_view.columns:
                pairs_view = pairs_view.sort_values("score", ascending=False)

            cols_show = [
                "grade",
                "degenScoreV2",
                "chainId",
                "dexId",
                "baseSymbol",
                "quoteSymbol",
                "score",
                "liqScore",
                "momScore",
                "safetyScore",
                "priceChangeH24",
                "volumeH24",
                "liquidityUsd",
                "fdv",
            ]
            cols_show = [c for c in cols_show if c in pairs_view.columns]

            def color_price(val):
                try:
                    v = float(val)
                except Exception:
                    return ""
                if v > 0:
                    return "color: #22c55e;"
                if v < 0:
                    return "color: #ef4444;"
                return ""

            styled_pairs = (
                pairs_view[cols_show]
                .head(120)
                .style.format(
                    {
                        "degenScoreV2": "{:.1f}",
                        "score": "{:.1f}",
                        "liqScore": "{:.0f}",
                        "momScore": "{:.0f}",
                        "safetyScore": "{:.0f}",
                        "priceChangeH24": "{:.1f}",
                        "volumeH24": "{:,.0f}",
                        "liquidityUsd": "{:,.0f}",
                        "fdv": "{:,.0f}",
                    }
                )
                .applymap(color_price, subset=["priceChangeH24"])
            )

            st.dataframe(styled_pairs, use_container_width=True, height=420)

            st.markdown("---")
            st.subheader("🔍 Detail Pair")

            options = pairs_view.head(80)
            pair_labels = [
                f"{r.baseSymbol}/{r.quoteSymbol} · {r.chainId} ({r.dexId})"
                for r in options.itertuples()
            ]
            choice = st.selectbox("Pilih pair:", pair_labels)

            idx = pair_labels.index(choice)
            row = options.iloc[idx]

            st.write(
                f"**{row.get('baseSymbol','?')}/{row.get('quoteSymbol','?')}** · "
                f"`{row.get('chainId','?')}` · {row.get('dexId','?')}"
            )
            if isinstance(row.get("pairUrl", None), str):
                st.write(f"[Buka di Dexscreener]({row['pairUrl']})")

            # On-chain & holders section
            token_addr = row.get("baseAddress", None)
            chain_id = row.get("chainId", "")

            st.markdown("**On-chain & holders:**")
            if token_addr is not None and isinstance(token_addr, str) and chain_id:
                explorer_links = build_explorer_links(chain_id, token_addr)

                if explorer_links:
                    for label, url in explorer_links:
                        st.markdown(f"- [{label}]({url})")
                else:
                    st.caption(
                        f"Tidak ada mapping explorer otomatis untuk chain `{chain_id}`. "
                        "Kamu bisa copy address di bawah dan cek manual di explorer."
                    )
                st.code(token_addr, language="text")
            else:
                st.caption("Kolom `baseAddress` / `chainId` tidak tersedia di data pair ini.")

            col_l, col_r = st.columns(2)

            with col_l:
                st.metric("Degen Score v2", f"{row.get('degenScoreV2', 0):.1f}")
                st.metric("Grade", row.get("grade", "-"))
                st.metric("Score base (ranked)", f"{row.get('scoreBaseNorm', 0):.1f}")
                st.metric("Δ Price 24h", f"{row.get('priceChangeH24', 0):.1f}%")

            with col_r:
                st.metric("Liquidity Score", f"{row.get('liqScore', 0):.0f}")
                st.metric("Momentum Score", f"{row.get('momScore', 0):.0f}")
                st.metric("Safety Score", f"{row.get('safetyScore', 0):.0f}")
                st.metric("Liquidity (USD)", f"{row.get('liquidityUsd', 0):,.0f}")

            # Raw data ringkas
            detail_cols = [
                "score",
                "scoreBaseNorm",
                "degenScoreV2",
                "grade",
                "liqScore",
                "momScore",
                "riskScore",
                "safetyScore",
                "priceChangeH24",
                "priceChangeH1",
                "priceChangeM5",
                "volumeH24",
                "volumeH1",
                "volumeM5",
                "liquidityUsd",
                "buysH24",
                "sellsH24",
                "fdv",
                "ageHours",
            ]
            detail = {}
            for c in detail_cols:
                if c in pairs_view.columns:
                    v = row.get(c, None)
                    if isinstance(v, np.generic):
                        v = v.item()
                    detail[c] = v

            st.expander("Raw data").json(detail)

    # ===== TAB: NEW & EARLY =====
    with tab_new:
        st.subheader("🆕 New & Early (launch < 2 jam)")

        if "ageHours" not in view.columns or view["ageHours"].isna().all():
            st.info("Data umur pair tidak tersedia di CSV ini.")
        else:
            early = view[view["ageHours"] <= 2].copy()
            if early.empty:
                st.info("Tidak ada pair baru < 2 jam setelah semua filter.")
            else:
                if "degenScoreV2" in early.columns:
                    early = early.sort_values("degenScoreV2", ascending=False)
                elif "score" in early.columns:
                    early = early.sort_values("score", ascending=False)

                cols_new = [
                    "grade",
                    "degenScoreV2",
                    "chainId",
                    "dexId",
                    "baseSymbol",
                    "quoteSymbol",
                    "score",
                    "liqScore",
                    "momScore",
                    "safetyScore",
                    "ageHours",
                    "priceChangeH1",
                    "priceChangeM5",
                    "volumeH1",
                    "volumeM5",
                    "liquidityUsd",
                    "pairUrl",
                ]
                cols_new = [c for c in cols_new if c in early.columns]

                styled_new = early[cols_new].head(80).style.format(
                    {
                        "degenScoreV2": "{:.1f}",
                        "score": "{:.1f}",
                        "liqScore": "{:.0f}",
                        "momScore": "{:.0f}",
                        "safetyScore": "{:.0f}",
                        "ageHours": "{:.2f}",
                        "priceChangeH1": "{:.1f}",
                        "priceChangeM5": "{:.1f}",
                        "volumeH1": "{:,.0f}",
                        "volumeM5": "{:,.0f}",
                        "liquidityUsd": "{:,.0f}",
                    }
                )

                st.dataframe(styled_new, use_container_width=True, height=420)
                st.caption("Fokus: launch baru dengan score tinggi & momentum sehat.")

    # ===== TAB: RISK VIEW =====
    with tab_risk:
        st.subheader("⚠️ Risk View (illiquid / overextended) – pakai data full file")

        if "liquidityUsd" not in df.columns or "priceChangeH24" not in df.columns:
            st.info("Kolom liquidityUsd / priceChangeH24 tidak ditemukan.")
        else:
            # Pakai data full dari CSV
            risk_df = df.copy()

            # Terapkan search simbol kalau user isi (biar tetap sinkron)
            if search:
                mask_r = False
                if "baseSymbol" in risk_df.columns:
                    mask_r = mask_r | risk_df["baseSymbol"].fillna("").str.upper().str.contains(search)
                if "quoteSymbol" in risk_df.columns:
                    mask_r = mask_r | risk_df["quoteSymbol"].fillna("").str.upper().str.contains(search)
                risk_df = risk_df[mask_r]

            # definisi risk (lebih longgar):
            # - LP < 5000, ATAU
            # - |Δ24h| > 100%
            risk_df = risk_df[
                (risk_df["liquidityUsd"] < 5000) |
                (risk_df["priceChangeH24"].abs() > 100)
            ]

            if risk_df.empty:
                st.info("Tidak ada pair yang masuk kategori risk view untuk dataset ini.")
            else:
                cols_risk = [
                    "grade",
                    "degenScoreV2",
                    "chainId",
                    "dexId",
                    "baseSymbol",
                    "quoteSymbol",
                    "score",
                    "riskScore",
                    "liquidityUsd",
                    "ageHours",
                    "priceChangeH24",
                    "volumeH24",
                    "fdv",
                    "pairUrl",
                ]
                cols_risk = [c for c in cols_risk if c in risk_df.columns]

                def color_risk_row(row):
                    liq = row.get("liquidityUsd", 0) or 0
                    pc = row.get("priceChangeH24", 0) or 0
                    if liq < 2500 or abs(pc) > 200:
                        return ["background-color: rgba(248,113,113,0.18);"] * len(row)
                    if liq < 5000 or abs(pc) > 120:
                        return ["background-color: rgba(251,146,60,0.14);"] * len(row)
                    return [""] * len(row)

                styled_risk = (
                    risk_df[cols_risk]
                    .sort_values("riskScore", ascending=False)
                    .head(100)
                    .style.format(
                        {
                            "degenScoreV2": "{:.1f}",
                            "score": "{:.1f}",
                            "riskScore": "{:.0f}",
                            "liquidityUsd": "{:,.0f}",
                            "ageHours": "{:.1f}",
                            "priceChangeH24": "{:.1f}",
                            "volumeH24": "{:,.0f}",
                            "fdv": "{:,.0f}",
                        }
                    )
                    .apply(color_risk_row, axis=1)
                )

                st.dataframe(styled_risk, use_container_width=True, height=420)
                st.caption(
                    "Merah = sangat berbahaya (LP sangat tipis atau pump/dump ekstrem). "
                    "Oranye = sudah mulai riskan."
                )


if __name__ == "__main__":
    main()

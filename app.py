import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import feedparser
import requests
import urllib.parse
import io
import plotly.graph_objects as go
from google import genai
from datetime import datetime

st.set_page_config(page_title="NSE AI Intraday Desk", page_icon="📈", layout="wide")

INDICES = {
    "NIFTY 50": "^NSEI",
    "BANK NIFTY": "^NSEBANK",
    "NIFTY IT": "^CNXIT",
    "NIFTY AUTO": "^CNXAUTO",
    "NIFTY PHARMA": "^CNXPHARMA"
}

SECTOR_MAP = {
    "HDFCBANK": "Banking & Fin", "ICICIBANK": "Banking & Fin", "SBIN": "Banking & Fin",
    "AXISBANK": "Banking & Fin", "KOTAKBANK": "Banking & Fin", "INDUSINDBK": "Banking & Fin",
    "PNB": "Banking & Fin", "BANKBARODA": "Banking & Fin", "CANBK": "Banking & Fin",
    "FEDERALBNK": "Banking & Fin", "IDFCFIRSTB": "Banking & Fin", "BAJFINANCE": "Banking & Fin",
    "BAJAJFINSV": "Banking & Fin", "PFC": "Banking & Fin", "RECLTD": "Banking & Fin",
    "TCS": "IT & Tech", "INFY": "IT & Tech", "WIPRO": "IT & Tech",
    "HCLTECH": "IT & Tech", "TECHM": "IT & Tech", "LTIM": "IT & Tech",
    "TATAMOTORS": "Auto", "M&M": "Auto", "MARUTI": "Auto",
    "BAJAJ-AUTO": "Auto", "EICHERMOT": "Auto", "HEROMOTOCO": "Auto",
    "SUNPHARMA": "Pharma & Health", "CIPLA": "Pharma & Health", "DRREDDY": "Pharma & Health",
    "DIVISLAB": "Pharma & Health", "APOLLOHOSP": "Pharma & Health", "LUPIN": "Pharma & Health",
    "TATASTEEL": "Metals", "HINDALCO": "Metals", "JSWSTEEL": "Metals", "VEDL": "Metals",
    "RELIANCE": "Energy & Power", "NTPC": "Energy & Power", "POWERGRID": "Energy & Power",
    "ONGC": "Energy & Power", "COALINDIA": "Energy & Power", "BPCL": "Energy & Power",
    "IOC": "Energy & Power", "GAIL": "Energy & Power", "TATAPOWER": "Energy & Power",
    "LT": "Cap Goods & Infra", "BEL": "Cap Goods & Infra", "HAL": "Cap Goods & Infra",
    "BHEL": "Cap Goods & Infra", "SIEMENS": "Cap Goods & Infra", "ABB": "Cap Goods & Infra",
    "CGPOWER": "Cap Goods & Infra", "ADANIPORTS": "Cap Goods & Infra", "ADANIENT": "Cap Goods & Infra"
}

FALLBACK_FNO = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS",
    "SBIN.NS", "BHARTIARTL.NS", "AXISBANK.NS", "KOTAKBANK.NS", "LT.NS",
    "TATAMOTORS.NS", "M&M.NS", "MARUTI.NS", "SUNPHARMA.NS", "CIPLA.NS",
    "NTPC.NS", "POWERGRID.NS", "TATASTEEL.NS", "HINDALCO.NS", "JSWSTEEL.NS",
    "BAJFINANCE.NS", "BAJAJFINSV.NS", "ADANIENT.NS", "ADANIPORTS.NS",
    "INDUSINDBK.NS", "BEL.NS", "HAL.NS", "TRENT.NS", "DLF.NS", "ETERNAL.NS",
    "WIPRO.NS", "HCLTECH.NS", "TECHM.NS", "ULTRACEMCO.NS", "GRASIM.NS",
    "TITAN.NS", "ASIANPAINT.NS", "ITC.NS", "HINDUNILVR.NS", "NESTLEIND.NS",
    "ONGC.NS", "COALINDIA.NS", "BPCL.NS", "IOC.NS", "GAIL.NS",
    "PNB.NS", "BANKBARODA.NS", "CANBK.NS", "FEDERALBNK.NS", "IDFCFIRSTB.NS",
    "PFC.NS", "RECLTD.NS", "IRCTC.NS", "BHEL.NS", "SIEMENS.NS",
    "ABB.NS", "CGPOWER.NS", "POLYCAB.NS", "DIXON.NS", "VOLTAS.NS"
]

@st.cache_data(ttl=86400)
def get_nse_fno_universe():
    try:
        url = "https://nseindia.com"
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=8)
        if resp.status_code == 200:
            df = pd.read_csv(io.StringIO(resp.text))
            df.columns = [c.strip() for c in df.columns]
            sym_col = [c for c in df.columns if "SYMBOL" in c.upper()][0]
            syms = df[sym_col].astype(str).str.strip().unique()
            valid = [
                f"{s}.NS" for s in syms
                if s not in ("SYMBOL", "NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50")
                and len(s) >= 2
            ]
            if len(valid) >= 80:
                return sorted(list(set(valid)))
    except Exception:
        pass
    return FALLBACK_FNO


@st.cache_data(ttl=300)
def fetch_index_context():
    summary = []
    for name, ticker in INDICES.items():
        try:
            df_d = yf.download(ticker, period="5d", interval="1d", progress=False)
            df_i = yf.download(ticker, period="1d", interval="5m", progress=False)
            if isinstance(df_d.columns, pd.MultiIndex):
                df_d.columns = df_d.columns.get_level_values(0)
            if isinstance(df_i.columns, pd.MultiIndex):
                df_i.columns = df_i.columns.get_level_values(0)
            if len(df_d) >= 2 and not df_i.empty:
                pdc = float(df_d["Close"].iloc[-2])
                pdh = float(df_d["High"].iloc[-2])
                pdl = float(df_d["Low"].iloc[-2])
                ltp = float(df_i["Close"].iloc[-1])
                chg_pct = ((ltp - pdc) / pdc) * 100
                bias = "BULLISH (Above PDH)" if ltp > pdh else ("BEARISH (Below PDL)" if ltp < pdl else "RANGE (Inside PDH-PDL)")
                summary.append({
                    "Index": name,
                    "LTP": round(ltp, 2),
                    "Change %": round(chg_pct, 2),
                    "PDH": round(pdh, 2),
                    "PDL": round(pdl, 2),
                    "Bias": bias
                })
        except Exception:
            continue
    return pd.DataFrame(summary)


@st.cache_data(ttl=300)
def scan_all_fno_stocks(tickers):
    """Scans all F&O stocks once and returns full universe data for Bottom-Up Breadth + Gainers/Losers filtering."""
    all_rows = []
    data_d = yf.download(tickers, period="20d", interval="1d", group_by="ticker", progress=False, threads=True)
    data_i = yf.download(tickers, period="5d", interval="5m", group_by="ticker", progress=False, threads=True)

    for ticker in tickers:
        try:
            df_d = data_d[ticker].dropna(how="all") if len(tickers) > 1 else data_d
            df_i = data_i[ticker].dropna(how="all") if len(tickers) > 1 else data_i
            if len(df_d) < 15 or df_i.empty:
                continue

            pdc = float(df_d["Close"].iloc[-2])
            pdh = float(df_d["High"].iloc[-2])
            pdl = float(df_d["Low"].iloc[-2])

            high_low = df_d["High"] - df_d["Low"]
            high_close = (df_d["High"] - df_d["Close"].shift()).abs()
            low_close = (df_d["Low"] - df_d["Close"].shift()).abs()
            tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
            atr_14 = float(tr.rolling(14).mean().iloc[-2])
            atr_pct = (atr_14 / pdc) * 100

            latest_date = df_i.index[-1].date()
            today_df = df_i[df_i.index.date == latest_date].copy()
            if len(today_df) < 3:
                continue

            ltp = float(today_df["Close"].iloc[-1])
            day_open = float(today_df["Open"].iloc[0])
            gap_pct = ((day_open - pdc) / pdc) * 100
            day_chg_pct = ((ltp - pdc) / pdc) * 100

            tp = (today_df["High"] + today_df["Low"] + today_df["Close"]) / 3
            cum_vol = today_df["Volume"].cumsum()
            if float(cum_vol.iloc[-1]) == 0:
                continue
            vwap = float((tp * today_df["Volume"]).cumsum().iloc[-1] / cum_vol.iloc[-1])

            orb_high = float(today_df["High"].iloc[:3].max())
            orb_low = float(today_df["Low"].iloc[:3].min())

            bars_elapsed = len(today_df)
            today_vol = float(today_df["Volume"].sum())
            past_dates = sorted(list(set(df_i.index.date)))[:-1]
            past_vols = []
            for d in past_dates[-4:]:
                sub = df_i[df_i.index.date == d]
                if len(sub) >= bars_elapsed:
                    past_vols.append(float(sub["Volume"].iloc[:bars_elapsed].sum()))
            avg_vol = np.mean(past_vols) if past_vols else today_vol
            rvol = round(today_vol / avg_vol, 2) if avg_vol > 0 else 1.0

            sym = ticker.replace(".NS", "")
            sector = SECTOR_MAP.get(sym, "Other F&O")

            if day_chg_pct >= 0:
                if ltp > pdh and ltp > vwap and ltp > orb_high:
                    setup = "A+ LONG: PDH + ORB + VWAP Breakout"
                    sl_level = max(pdh, vwap) * 0.997
                elif ltp > vwap and ltp > orb_high:
                    setup = "LONG: 15m ORB + Above VWAP"
                    sl_level = vwap * 0.997
                elif ltp > vwap:
                    setup = "WATCH LONG: Holding Above VWAP"
                    sl_level = vwap * 0.996
                else:
                    setup = "WEAK BOUNCE: Green but Below VWAP"
                    sl_level = pdl * 0.997
            else:
                if ltp < pdl and ltp < vwap and ltp < orb_low:
                    setup = "A+ SHORT: PDL + ORB + VWAP Breakdown"
                    sl_level = min(pdl, vwap) * 1.003
                elif ltp < vwap and ltp < orb_low:
                    setup = "SHORT: 15m ORB + Below VWAP"
                    sl_level = vwap * 1.003
                elif ltp < vwap:
                    setup = "WATCH SHORT: Holding Below VWAP"
                    sl_level = vwap * 1.004
                else:
                    setup = "FADE RISK: Red but Above VWAP"
                    sl_level = pdh * 1.003

            all_rows.append({
                "Symbol": sym,
                "Sector": sector,
                "Ticker": ticker,
                "LTP": round(ltp, 2),
                "Day Chg %": round(day_chg_pct, 2),
                "Gap %": round(gap_pct, 2),
                "RVOL": rvol,
                "ATR %": round(atr_pct, 2),
                "VWAP": round(vwap, 2),
                "PDH": round(pdh, 2),
                "PDL": round(pdl, 2),
                "15m ORB High": round(orb_high, 2),
                "15m ORB Low": round(orb_low, 2),
                "Suggested SL": round(sl_level, 2),
                "Setup": setup
            })
        except Exception:
            continue

    return pd.DataFrame(all_rows)


def compute_bottom_up_breadth(full_df):
    """Builds Bottom-Up Sector & Market Breadth from individual stock price action."""
    if full_df.empty:
        return pd.DataFrame()
    grouped = full_df.groupby("Sector").agg(
        Stocks=("Symbol", "count"),
        Advancing=("Day Chg %", lambda x: int((x > 0).sum())),
        Declining=("Day Chg %", lambda x: int((x < 0).sum())),
        Above_VWAP=("LTP", lambda x: int((x > full_df.loc[x.index, "VWAP"]).sum())),
        Avg_Chg_Pct=("Day Chg %", "mean"),
        Avg_RVOL=("RVOL", "mean")
    ).reset_index()
    grouped["Avg_Chg_Pct"] = grouped["Avg_Chg_Pct"].round(2)
    grouped["Avg_RVOL"] = grouped["Avg_RVOL"].round(2)
    grouped["Flow Signal"] = np.where(
        (grouped["Avg_Chg_Pct"] > 0.5) & (grouped["Above_VWAP"] > grouped["Stocks"] / 2),
        "ACCUMULATION (Long Sector)",
        np.where(
            (grouped["Avg_Chg_Pct"] < -0.5) & (grouped["Above_VWAP"] < grouped["Stocks"] / 2),
            "DISTRIBUTION (Short Sector)",
            "MIXED / ROTATION"
        )
    )
    return grouped.sort_values(by="Avg_Chg_Pct", ascending=False).reset_index(drop=True)


def fetch_stock_news(symbol, max_items=4):
    """Bulletproof RSS fetcher using requests + safe URL encoding (fixes M&M InvalidURL errors)."""
    try:
        clean_sym = symbol.replace("&", "and")
        params = urllib.parse.urlencode({
            "q": f"{clean_sym} NSE stock news India",
            "hl": "en-IN",
            "gl": "IN",
            "ceid": "IN:en"
        })
        rss_url = f"https://google.com?{params}"
        resp = requests.get(rss_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
        feed = feedparser.parse(resp.content)
        headlines = [f"- {entry.title} ({entry.get('published', '')[:16]})" for entry in feed.entries[:max_items]]
        return "\n".join(headlines) if headlines else "- No major overnight RSS headlines found."
    except Exception:
        return "- News feed temporarily unavailable for this ticker."


def run_gemini_analyst(api_key, index_df, breadth_df, gainers_df, losers_df):
    clean_key = api_key.strip().strip('"').strip("'")
    client = genai.Client(api_key=clean_key)
    top_candidates = pd.concat([gainers_df.head(4), losers_df.head(4)], ignore_index=True)

    stock_blocks = []
    for _, row in top_candidates.iterrows():
        news = fetch_stock_news(row["Symbol"])
        block = (
            f"STOCK: {row['Symbol']} ({row['Sector']}) | LTP: Rs {row['LTP']} | Day Chg: {row['Day Chg %']}% | "
            f"Gap: {row['Gap %']}% | RVOL: {row['RVOL']}x | ATR: {row['ATR %']}%\n"
            f"Levels -> PDH: Rs {row['PDH']}, PDL: Rs {row['PDL']}, VWAP: Rs {row['VWAP']}, "
            f"15m ORB: Rs {row['15m ORB Low']} - Rs {row['15m ORB High']}\n"
            f"Quant Signal: {row['Setup']}\n"
            f"Recent Headlines:\n{news}\n"
        )
        stock_blocks.append(block)

    prompt_lines = [
        "You are a senior proprietary intraday equity analyst at an Indian NSE trading desk.",
        "Analyze BOTH the Top-Down Index context and Bottom-Up Sector Breadth alongside the top Gainers and Losers below.",
        "1. TOP-DOWN INDEX CONTEXT:",
        index_df.to_string(index=False),
        "2. BOTTOM-UP SECTOR BREADTH:",
        breadth_df.to_string(index=False),
        "3. TOP FILTERED GAINERS & LOSERS WITH NEWS:",
        "".join(stock_blocks),
        "TASK:",
        "1. Identify whether today is a Trend Day, Sector Rotation Day, or Range Day based on Top-Down vs. Bottom-Up alignment.",
        "2. Grade the news catalyst for each candidate (A+ Catalyst vs. Technical Flow vs. Noise).",
        "3. Pick the TOP 2 LONG setups (from Gainers) and TOP 2 SHORT setups (from Losers) with exact Entry Zone, Structural Stop-Loss, Target 1 (1:1.5 R:R), and Invalidation Warning."
    ]
    prompt = "\n\n".join(prompt_lines)

        last_err = ""
    for api_ver in ["v1beta", "v1"]:
        try:
            ver_client = genai.Client(api_key=clean_key, http_options={"api_version": api_ver})
            # Auto-discover active Flash models enabled for this API key
            available = [
                m.name.replace("models/", "")
                for m in ver_client.models.list()
                if "flash" in m.name.lower() and "image" not in m.name.lower() and "audio" not in m.name.lower()
            ]
            candidates_models = available if available else ["gemini-2.5-flash", "gemini-2.0-flash"]
            for model_name in candidates_models[:3]:
                try:
                    response = ver_client.models.generate_content(model=model_name, contents=prompt)
                    return response.text
                except Exception as e:
                    last_err = str(e)
                    continue
        except Exception as e:
            last_err = str(e)
            continue

    return f"⚠️ **Gemini API Notice:** Could not generate report (`{last_err}`)."

def plot_intraday_chart(ticker, pdh, pdl, orb_h, orb_l):
    df = yf.download(ticker, period="2d", interval="5m", progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    latest_date = df.index[-1].date()
    today_df = df[df.index.date == latest_date].copy()
    tp = (today_df["High"] + today_df["Low"] + today_df["Close"]) / 3
    today_df["VWAP"] = (tp * today_df["Volume"]).cumsum() / today_df["Volume"].cumsum()

    fig = go.Figure()
    fig.add_trace(go.Candlestick(
        x=today_df.index, open=today_df["Open"], high=today_df["High"],
        low=today_df["Low"], close=today_df["Close"], name="5m Price"
    ))
    fig.add_trace(go.Scatter(
        x=today_df.index, y=today_df["VWAP"], mode="lines",
        line=dict(color="orange", width=2), name="VWAP"
    ))
    fig.add_hline(y=pdh, line_dash="dash", line_color="green", annotation_text="PDH")
    fig.add_hline(y=pdl, line_dash="dash", line_color="red", annotation_text="PDL")
    fig.add_hline(y=orb_h, line_dash="dot", line_color="cyan", annotation_text="15m ORB High")
    fig.add_hline(y=orb_l, line_dash="dot", line_color="magenta", annotation_text="15m ORB Low")
    fig.update_layout(
        title=f"{ticker.replace('.NS', '')} — 5-Minute Intraday Chart with VWAP, PDH/PDL & 15m ORB",
        xaxis_rangeslider_visible=False, height=460, template="plotly_dark"
    )
    return fig


# ---------------------------------------------------------
# DASHBOARD UI
# ---------------------------------------------------------
fno_list = get_nse_fno_universe()
st.title("📊 NSE AI Intraday Catalyst & Confluence Screener")
st.caption(f"Scanning {len(fno_list)} NSE F&O Stocks | Top-Down + Bottom-Up Breadth | Last Refreshed: {datetime.now().strftime('%d %b %Y, %I:%M %p IST')}")

with st.sidebar:
    st.header("⚙️ Desk Parameters")
    capital = st.number_input("Trading Capital (₹)", min_value=10000, value=100000, step=10000)
    risk_pct = st.slider("Max Risk per Trade (%)", min_value=0.5, max_value=3.0, value=1.0, step=0.25)
    max_risk_rs = capital * (risk_pct / 100)
    st.info(f"**Max Risk / Trade:** ₹{max_risk_rs:,.0f}")
    st.divider()
    min_rvol = st.slider("Min Relative Volume (RVOL)", 0.5, 4.0, 1.3, 0.1)
    min_atr = st.slider("Min 14-Day ATR (%)", 1.0, 5.0, 1.8, 0.2)
    api_key = st.secrets.get("GEMINI_API_KEY", "")
    if not api_key:
        api_key = st.text_input("Enter Free Gemini API Key", type="password")
    if st.button("🔄 Refresh Market Scan", use_container_width=True):
        st.cache_data.clear()

# 1. TOP-DOWN INDEX CONTEXT
st.subheader("1. Top-Down Filter: Benchmark & Sector Indices")
index_df = fetch_index_context()
if not index_df.empty:
    cols = st.columns(len(index_df))
    for i, row in index_df.iterrows():
        with cols[i]:
            st.metric(
                label=f"{row['Index']} ({row['Bias'].split()[0]})",
                value=f"{row['LTP']:,.2f}",
                delta=f"{row['Change %']}%"
            )
            st.caption(f"PDH: {row['PDH']} | PDL: {row['PDL']}")

st.divider()

# Scan Full Universe Once
with st.spinner(f"Scanning {len(fno_list)} NSE F&O stocks for Bottom-Up Breadth, RVOL, ATR, VWAP & 15m ORB..."):
    full_df = scan_all_fno_stocks(fno_list)

if full_df.empty:
    st.warning("Market data temporarily unavailable. Click Refresh Market Scan in the sidebar.")
else:
    # 2. BOTTOM-UP (TOP-UP) BREADTH & SECTOR ACCUMULATION
    st.subheader("2. Bottom-Up Filter ('Top-Up'): F&O Market Breadth & Sector Flow")
    adv_count = int((full_df["Day Chg %"] > 0).sum())
    dec_count = int((full_df["Day Chg %"] < 0).sum())
    above_vwap_count = int((full_df["LTP"] > full_df["VWAP"]).sum())
    high_rvol_count = int((full_df["RVOL"] >= min_rvol).sum())

    b1, b2, b3, b4 = st.columns(4)
    b1.metric("F&O Advance / Decline", f"{adv_count} Adv / {dec_count} Dec", f"Ratio: {round(adv_count / max(dec_count, 1), 2)}")
    b2.metric("Stocks Above VWAP", f"{above_vwap_count} / {len(full_df)}", f"{round((above_vwap_count / len(full_df)) * 100, 1)}% Bullish Control")
    b3.metric(f"High RVOL Stocks (≥{min_rvol}x)", f"{high_rvol_count}", "Institutional Activity")
    b4.metric("Strongest Bottom-Up Sector", compute_bottom_up_breadth(full_df).iloc[0]["Sector"], f"{compute_bottom_up_breadth(full_df).iloc[0]['Avg_Chg_Pct']}% Avg")

    with st.expander("View Bottom-Up Sector Accumulation / Distribution Breakdown", expanded=True):
        breadth_df = compute_bottom_up_breadth(full_df)
        st.dataframe(breadth_df, use_container_width=True, hide_index=True)

    st.divider()

    # 3. SEPARATE TOP GAINERS & TOP LOSERS TABLES
    st.subheader("3. Filtered High-RVOL Gainers (Longs) vs. Losers (Shorts)")
    filtered_df = full_df[(full_df["RVOL"] >= min_rvol) & (full_df["ATR %"] >= min_atr)].copy()

    if filtered_df.empty:
        st.warning("No stocks currently meet your strict RVOL & ATR thresholds. Lower the sidebar sliders slightly.")
        gainers_df = pd.DataFrame()
        losers_df = pd.DataFrame()
    else:
        risk_per_share = (filtered_df["LTP"] - filtered_df["Suggested SL"]).abs().replace(0, np.nan)
        filtered_df["MIS Qty"] = (max_risk_rs / risk_per_share).fillna(0).astype(int)
        filtered_df["MIS Margin (5x)"] = ((filtered_df["MIS Qty"] * filtered_df["LTP"]) / 5).round(0).astype(int)

        display_cols = [
            "Symbol", "Sector", "LTP", "Day Chg %", "Gap %", "RVOL", "ATR %",
            "VWAP", "PDH", "PDL", "Suggested SL", "MIS Qty", "MIS Margin (5x)", "Setup"
        ]

        gainers_df = filtered_df[filtered_df["Day Chg %"] >= 0].sort_values(by=["RVOL", "Day Chg %"], ascending=[False, False]).reset_index(drop=True)
        losers_df = filtered_df[filtered_df["Day Chg %"] < 0].sort_values(by=["RVOL", "Day Chg %"], ascending=[False, True]).reset_index(drop=True)

        tab_long, tab_short = st.tabs([
            f"🟢 Top Gainers / Long Setups ({len(gainers_df)})",
            f"🔴 Top Losers / Short Setups ({len(losers_df)})"
        ])

        with tab_long:
            if gainers_df.empty:
                st.info("No bullish high-RVOL gainers match current filters.")
            else:
                st.dataframe(gainers_df[display_cols], use_container_width=True, hide_index=True)

        with tab_short:
            if losers_df.empty:
                st.info("No bearish high-RVOL losers match current filters.")
            else:
                st.dataframe(losers_df[display_cols], use_container_width=True, hide_index=True)

        # 4. AI CATALYST & CONFLUENCE ANALYST
        st.divider()
        st.subheader("4. 🤖 AI Catalyst & Dual-Direction Trade Plan")
        if st.button("Run AI Catalyst & Trade Plan Analysis", type="primary"):
            if not api_key:
                st.error("Please add your free Gemini API key in Streamlit Secrets or the sidebar.")
            else:
                with st.spinner("Analyzing Top-Down + Bottom-Up flow & live news headlines with Gemini..."):
                    ai_report = run_gemini_analyst(api_key, index_df, breadth_df, gainers_df, losers_df)
                    st.markdown(ai_report)

        # 5. INTERACTIVE 5-MIN CHART INSPECTOR
        st.divider()
        st.subheader("5. 🕯️ 5-Minute Execution Chart Inspector")
        all_filtered_syms = pd.concat([gainers_df, losers_df], ignore_index=True)["Symbol"].tolist()
        selected_sym = st.selectbox("Select Stock from Gainers or Losers to Inspect", all_filtered_syms)
        sel_row = filtered_df[filtered_df["Symbol"] == selected_sym].iloc[0]
        fig = plot_intraday_chart(
            sel_row["Ticker"], sel_row["PDH"], sel_row["PDL"],
            sel_row["15m ORB High"], sel_row["15m ORB Low"]
        )
        st.plotly_chart(fig, use_container_width=True)

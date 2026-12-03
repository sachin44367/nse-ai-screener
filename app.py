import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import feedparser
import urllib.parse
import urllib.request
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
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
        df = pd.read_csv(io.StringIO(raw))
        df.columns = [c.strip() for c in df.columns]
        sym_col = [c for c in df.columns if "SYMBOL" in c.upper()][0]
        syms = df[sym_col].astype(str).str.strip().unique()
        valid = [
            f"{s}.NS" for s in syms
            if s.isalpha() and s not in ("SYMBOL", "NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50")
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
def screen_fno_stocks(tickers, min_rvol, min_atr_pct):
    results = []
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

            if rvol >= min_rvol and atr_pct >= min_atr_pct:
                if ltp > pdh and ltp > vwap and ltp > orb_high:
                    setup = "BULLISH: PDH + ORB + VWAP Breakout"
                    sl_level = max(pdh, vwap) * 0.997
                elif ltp < pdl and ltp < vwap and ltp < orb_low:
                    setup = "BEARISH: PDL + ORB + VWAP Breakdown"
                    sl_level = min(pdl, vwap) * 1.003
                elif ltp > vwap and ltp > orb_high:
                    setup = "BULLISH: 15m ORB + Above VWAP"
                    sl_level = vwap * 0.997
                elif ltp < vwap and ltp < orb_low:
                    setup = "BEARISH: 15m ORB + Below VWAP"
                    sl_level = vwap * 1.003
                else:
                    setup = "WATCHLIST: High RVOL Consolidation"
                    sl_level = vwap * 0.996

                results.append({
                    "Symbol": ticker.replace(".NS", ""),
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

    df_res = pd.DataFrame(results)
    if not df_res.empty:
        df_res = df_res.sort_values(by="RVOL", ascending=False).reset_index(drop=True)
    return df_res


def fetch_stock_news(symbol, max_items=4):
    try:
        clean_sym = symbol.replace("&", "and")
        query = urllib.parse.quote_plus(f"{clean_sym} NSE stock news India")
        rss_url = f"https://google.com{query}&hl=en-IN&gl=IN&ceid=IN:en"
        feed = feedparser.parse(rss_url)
        headlines = [f"- {entry.title} ({entry.get('published', '')[:16]})" for entry in feed.entries[:max_items]]
        return "\n".join(headlines) if headlines else "- No major overnight RSS headlines found."
    except Exception:
        return "- News feed temporarily unavailable for this ticker."


def run_gemini_analyst(api_key, index_df, candidates_df):
    client = genai.Client(api_key=api_key)
    stock_blocks = []
    for _, row in candidates_df.head(7).iterrows():
        news = fetch_stock_news(row["Symbol"])
        block = (
            f"STOCK: {row['Symbol']} | LTP: Rs {row['LTP']} | Day Chg: {row['Day Chg %']}% | "
            f"Gap: {row['Gap %']}% | RVOL: {row['RVOL']}x | ATR: {row['ATR %']}%\n"
            f"Levels -> PDH: Rs {row['PDH']}, PDL: Rs {row['PDL']}, VWAP: Rs {row['VWAP']}, "
            f"15m ORB: Rs {row['15m ORB Low']} - Rs {row['15m ORB High']}\n"
            f"Quant Signal: {row['Setup']}\n"
            f"Recent Headlines:\n{news}\n"
        )
        stock_blocks.append(block)

    prompt_lines = [
        "You are a senior proprietary intraday equity analyst at an Indian NSE trading desk.",
        "Analyze the current index context and the pre-screened high-RVOL F&O stocks below.",
        "INDEX CONTEXT:",
        index_df.to_string(index=False),
        "FILTERED CANDIDATES & NEWS:",
        "".join(stock_blocks),
        "TASK:",
        "1. Grade the catalyst for each stock (A+ High-Impact Catalyst vs. Technical-Only Flow vs. Noise).",
        "2. Rank the TOP 3 Stocks in Play for intraday trading right now based on Index Alignment + RVOL + VWAP/PDH/PDL confluence.",
        "3. For each of the Top 3, provide: Direction (Long/Short), Ideal Entry Zone (5m pullback to VWAP/PDH), Structural Stop-Loss, Target 1 (1:1.5 R:R), and Key Invalidation Warning.",
        "Keep your response crisp, structured, and actionable."
    ]
    prompt = "\n\n".join(prompt_lines)
    response = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
    return response.text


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


fno_list = get_nse_fno_universe()
st.title("📊 NSE AI Intraday Catalyst & Confluence Screener")
st.caption(f"Scanning {len(fno_list)} NSE F&O Stocks | Last Refreshed: {datetime.now().strftime('%d %b %Y, %I:%M %p IST')}")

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

st.subheader("1. Benchmark & Sector Index Context (Top-Down Filter)")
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

st.subheader("2. High-Probability F&O Stocks in Play")
with st.spinner(f"Batch scanning {len(fno_list)} NSE F&O stocks for RVOL, ATR, VWAP & 15m ORB..."):
    screened_df = screen_fno_stocks(fno_list, min_rvol=min_rvol, min_atr_pct=min_atr)

if screened_df.empty:
    st.warning("No stocks currently meet your strict RVOL & ATR thresholds. Lower the sidebar filters slightly to inspect borderline setups.")
else:
    risk_per_share = (screened_df["LTP"] - screened_df["Suggested SL"]).abs().replace(0, np.nan)
    screened_df["MIS Qty (1% Risk)"] = (max_risk_rs / risk_per_share).fillna(0).astype(int)
    screened_df["Est. MIS Margin (5x)"] = ((screened_df["MIS Qty (1% Risk)"] * screened_df["LTP"]) / 5).round(0).astype(int)
    display_cols = [
        "Symbol", "LTP", "Day Chg %", "Gap %", "RVOL", "ATR %",
        "VWAP", "PDH", "PDL", "Suggested SL", "MIS Qty (1% Risk)", "Est. MIS Margin (5x)", "Setup"
    ]
    st.dataframe(screened_df[display_cols], use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("3. 🤖 AI Catalyst & Confluence Analyst")
    if st.button("Run AI Catalyst & Trade Plan Analysis", type="primary"):
        if not api_key:
            st.error("Please add your free Gemini API key in Streamlit Secrets or the sidebar.")
        else:
            with st.spinner("Reading live news RSS feeds & grading setups with Gemini..."):
                ai_report = run_gemini_analyst(api_key, index_df, screened_df)
                st.markdown(ai_report)

    st.divider()
    st.subheader("4. 🕯️ 5-Minute Execution Chart Inspector")
    selected_sym = st.selectbox("Select Stock to Inspect Levels", screened_df["Symbol"].tolist())
    sel_row = screened_df[screened_df["Symbol"] == selected_sym].iloc[0]
    fig = plot_intraday_chart(
        sel_row["Ticker"], sel_row["PDH"], sel_row["PDL"],
        sel_row["15m ORB High"], sel_row["15m ORB Low"]
    )
    st.plotly_chart(fig, use_container_width=True)

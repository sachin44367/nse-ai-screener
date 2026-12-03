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

# ---------------------------------------------------------
# 1. PAGE CONFIG & FALLBACK LIQUID NSE F&O UNIVERSE
# ---------------------------------------------------------
st.set_page_config(
    page_title="NSE AI Intraday Desk",
    page_icon="📈",
    layout="wide"
)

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
    """Attempts to auto-fetch live F&O underlying symbols from NSE archives, with safe fallback."""
    try:
        url = "https://nseindia.com"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
        df = pd.read_csv(io.StringIO(raw))
        df.columns = [c.strip() for c in df.columns]
        sym_col = [c for c in df.columns if "SYMBOL" in c.upper()][0]
        syms = df[sym_col].astype(str).str.strip().unique()
        valid = [f"{s}.NS" for s in syms if s.isalpha() and s not in ("SYMBOL", "NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50")]
        if len(valid) >= 80:
            return sorted(list(set(valid)))
    except Exception:
        pass
    return FALLBACK_FNO


# ---------------------------------------------------------
# 2. FAST BATCH DATA INGESTION & SCREENING ENGINE
# ---------------------------------------------------------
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

                if ltp > pdh:
                    bias = "BULLISH (Above PDH)"
                elif ltp < pdl:
                    bias = "BEARISH (Below PDL)"
                else:
                    bias = "RANGE (Inside PDH-PDL)"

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

            # 14-Day ATR %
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

            # Intraday VWAP
            tp = (today_df["High"] + today_df["Low"] + today_df["Close"]) / 3
            cum_vol = today_df["Volume"].cumsum()
            if float(cum_vol.iloc[-1]) == 0:
                continue
            vwap = float((tp * today_df["Volume"]).cumsum().iloc[-1] / cum_vol.iloc[-1])

            # 15-Minute Opening Range
            orb_high = float(today_df["High"].iloc[:3].max())
            orb_low = float(today_df["Low"].iloc[:3].min())

            # Time-of-Day Relative Volume (RVOL)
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
    query = urllib.parse.quote(f"{symbol} NSE stock news India")
    rss_url = f"https://google.com{query}&hl=en-IN&gl=IN&ceid=IN:en"
    feed = feedparser.parse(rss_url)
    headlines = []
    for entry in feed.entries[:max_items]:
        headlines.append(f"- {entry.title} ({entry.get('published', '')[:16]})")
    return "\n".join(headlines) if headlines else "- No major overnight RSS headlines found."


def run_gemini_analyst(api_key, index_df, candidates_df):
    client = genai.Client(api_key=api_key)

    stock_blocks = []
    for _, row in candidates_df.head(7).iterrows():
        news = fetch_stock_news(row["Symbol"])
        block = (
            f"STOCK: {row['Symbol']} | LTP: ₹{row['LTP']} | Day Chg: {row['Day Chg %']}% | "
            f"Gap: {row['Gap %']}% | RVOL: {row['RVOL']}x | ATR: {row['ATR %']}%\n"
            f"Levels -> PDH: ₹{row['PDH']}, PDL: ₹{row['PDL']}, VWAP: ₹{row['VWAP']}, "
            f"15m ORB: ₹{row['15m ORB Low']} - ₹{row['15m ORB High']}\n"
            f"Quant Signal: {row['Setup']}\n"
            f"Recent Headlines:\n{news}\n"
        )
        stock_blocks.append(block)

    prompt = f"""
    You are a senior proprietary intraday equity analyst at an Indian NSE trading desk.
    Analyze the current index context and the pre-screened high-RVOL F&O stocks below.

    INDEX CONTEXT:

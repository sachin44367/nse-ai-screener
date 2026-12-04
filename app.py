import streamlit as st
import streamlit.components.v1 as components
import yfinance as yf
import pandas as pd
import numpy as np
import feedparser
import requests
import urllib.parse
import io
import pytz
import plotly.graph_objects as go
from google import genai
from datetime import datetime, time

st.set_page_config(page_title="NSE Multi-Horizon AI Desk", page_icon="📈", layout="wide")

IST = pytz.timezone("Asia/Kolkata")

def get_ist_now():
    return datetime.now(IST)

def is_nse_market_open(now_ist):
    if now_ist.weekday() >= 5:
        return False
    return time(9, 15) <= now_ist.time() <= time(15, 30)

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
    "M&M": "Auto", "MARUTI": "Auto", "BAJAJ-AUTO": "Auto", "EICHERMOT": "Auto", "HEROMOTOCO": "Auto",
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
    "M&M.NS", "MARUTI.NS", "SUNPHARMA.NS", "CIPLA.NS", "NTPC.NS",
    "POWERGRID.NS", "TATASTEEL.NS", "HINDALCO.NS", "JSWSTEEL.NS",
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
        url = "https://" + "nseindia.com"
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=8)
        if resp.status_code == 200:
            df = pd.read_csv(io.StringIO(resp.text))
            df.columns = [c.strip() for c in df.columns]
            sym_col = [c for c in df.columns if "SYMBOL" in c.upper()][0]
            syms = df[sym_col].astype(str).str.strip().unique()
            valid = [
                f"{s}.NS" for s in syms
                if s not in ("SYMBOL", "NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50", "TATAMOTORS")
                and len(s) >= 2
            ]
            if len(valid) >= 80:
                return sorted(list(set(valid)))
    except Exception:
        pass
    return sorted(list(set(FALLBACK_FNO)))


@st.cache_data(ttl=240)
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
                    "Index": name, "LTP": round(ltp, 2), "Change %": round(chg_pct, 2),
                    "PDH": round(pdh, 2), "PDL": round(pdl, 2), "Bias": bias
                })
        except Exception:
            continue
    return pd.DataFrame(summary)


def compute_rsi(series, period=14):
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(period).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


@st.cache_data(ttl=300)
def scan_multi_horizon_universe(tickers):
    """Downloads 1-year daily & 5-day 5m data once to power Scalping, Intraday, Swing, Short-Term & Long-Term screens."""
    rows = []
    data_d = yf.download(tickers, period="1y", interval="1d", group_by="ticker", progress=False, threads=True)
    data_i = yf.download(tickers, period="5d", interval="5m", group_by="ticker", progress=False, threads=True)

    for ticker in tickers:
        try:
            df_d = data_d[ticker].dropna(how="all") if len(tickers) > 1 else data_d
            df_i = data_i[ticker].dropna(how="all") if len(tickers) > 1 else data_i
            if len(df_d) < 60 or df_i.empty:
                continue

            # Daily Indicators (for Swing, Short-Term & Long-Term)
            close_d = df_d["Close"]
            pdc = float(close_d.iloc[-2])
            pdh = float(df_d["High"].iloc[-2])
            pdl = float(df_d["Low"].iloc[-2])

            tr = pd.concat([
                df_d["High"] - df_d["Low"],
                (df_d["High"] - close_d.shift()).abs(),
                (df_d["Low"] - close_d.shift()).abs()
            ], axis=1).max(axis=1)
            atr_14 = float(tr.rolling(14).mean().iloc[-1])
            atr_pct = (atr_14 / max(pdc, 1)) * 100

            ema_20 = float(close_d.ewm(span=20, adjust=False).mean().iloc[-1])
            ema_50 = float(close_d.ewm(span=50, adjust=False).mean().iloc[-1])
            sma_200 = float(close_d.rolling(200).mean().iloc[-1]) if len(close_d) >= 200 else float(close_d.rolling(100).mean().iloc[-1])
            rsi_14 = float(compute_rsi(close_d, 14).iloc[-1])

            high_10d = float(df_d["High"].iloc[-11:-1].max())
            low_10d = float(df_d["Low"].iloc[-11:-1].min())
            high_52w = float(df_d["High"].max())
            low_52w = float(df_d["Low"].min())

            avg_vol_20d = float(df_d["Volume"].iloc[-21:-1].mean())
            today_d_vol = float(df_d["Volume"].iloc[-1])
            daily_vol_ratio = round(today_d_vol / avg_vol_20d, 2) if avg_vol_20d > 0 else 1.0

            ret_1m = ((float(close_d.iloc[-1]) - float(close_d.iloc[-22])) / float(close_d.iloc[-22])) * 100
            ret_6m = ((float(close_d.iloc[-1]) - float(close_d.iloc[-126])) / float(close_d.iloc[-126])) * 100 if len(close_d) >= 126 else ret_1m

            # Intraday 5m Indicators (for Scalping & Intraday)
            latest_date = df_i.index[-1].date()
            today_df = df_i[df_i.index.date == latest_date].copy()
            if len(today_df) < 3:
                continue

            ltp = float(today_df["Close"].iloc[-1])
            day_chg_pct = ((ltp - pdc) / pdc) * 100
            tp = (today_df["High"] + today_df["Low"] + today_df["Close"]) / 3
            cum_vol = today_df["Volume"].cumsum()
            if float(cum_vol.iloc[-1]) == 0:
                continue
            vwap = float((tp * today_df["Volume"]).cumsum().iloc[-1] / cum_vol.iloc[-1])
            ema9_5m = float(today_df["Close"].ewm(span=9, adjust=False).mean().iloc[-1])

            orb_high = float(today_df["High"].iloc[:3].max())
            orb_low = float(today_df["Low"].iloc[:3].min())

            bars_elapsed = len(today_df)
            today_vol = float(today_df["Volume"].sum())
            past_dates = sorted(list(set(df_i.index.date)))[:-1]
            past_vols = [
                float(df_i[df_i.index.date == d]["Volume"].iloc[:bars_elapsed].sum())
                for d in past_dates[-4:] if len(df_i[df_i.index.date == d]) >= bars_elapsed
            ]
            avg_vol = np.mean(past_vols) if past_vols else today_vol
            rvol = round(today_vol / avg_vol, 2) if avg_vol > 0 else 1.0

            recent_vols = today_df["Volume"].iloc[-11:-1]
            avg_5m_vol = float(recent_vols.mean()) if len(recent_vols) >= 3 else 0
            last_5m_vol = float(today_df["Volume"].iloc[-1])
            vol_spike_5m = round(last_5m_vol / avg_5m_vol, 2) if avg_5m_vol > 0 else 1.0

            sym = ticker.replace(".NS", "")
            sector = SECTOR_MAP.get(sym, "Other F&O")
            dist_52w_high = round(((ltp - high_52w) / high_52w) * 100, 2)

            # Classify Scalping Signal
            if vol_spike_5m >= 2.0 and ltp > vwap and ltp > ema9_5m:
                scalp_sig = "SCALP BUY (5m Vol Spike + >9EMA/VWAP)"
            elif vol_spike_5m >= 2.0 and ltp < vwap and ltp < ema9_5m:
                scalp_sig = "SCALP SELL (5m Vol Spike + <9EMA/VWAP)"
            else:
                scalp_sig = "NONE"

            # Classify Swing Signal (3-15 Days)
            if ltp > ema_20 > ema_50 and 52 <= rsi_14 <= 74 and (ltp >= high_10d * 0.995 or daily_vol_ratio >= 1.3):
                swing_sig = "SWING BUY (10d Breakout + 20>50 EMA)"
            elif ltp < ema_20 < ema_50 and 26 <= rsi_14 <= 48 and (ltp <= low_10d * 1.005 or daily_vol_ratio >= 1.3):
                swing_sig = "SWING SHORT (10d Breakdown + 20<50 EMA)"
            else:
                swing_sig = "NONE"

            # Classify Short-Term Positional (2-8 Weeks)
            if ltp > ema_50 > sma_200 and dist_52w_high >= -6.0 and ret_1m >= 4.0:
                short_term_sig = "POSITIONAL BUY (52W High Momentum)"
            elif ltp < ema_50 < sma_200 and ret_1m <= -5.0:
                short_term_sig = "POSITIONAL SHORT (Below 50 & 200 DMA)"
            else:
                short_term_sig = "NONE"

            # Classify Long-Term Investment (6M - 3Y+)
            dist_200dma = ((ltp - sma_200) / max(sma_200, 1)) * 100
            if ltp > sma_200 and ema_50 > sma_200 and 0 <= dist_200dma <= 15.0 and ret_6m > 5.0:
                long_term_sig = "ACCUMULATE (Healthy Uptrend Above 200 DMA)"
            elif ltp > sma_200 and ret_6m > 15.0:
                long_term_sig = "CORE HOLD / BUY ON DIPS"
            else:
                long_term_sig = "NONE"

            rows.append({
                "Symbol": sym, "Sector": sector, "Ticker": ticker,
                "LTP": round(ltp, 2), "Day Chg %": round(day_chg_pct, 2),
                "RVOL": rvol, "5m Spike": vol_spike_5m, "ATR %": round(atr_pct, 2),
                "ATR Rs": round(atr_14, 2), "VWAP": round(vwap, 2),
                "PDH": round(pdh, 2), "PDL": round(pdl, 2),
                "15m ORB High": round(orb_high, 2), "15m ORB Low": round(orb_low, 2),
                "20 EMA": round(ema_20, 2), "50 EMA": round(ema_50, 2), "200 SMA": round(sma_200, 2),
                "RSI (14)": round(rsi_14, 1), "52W High": round(high_52w, 2),
                "Dist 52W %": dist_52w_high, "1M Ret %": round(ret_1m, 2), "6M Ret %": round(ret_6m, 2),
                "Daily Vol Ratio": daily_vol_ratio,
                "Scalp Signal": scalp_sig, "Swing Signal": swing_sig,
                "Short-Term Signal": short_term_sig, "Long-Term Signal": long_term_sig
            })
        except Exception:
            continue
    return pd.DataFrame(rows)


@st.cache_data(ttl=3600)
def enrich_long_term_fundamentals(tickers):
    """Fetches ROE, Debt/Equity, P/E, and Revenue/Earnings growth for Long-Term candidates."""
    fund_rows = []
    for t in tickers[:12]:
        try:
            info = yf.Ticker(t).info
            roe = info.get("returnOnEquity")
            de = info.get("debtToEquity")
            pe = info.get("trailingPE")
            rev_g = info.get("revenueGrowth")
            earn_g = info.get("earningsGrowth")
            fund_rows.append({
                "Symbol": t.replace(".NS", ""),
                "ROE %": round(roe * 100, 1) if roe is not None else "N/A",
                "Debt/Eq": round(de / 100, 2) if de is not None else "N/A",
                "Trailing P/E": round(pe, 1) if pe is not None else "N/A",
                "Rev Growth %": round(rev_g * 100, 1) if rev_g is not None else "N/A",
                "Earnings Growth %": round(earn_g * 100, 1) if earn_g is not None else "N/A"
            })
        except Exception:
            continue
    return pd.DataFrame(fund_rows)


def fetch_stock_news(symbol, max_items=3):
    try:
        clean_sym = symbol.replace("&", "and")
        params = urllib.parse.urlencode({"q": f"{clean_sym} NSE stock news India", "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
        resp = requests.get(f"https://google.com?{params}", headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
        feed = feedparser.parse(resp.content)
        headlines = [f"- {entry.title}" for entry in feed.entries[:max_items]]
        return "\n".join(headlines) if headlines else "- No major recent headlines."
    except Exception:
        return "- News unavailable."


def run_multi_horizon_gemini(api_key, horizon_choice, index_df, subset_df):
    clean_key = api_key.strip().strip('"').strip("'")
    blocks = []
    for _, r in subset_df.head(6).iterrows():
        news = fetch_stock_news(r["Symbol"])
        blocks.append(
            f"STOCK: {r['Symbol']} ({r['Sector']}) | LTP: Rs {r['LTP']} | Day: {r['Day Chg %']}% | "
            f"1M Ret: {r['1M Ret %']}% | 6M Ret: {r['6M Ret %']}% | RSI: {r['RSI (14)']} | ATR: {r['ATR %']}%\n"
            f"Moving Avgs -> 20EMA: Rs {r['20 EMA']}, 50EMA: Rs {r['50 EMA']}, 200SMA: Rs {r['200 SMA']}, 52W High: Rs {r['52W High']}\n"
            f"Intraday -> VWAP: Rs {r['VWAP']}, RVOL: {r['RVOL']}x, 5m Spike: {r['5m Spike']}x\n"
            f"News:\n{news}\n"
        )

    prompt = "\n\n".join([
        f"You are a senior NSE equity strategist advising on **{horizon_choice}** setups.",
        "INDEX CONTEXT:", index_df.to_string(index=False),
        f"SCREENED {horizon_choice.upper()} CANDIDATES:", "".join(blocks),
        f"TASK: Rank the TOP 3 {horizon_choice} picks. For each pick provide: "
        "1) Catalyst & Trend Thesis, 2) Exact Entry Zone, 3) Structural Stop-Loss / Thesis Invalidation Level, "
        "4) Target 1 & Target 2, and 5) Key Risk/Warning."
    ])

    last_err = ""
    for api_ver in ["v1beta", "v1"]:
        try:
            ver_client = genai.Client(api_key=clean_key, http_options={"api_version": api_ver})
            available = [
                m.name.replace("models/", "") for m in ver_client.models.list()
                if "flash" in m.name.lower() and "image" not in m.name.lower() and "audio" not in m.name.lower()
            ]
            for model_name in (available or ["gemini-2.5-flash", "gemini-2.0-flash"])[:3]:
                try:
                    return ver_client.models.generate_content(model=model_name, contents=prompt).text
                except Exception as e:
                    last_err = str(e)
        except Exception as e:
            last_err = str(e)
    return f"⚠️ **Gemini API Notice:** `{last_err}`"


def plot_multi_chart(ticker, mode, row):
    if mode in ("Scalping (5m)", "Intraday (5m)"):
        df = yf.download(ticker, period="2d", interval="5m", progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        latest_date = df.index[-1].date()
        plot_df = df[df.index.date == latest_date].copy()
        tp = (plot_df["High"] + plot_df["Low"] + plot_df["Close"]) / 3
        plot_df["VWAP"] = (tp * plot_df["Volume"]).cumsum() / plot_df["Volume"].cumsum()
        plot_df["EMA9"] = plot_df["Close"].ewm(span=9, adjust=False).mean()

        fig = go.Figure()
        fig.add_trace(go.Candlestick(x=plot_df.index, open=plot_df["Open"], high=plot_df["High"], low=plot_df["Low"], close=plot_df["Close"], name="5m Price"))
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["VWAP"], mode="lines", line=dict(color="orange", width=2), name="VWAP"))
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["EMA9"], mode="lines", line=dict(color="#38bdf8", width=1.3, dash="dot"), name="9 EMA"))
        fig.add_hline(y=row["PDH"], line_dash="dash", line_color="green", annotation_text="PDH")
        fig.add_hline(y=row["PDL"], line_dash="dash", line_color="red", annotation_text="PDL")
        fig.update_layout(title=f"{row['Symbol']} — 5-Minute Execution Chart", xaxis_rangeslider_visible=False, height=460, template="plotly_dark")
        return fig
    else:
        df = yf.download(ticker, period="1y", interval="1d", progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df["EMA20"] = df["Close"].ewm(span=20, adjust=False).mean()
        df["EMA50"] = df["Close"].ewm(span=50, adjust=False).mean()
        df["SMA200"] = df["Close"].rolling(200).mean()
        plot_df = df.iloc[-120:].copy()

        fig = go.Figure()
        fig.add_trace(go.Candlestick(x=plot_df.index, open=plot_df["Open"], high=plot_df["High"], low=plot_df["Low"], close=plot_df["Close"], name="Daily Price"))
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["EMA20"], mode="lines", line=dict(color="#00ff88", width=1.6), name="20 EMA"))
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["EMA50"], mode="lines", line=dict(color="orange", width=1.8), name="50 EMA"))
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["SMA200"], mode="lines", line=dict(color="#ff4d4d", width=2.0), name="200 SMA"))
        fig.update_layout(title=f"{row['Symbol']} — Daily Positional & Swing Chart (20 / 50 / 200 MA)", xaxis_rangeslider_visible=False, height=460, template="plotly_dark")
        return fig


# ---------------------------------------------------------
# UI LAYOUT
# ---------------------------------------------------------
now_ist = get_ist_now()
market_open = is_nse_market_open(now_ist)
fno_list = get_nse_fno_universe()

st.title("📊 NSE Multi-Horizon AI Trading & Investing Desk")
status_badge = "🟢 NSE LIVE SESSION" if market_open else "🔴 NSE MARKET CLOSED (Last Session Data)"
st.caption(f"{status_badge} | Horizons: Scalping • Intraday • Swing • Short-Term • Long-Term | {now_ist.strftime('%d %b %Y, %I:%M %p IST')}")

with st.sidebar:
    st.header("⚙️ Portfolio & Risk Sizing")
    capital = st.number_input("Trading / Investment Capital (₹)", min_value=10000, value=100000, step=10000)
    risk_pct = st.slider("Max Risk per Trade (%)", min_value=0.5, max_value=3.0, value=1.0, step=0.25)
    max_risk_rs = capital * (risk_pct / 100)
    st.info(f"**Max Risk / Trade:** ₹{max_risk_rs:,.0f}")
    api_key = st.secrets.get("GEMINI_API_KEY", "")
    if not api_key:
        api_key = st.text_input("Enter Free Gemini API Key", type="password")
    if st.button("🔄 Refresh All Market Scans", width="stretch"):
        st.cache_data.clear()
        st.rerun()

# Top-Down Benchmark Context
index_df = fetch_index_context()
if not index_df.empty:
    cols = st.columns(len(index_df))
    for i, row in index_df.iterrows():
        with cols[i]:
            st.metric(label=f"{row['Index']} ({row['Bias'].split()[0]})", value=f"{row['LTP']:,.2f}", delta=f"{row['Change %']}%")

st.divider()

with st.spinner(f"Running Multi-Horizon Scan across {len(fno_list)} NSE F&O stocks..."):
    full_df = scan_multi_horizon_universe(fno_list)

if full_df.empty:
    st.warning("Market data temporarily unavailable. Click Refresh All Market Scans.")
else:
    tab_scalp, tab_intra, tab_swing, tab_short, tab_long = st.tabs([
        "⚡ Scalping (5m)",
        "📈 Intraday (15m+5m)",
        "🌊 Swing (3–15 Days)",
        "🎯 Short-Term (2–8 Weeks)",
        "🏛️ Long-Term (6M–3Y+)"
    ])

    # 1. SCALPING TAB
    with tab_scalp:
        st.subheader("⚡ High-Momentum 5-Minute Scalping Setups (≥ 2.0x 5m Volume Spike)")
        scalp_df = full_df[full_df["Scalp Signal"] != "NONE"].copy()
        if scalp_df.empty:
            st.info("No extreme 5-minute volume spike scalps right now (best active during 9:20–10:30 AM & 2:15–3:10 PM IST).")
        else:
            scalp_df["Scalp SL (0.5%)"] = np.where(
                scalp_df["Scalp Signal"].str.contains("BUY"),
                (scalp_df["LTP"] * 0.995).round(2),
                (scalp_df["LTP"] * 1.005).round(2)
            )
            scalp_df["Target 1 (0.8%)"] = np.where(
                scalp_df["Scalp Signal"].str.contains("BUY"),
                (scalp_df["LTP"] * 1.008).round(2),
                (scalp_df["LTP"] * 0.992).round(2)
            )
            scalp_df["MIS Qty"] = (max_risk_rs / (scalp_df["LTP"] * 0.005)).astype(int)
            st.dataframe(
                scalp_df[["Symbol", "Sector", "LTP", "Day Chg %", "5m Spike", "RVOL", "VWAP", "Scalp SL (0.5%)", "Target 1 (0.8%)", "MIS Qty", "Scalp Signal"]],
                width="stretch", hide_index=True
            )

    # 2. INTRADAY TAB
    with tab_intra:
        st.subheader("📈 Intraday Trend & ORB + VWAP Setups")
        intra_df = full_df[(full_df["RVOL"] >= 1.15) & (full_df["ATR %"] >= 1.2)].sort_values(by="RVOL", ascending=False).copy()
        intra_df["Intraday SL"] = np.where(intra_df["Day Chg %"] >= 0, (intra_df["VWAP"] * 0.996).round(2), (intra_df["VWAP"] * 1.004).round(2))
        risk_sh = (intra_df["LTP"] - intra_df["Intraday SL"]).abs().replace(0, np.nan)
        intra_df["MIS Qty"] = (max_risk_rs / risk_sh).fillna(0).astype(int)
        st.dataframe(
            intra_df[["Symbol", "Sector", "LTP", "Day Chg %", "RVOL", "ATR %", "VWAP", "PDH", "PDL", "Intraday SL", "MIS Qty"]],
            width="stretch", hide_index=True
        )

    # 3. SWING TRADING TAB (3 - 15 DAYS)
    with tab_swing:
        st.subheader("🌊 Swing Trading Setups (3–15 Days | 20 EMA > 50 EMA + 10-Day Breakout)")
        swing_df = full_df[full_df["Swing Signal"] != "NONE"].sort_values(by="Daily Vol Ratio", ascending=False).copy()
        if swing_df.empty:
            st.info("No stocks currently meet strict 10-day Swing Breakout criteria.")
        else:
            is_buy = swing_df["Swing Signal"].str.contains("BUY")
            swing_df["Swing SL (1.5x ATR)"] = np.where(is_buy, (swing_df["LTP"] - 1.5 * swing_df["ATR Rs"]).round(2), (swing_df["LTP"] + 1.5 * swing_df["ATR Rs"]).round(2))
            swing_df["Target 1 (1:2 R:R)"] = np.where(is_buy, (swing_df["LTP"] + 3.0 * swing_df["ATR Rs"]).round(2), (swing_df["LTP"] - 3.0 * swing_df["ATR Rs"]).round(2))
            swing_df["CNC Qty (1% Risk)"] = (max_risk_rs / (1.5 * swing_df["ATR Rs"]).replace(0, np.nan)).fillna(0).astype(int)
            st.dataframe(
                swing_df[["Symbol", "Sector", "LTP", "RSI (14)", "20 EMA", "50 EMA", "Daily Vol Ratio", "Swing SL (1.5x ATR)", "Target 1 (1:2 R:R)", "CNC Qty (1% Risk)", "Swing Signal"]],
                width="stretch", hide_index=True
            )

    # 4. SHORT-TERM POSITIONAL TAB (2 - 8 WEEKS)
    with tab_short:
        st.subheader("🎯 Short-Term Positional Calls (2–8 Weeks | Stage-2 52W High Momentum)")
        st_df = full_df[full_df["Short-Term Signal"] != "NONE"].sort_values(by="1M Ret %", ascending=False).copy()
        if st_df.empty:
            st.info("No stocks currently meet strict 52-Week High Positional criteria.")
        else:
            is_buy = st_df["Short-Term Signal"].str.contains("BUY")
            st_df["Positional SL (50 EMA)"] = st_df["50 EMA"]
            st_df["Target (+12%)"] = np.where(is_buy, (st_df["LTP"] * 1.12).round(2), (st_df["LTP"] * 0.88).round(2))
            risk_st = (st_df["LTP"] - st_df["Positional SL (50 EMA)"]).abs().replace(0, np.nan)
            st_df["CNC Qty"] = (max_risk_rs / risk_st).fillna(0).astype(int)
            st.dataframe(
                st_df[["Symbol", "Sector", "LTP", "1M Ret %", "52W High", "Dist 52W %", "50 EMA", "200 SMA", "Positional SL (50 EMA)", "Target (+12%)", "CNC Qty", "Short-Term Signal"]],
                width="stretch", hide_index=True
            )

    # 5. LONG-TERM INVESTMENT TAB (6M - 3Y+)
    with tab_long:
        st.subheader("🏛️ Long-Term Core Investing Calls (Uptrend Above 200 DMA + Quality Fundamentals)")
        lt_df = full_df[full_df["Long-Term Signal"] != "NONE"].sort_values(by="6M Ret %", ascending=False).copy()
        if lt_df.empty:
            st.info("No stocks currently meet long-term 200 DMA accumulation criteria.")
        else:
            lt_df["Accumulation Zone"] = (lt_df["50 EMA"] * 0.99).round(2).astype(str) + " - " + lt_df["LTP"].astype(str)
            lt_df["Thesis Invalidation"] = (lt_df["200 SMA"] * 0.97).round(2)
            st.dataframe(
                lt_df[["Symbol", "Sector", "LTP", "6M Ret %", "50 EMA", "200 SMA", "RSI (14)", "Accumulation Zone", "Thesis Invalidation", "Long-Term Signal"]],
                width="stretch", hide_index=True
            )
            if st.button("Load Fundamental Ratios (ROE, Debt/Eq, P/E, Growth) for Top Long-Term Picks"):
                with st.spinner("Fetching fundamental ratios..."):
                    fund_df = enrich_long_term_fundamentals(lt_df["Ticker"].tolist())
                    st.dataframe(fund_df, width="stretch", hide_index=True)

    # 6. AI MULTI-HORIZON ANALYST
    st.divider()
    st.subheader("🤖 AI Multi-Horizon Strategist & Trade Plan")
    c1, c2 = st.columns([1, 2])
    with c1:
        horizon_choice = st.selectbox("Select Strategy Horizon for AI Plan", [
            "Scalping (5m)", "Intraday", "Swing Trading (3–15 Days)",
            "Short-Term Positional (2–8 Weeks)", "Long-Term Investment (6M–3Y)"
        ])
    if st.button(f"Generate AI {horizon_choice} Trade Plan", type="primary"):
        if not api_key:
            st.error("Please add your Gemini API key in Streamlit Secrets or the sidebar.")
        else:
            target_map = {
                "Scalping (5m)": scalp_df if not scalp_df.empty else intra_df,
                "Intraday": intra_df,
                "Swing Trading (3–15 Days)": swing_df if not swing_df.empty else full_df,
                "Short-Term Positional (2–8 Weeks)": st_df if not st_df.empty else full_df,
                "Long-Term Investment (6M–3Y)": lt_df if not lt_df.empty else full_df
            }
            with st.spinner(f"Analyzing {horizon_choice} setups & live news with Gemini..."):
                report = run_multi_horizon_gemini(api_key, horizon_choice, index_df, target_map[horizon_choice])
                st.markdown(report)

    # 7. MULTI-TIMEFRAME CHART INSPECTOR
    st.divider()
    st.subheader("🕯️ Multi-Timeframe Chart Inspector")
    ch1, ch2 = st.columns([1, 1])
    with ch1:
        chart_sym = st.selectbox("Select Stock", full_df["Symbol"].sort_values().tolist())
    with ch2:
        chart_mode = st.selectbox("Chart Timeframe", ["Scalping (5m)", "Intraday (5m)", "Swing & Positional (Daily 20/50/200 MA)"])
    sel_row = full_df[full_df["Symbol"] == chart_sym].iloc[0]
    st.plotly_chart(plot_multi_chart(sel_row["Ticker"], chart_mode, sel_row), width="stretch")

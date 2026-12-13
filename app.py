from google.genai import types
import streamlit as st
import streamlit.components.v1 as components
import yfinance as yf
import pandas as pd
import numpy as np
import feedparser
import requests
import urllib.parse
import base64
import json
import io
import pytz
import plotly.graph_objects as go
from google import genai
from datetime import datetime, time

st.set_page_config(page_title="NSE Institutional Desk & Position Guardian", page_icon="🏛️", layout="wide")

IST = pytz.timezone("Asia/Kolkata")
GITHUB_REPO = "sachin44367/nse-ai-screener"
POSITIONS_PATH = "active_positions.json"
SNAPSHOTS_PATH = "research_snapshots.json"
@st.cache_data(ttl=240)
def get_vix_and_nifty_bench():
    vix_val, vix_regime = None, "NORMAL (14–18): Favor Pullbacks to VWAP / 20 EMA"
    nifty_1m_ret = 0.0
    try:
        vix_df = yf.download("^INDIAVIX", period="5d", interval="1d", progress=False)
        if isinstance(vix_df.columns, pd.MultiIndex):
            vix_df.columns = vix_df.columns.get_level_values(0)
        if not vix_df.empty:
            vix_val = round(float(vix_df["Close"].iloc[-1]), 2)
            if vix_val < 14.0:
                vix_regime = f"LOW VOLATILITY (VIX {vix_val}): Breakout & Trend Momentum Favored"
            elif vix_val > 18.0:
                vix_regime = f"HIGH VOLATILITY (VIX {vix_val}): Cut Position Size by 50% / Strict Hedge"
            else:
                vix_regime = f"MODERATE VOLATILITY (VIX {vix_val}): Pullback to VWAP / 20 EMA Favored"
    except Exception:
        pass
    try:
        n_df = yf.download("^NSEI", period="3mo", interval="1d", progress=False)
        if isinstance(n_df.columns, pd.MultiIndex):
            n_df.columns = n_df.columns.get_level_values(0)
        if len(n_df) >= 22:
            nifty_1m_ret = ((float(n_df["Close"].iloc[-1]) - float(n_df["Close"].iloc[-22])) / float(n_df["Close"].iloc[-22])) * 100
    except Exception:
        pass
    return vix_val, vix_regime, round(nifty_1m_ret, 2)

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
    "NIFTY PHARMA": "^CNXPHARMA",
    "NIFTY METAL": "^CNXMETAL",
    "NIFTY ENERGY": "^CNXENERGY"
}

INDEX_CONSTITUENTS = {
    "NIFTY 50": [
        "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "BHARTIARTL.NS",
        "INFY.NS", "SBIN.NS", "LT.NS", "ITC.NS", "HINDUNILVR.NS",
        "AXISBANK.NS", "KOTAKBANK.NS", "BAJFINANCE.NS", "BAJAJFINSV.NS", "M&M.NS",
        "MARUTI.NS", "SUNPHARMA.NS", "NTPC.NS", "POWERGRID.NS", "TITAN.NS",
        "ULTRACEMCO.NS", "TATASTEEL.NS", "JSWSTEEL.NS", "HINDALCO.NS", "ONGC.NS",
        "COALINDIA.NS", "ADANIENT.NS", "ADANIPORTS.NS", "WIPRO.NS", "HCLTECH.NS",
        "TECHM.NS", "ASIANPAINT.NS", "NESTLEIND.NS", "GRASIM.NS", "CIPLA.NS",
        "DRREDDY.NS", "APOLLOHOSP.NS", "TRENT.NS", "BEL.NS", "INDUSINDBK.NS",
        "SHRIRAMFIN.NS", "EICHERMOT.NS", "BAJAJ-AUTO.NS", "HEROMOTOCO.NS", "BPCL.NS",
        "BRITANNIA.NS", "TATACONSUM.NS", "SBILIFE.NS", "HDFCLIFE.NS", "DIVISLAB.NS"
    ],
    "BANK NIFTY": [
        "HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "AXISBANK.NS", "KOTAKBANK.NS",
        "INDUSINDBK.NS", "BANKBARODA.NS", "PNB.NS", "CANBK.NS", "FEDERALBNK.NS",
        "IDFCFIRSTB.NS", "AUBANK.NS"
    ],
    "NIFTY IT": [
        "TCS.NS", "INFY.NS", "HCLTECH.NS", "WIPRO.NS", "TECHM.NS",
        "LTIM.NS", "PERSISTENT.NS", "COFORGE.NS", "MPHASIS.NS", "LTTS.NS"
    ],
    "NIFTY AUTO": [
        "M&M.NS", "MARUTI.NS", "BAJAJ-AUTO.NS", "EICHERMOT.NS", "HEROMOTOCO.NS",
        "TVSMOTOR.NS", "ASHOKLEY.NS", "BHARATFORG.NS", "BOSCHLTD.NS", "MRF.NS",
        "BALKRISIND.NS", "MOTHERSON.NS", "EXIDEIND.NS", "TIINDIA.NS"
    ],
    "NIFTY PHARMA": [
        "SUNPHARMA.NS", "CIPLA.NS", "DRREDDY.NS", "DIVISLAB.NS", "LUPIN.NS",
        "AUROPHARMA.NS", "ALKEM.NS", "TORNTPHARM.NS", "ZYDUSLIFE.NS", "BIOCON.NS",
        "GLENMARK.NS", "LAURUSLABS.NS", "IPCALAB.NS", "GRANULES.NS"
    ],
    "NIFTY METAL": [
        "TATASTEEL.NS", "JSWSTEEL.NS", "HINDALCO.NS", "VEDL.NS", "NMDC.NS",
        "SAIL.NS", "NATIONALUM.NS", "JINDALSTEL.NS", "APLAPOLLO.NS", "HINDZINC.NS"
    ],
    "NIFTY ENERGY": [
        "RELIANCE.NS", "NTPC.NS", "POWERGRID.NS", "ONGC.NS", "COALINDIA.NS",
        "BPCL.NS", "IOC.NS", "GAIL.NS", "TATAPOWER.NS", "ADANIGREEN.NS",
        "ADANIENSOL.NS", "NHPC.NS", "SJVN.NS", "PETRONET.NS", "IGL.NS"
    ]
}

SECTOR_MAP = {}
for idx_name, syms in INDEX_CONSTITUENTS.items():
    if idx_name != "NIFTY 50":
        for s in syms:
            SECTOR_MAP[s.replace(".NS", "")] = idx_name.replace("NIFTY ", "")


def load_github_positions(gh_token):
    if not gh_token:
        return st.session_state.get("local_positions", []), None
    url = "https://api." + "git" + "hub" + ".com/repos/" + f"{GITHUB_REPO}/contents/{POSITIONS_PATH}"
    headers = {"Authorization": f"Bearer {gh_token.strip()}", "Accept": "application/vnd.github+json"}
    try:
        r = requests.get(url, headers=headers, timeout=8)
        if r.status_code == 200:
            data = r.json()
            decoded = base64.b64decode(data["content"]).decode("utf-8")
            return json.loads(decoded), data["sha"]
    except Exception:
        pass
    return [], None

def save_github_positions(gh_token, positions_list, sha=None):
    st.session_state["local_positions"] = positions_list
    if not gh_token:
        return False, "Saved locally (add GITHUB_TOKEN in Streamlit Secrets for 24/7 Telegram alerts)."
    url = "https://api." + "git" + "hub" + ".com/repos/" + f"{GITHUB_REPO}/contents/{POSITIONS_PATH}"
    headers = {"Authorization": f"Bearer {gh_token.strip()}", "Accept": "application/vnd.github+json"}
    content_b64 = base64.b64encode(json.dumps(positions_list, indent=2).encode("utf-8")).decode("utf-8")
    payload = {"message": f"Sync positions ({get_ist_now().strftime('%d %b %H:%M IST')})", "content": content_b64}
    if sha:
        payload["sha"] = sha
    try:
        r = requests.put(url, headers=headers, json=payload, timeout=10)
        if r.status_code in (200, 201):
            return True, "Synced to Cloud! Telegram Guardian will monitor this position automatically."
        return False, f"GitHub sync error ({r.status_code}): {r.text[:120]}"
    except Exception as e:
        return False, f"Sync failed: {e}"
def load_github_snapshots(gh_token):
    if not gh_token:
        return st.session_state.get("local_snapshots", []), None, None
    url = "https://api." + "git" + "hub" + ".com/repos/" + f"{GITHUB_REPO}/contents/{SNAPSHOTS_PATH}"
    headers = {
        "Authorization": f"Bearer {gh_token.strip()}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        r = requests.get(url, headers=headers, timeout=10)
        if r.status_code == 200:
            data = r.json()
            decoded = base64.b64decode(data["content"]).decode("utf-8")
            parsed = json.loads(decoded)
            if not isinstance(parsed, list):
                parsed = [parsed]
            return parsed, data["sha"], None
        if r.status_code == 404:
            # File does not exist yet in repo; safe to initialize fresh list
            return [], None, None
        return [], None, f"GitHub read error ({r.status_code}): {r.text[:120]}"
    except Exception as e:
        return [], None, f"Network error reading snapshots: {e}"

def save_github_snapshot(gh_token, new_snapshot_dict):
    if not gh_token or not gh_token.strip():
        local = st.session_state.get("local_snapshots", [])
        local.append(new_snapshot_dict)
        st.session_state["local_snapshots"] = local
        return False, "Saved locally only (GITHUB_TOKEN missing in Streamlit Secrets)."

    snapshots_list, sha, read_err = load_github_snapshots(gh_token)
    if read_err:
        # Abort write instead of overwriting existing history on transient failure
        return False, f"Aborted save to protect history — {read_err}"

    snapshots_list.append(new_snapshot_dict)
    st.session_state["local_snapshots"] = snapshots_list

    url = "https://api." + "git" + "hub" + ".com/repos/" + f"{GITHUB_REPO}/contents/{SNAPSHOTS_PATH}"
    headers = {
        "Authorization": f"Bearer {gh_token.strip()}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    content_b64 = base64.b64encode(
        json.dumps(snapshots_list, indent=2, default=str).encode("utf-8")
    ).decode("utf-8")

    payload = {
        "message": f"Save research snapshot ({get_ist_now().strftime('%d %b %H:%M IST')})",
        "content": content_b64,
    }
    if sha:
        payload["sha"] = sha

    try:
        r = requests.put(url, headers=headers, json=payload, timeout=12)
        if r.status_code in (200, 201):
            return True, f"Research snapshot #{len(snapshots_list)} saved to GitHub ({SNAPSHOTS_PATH})!"
        return False, f"GitHub write error ({r.status_code}): {r.text[:150]}"
    except Exception as e:
        return False, f"Network error saving snapshot: {e}"

@st.cache_data(ttl=60)
def cached_load_snapshots(gh_token):
    return load_github_snapshots(gh_token)

@st.cache_data(ttl=1800)
def fetch_live_fundamentals_and_technicals(symbol_clean):

    ticker_str = symbol_clean if symbol_clean.endswith(".NS") else f"{symbol_clean}.NS"
    tk = yf.Ticker(ticker_str)
    info = tk.info or {}
    hist = tk.history(period="1y", interval="1d")
    ltp = float(hist["Close"].iloc[-1]) if not hist.empty else float(info.get("currentPrice") or 0)
    ema20 = float(hist["Close"].ewm(span=20, adjust=False).mean().iloc[-1]) if len(hist) >= 20 else ltp
    ema50 = float(hist["Close"].ewm(span=50, adjust=False).mean().iloc[-1]) if len(hist) >= 50 else ltp
    ema200 = float(hist["Close"].ewm(span=200, adjust=False).mean().iloc[-1]) if len(hist) >= 200 else ltp
    w52_high = float(hist["High"].max()) if not hist.empty else float(info.get("fiftyTwoWeekHigh") or ltp)
    w52_low = float(hist["Low"].min()) if not hist.empty else float(info.get("fiftyTwoWeekLow") or ltp)

    if ltp > ema20 > ema50 > ema200:
        posture = "Strong Bullish Alignment (Above 20/50/200 EMA)"
    elif ltp > ema200 and ltp > ema50:
        posture = "Bullish Uptrend (Above 50 & 200 EMA)"
    elif ltp > ema200 and ltp < ema50:
        posture = "Pullback to Support (Above 200 EMA, Below 50 EMA)"
    else:
        posture = "Consolidation / Below 200 EMA"

    pe = info.get("trailingPE") or info.get("forwardPE")
    roe = info.get("returnOnEquity")
    peg = info.get("pegRatio")

    return {
        "symbol": symbol_clean.replace(".NS", ""),
        "ltp": round(ltp, 2),
        "pe": round(float(pe), 2) if pe else None,
        "roe_pct": round(float(roe) * 100, 2) if roe else None,
        "peg": round(float(peg), 2) if peg else None,
        "w52_high": round(w52_high, 2),
        "w52_low": round(w52_low, 2),
        "ema20": round(ema20, 2),
        "ema50": round(ema50, 2),
        "ema200": round(ema200, 2),
        "posture": posture,
    }

@st.cache_data(ttl=86400)
def get_nse_fno_universe():
    base_set = set()
    for syms in INDEX_CONSTITUENTS.values():
        base_set.update(syms)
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
                base_set.update(valid)
    except Exception:
        pass
    return sorted(list(base_set))


def get_period_for_interval(interval):
    return {"1m": "2d", "2m": "5d", "5m": "5d", "15m": "10d", "30m": "15d", "60m": "30d"}.get(interval, "5d")


def get_orb_bars_count(interval):
    return {"1m": 15, "2m": 8, "5m": 3, "15m": 1, "30m": 1, "60m": 1}.get(interval, 3)


def compute_rsi(series, period=14):
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(period).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def compute_adx(high_s, low_s, close_s, period=14):
  """Compute Wilder's ADX (Average Directional Index) from High, Low, Close series."""
  up_move = high_s.diff()
  down_move = -low_s.diff()

  plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
  minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)

  tr = pd.concat(
      [
          high_s - low_s,
          (high_s - close_s.shift()).abs(),
          (low_s - close_s.shift()).abs(),
      ],
      axis=1,
  ).max(axis=1)

  alpha = 1.0 / period
  atr = tr.ewm(alpha=alpha, adjust=False).mean()
  plus_di = 100.0 * (plus_dm.ewm(alpha=alpha, adjust=False).mean() / atr)
  minus_di = 100.0 * (minus_dm.ewm(alpha=alpha, adjust=False).mean() / atr)

  dx = (
      100.0
      * (plus_di - minus_di).abs()
      / (plus_di + minus_di).replace(0, np.nan)
  )
  adx = dx.ewm(alpha=alpha, adjust=False).mean()
  return adx

def compute_clv(high_val, low_val, close_val):
  """Compute Close Location Value (CLV) in range [-1.0, +1.0]."""
  hl_range = high_val - low_val
  if hl_range == 0 or pd.isna(hl_range):
    return 0.0
  return ((close_val - low_val) - (high_val - close_val)) / hl_range
@st.cache_data(ttl=240)
def get_prev_day_ohlc(df_d):
    """Returns accurate (PDO, PDH, PDL, PDC) both during live NSE hours and after market close."""
    today_ist = get_ist_now().date()
    last_bar_date = df_d.index[-1].date() if hasattr(df_d.index[-1], "date") else None
    # During live session, iloc[-1] is today's incomplete bar -> previous completed day is iloc[-2].
    # After 15:30 IST or on weekends, iloc[-1] IS the latest completed session!
    idx = -2 if (last_bar_date == today_ist and is_nse_market_open(get_ist_now()) and len(df_d) >= 2) else -1
    prev_bar = df_d.iloc[idx]
    return (
        float(prev_bar["Open"]),
        float(prev_bar["High"]),
        float(prev_bar["Low"]),
        float(prev_bar["Close"]),
    )


@st.cache_data(ttl=240)
def fetch_index_context(interval):
    summary = []
    period_i = get_period_for_interval(interval)
    for name, ticker in INDICES.items():
        try:
            df_d = yf.download(ticker, period="5d", interval="1d", progress=False)
            df_i = yf.download(ticker, period=period_i, interval=interval, progress=False)
            if isinstance(df_d.columns, pd.MultiIndex):
                df_d.columns = df_d.columns.get_level_values(0)
            if isinstance(df_i.columns, pd.MultiIndex):
                df_i.columns = df_i.columns.get_level_values(0)
            if len(df_d) >= 2 and not df_i.empty:
                _, pdh, pdl, pdc = get_prev_day_ohlc(df_d)
                ltp = float(df_i["Close"].iloc[-1])
                chg_pct = ((ltp - pdc) / pdc) * 100
                bias = "BULLISH (Above PDH)" if ltp > pdh else ("BEARISH (Below PDL)" if ltp < pdl else "RANGE (Inside PDH-PDL)")
                summary.append({
                    "Index": name, "Ticker": ticker, "LTP": round(ltp, 2),
                    "Change %": round(chg_pct, 2), "PDH": round(pdh, 2),
                    "PDL": round(pdl, 2), "Bias": bias
                })
        except Exception:
            continue
    return pd.DataFrame(summary)


def detect_invalidation_status(today_df, ltp, vwap, pdh, pdl, orb_high, orb_low, day_chg_pct, atr_pct):
    day_high = float(today_df["High"].max())
    day_low = float(today_df["Low"].min())
    day_range_pct = ((day_high - day_low) / max(day_low, 1)) * 100
    atr_used_pct = (day_range_pct / max(atr_pct, 0.1)) * 100

    if day_chg_pct >= 0:
        if day_high > pdh and ltp < pdh and ltp < vwap:
            return "⚠️ BULL TRAP: Failed PDH + Lost VWAP", True
        if day_high > orb_high and ltp < orb_high and ltp < vwap:
            return "⚠️ INVALIDATED: Failed ORB + Below VWAP", True
        if ltp < vwap:
            return "⚠️ CAUTION: Below VWAP (Wait for Reclaim)", True
        if atr_used_pct >= 92:
            return f"⚠️ ATR EXHAUSTED ({round(atr_used_pct)}% Range Used)", True
        return "✅ CLEAN: Holding Above VWAP", False
    else:
        if day_low < pdl and ltp > pdl and ltp > vwap:
            return "⚠️ BEAR TRAP: Failed PDL + Reclaimed VWAP", True
        if day_low < orb_low and ltp > orb_low and ltp > vwap:
            return "⚠️ INVALIDATED: Failed ORB + Above VWAP", True
        if ltp > vwap:
            return "⚠️ CAUTION: Above VWAP (Short Squeeze Risk)", True
        if atr_used_pct >= 92:
            return f"⚠️ ATR EXHAUSTED ({round(atr_used_pct)}% Range Used)", True
        return "✅ CLEAN: Holding Below VWAP", False


@st.cache_data(ttl=240)
def scan_institutional_engine(tickers, interval, fast_ema, med_ema, slow_ema, lt_sma, max_risk_rs=1000.0):
    rows = []
    period_i = get_period_for_interval(interval)
    orb_bars = get_orb_bars_count(interval)
    def _chunked_yf_download(t_list, per, itv, chunk_size=50):
        import time as py_time
        frames = []
        for idx in range(0, len(t_list), chunk_size):
            batch = t_list[idx : idx + chunk_size]
            try:
                part = yf.download(
                    batch,
                    period=per,
                    interval=itv,
                    group_by="ticker",
                    progress=False,
                    threads=True,
                )
                if part is not None and not part.empty:
                    frames.append(part)
            except Exception:
                pass
            py_time.sleep(0.35)
        return pd.concat(frames, axis=1) if frames else pd.DataFrame()

    data_d = _chunked_yf_download(tickers, "1y", "1d")
    data_i = _chunked_yf_download(tickers, period_i, interval)

    for ticker in tickers:
        try:
            df_d = data_d[ticker].dropna(how="all") if len(tickers) > 1 else data_d
            df_i = data_i[ticker].dropna(how="all") if len(tickers) > 1 else data_i
            if len(df_d) < 60 or df_i.empty:
                continue

            close_d = df_d["Close"]
            high_d = df_d["High"]
            low_d = df_d["Low"]

            _, pdh, pdl, pdc = get_prev_day_ohlc(df_d)

            tr = pd.concat([
                high_d - low_d,
                (high_d - close_d.shift()).abs(),
                (low_d - close_d.shift()).abs()
            ], axis=1).max(axis=1)
            atr_14 = float(tr.rolling(14).mean().iloc[-1])
            atr_pct = (atr_14 / max(pdc, 1)) * 100

            d_med_ema = float(close_d.ewm(span=med_ema, adjust=False).mean().iloc[-1])
            d_slow_ema = float(close_d.ewm(span=slow_ema, adjust=False).mean().iloc[-1])
            d_lt_sma = float(close_d.rolling(lt_sma).mean().iloc[-1]) if len(close_d) >= lt_sma else float(close_d.rolling(100).mean().iloc[-1])
            rsi_14 = float(compute_rsi(close_d, 14).iloc[-1])
            adx_14 = round(float(compute_adx(high_d, low_d, close_d, 14).iloc[-1]), 1)
            if pd.isna(adx_14):
                adx_14 = 0.0

            daily_ranges = (high_d - low_d).iloc[-8:-1]
            yest_range = float(daily_ranges.iloc[-1])
            is_nr7 = bool(yest_range <= float(daily_ranges.min()) * 1.02)

            bb_mid = close_d.rolling(20).mean().iloc[-1]
            bb_std = close_d.rolling(20).std().iloc[-1]
            bb_upper = float(bb_mid + 2 * bb_std)
            bb_lower = float(bb_mid - 2 * bb_std)
            kc_upper = float(d_med_ema + 1.5 * atr_14)
            kc_lower = float(d_med_ema - 1.5 * atr_14)
            is_ttm_squeeze = bool((bb_upper < kc_upper) and (bb_lower > kc_lower))

            high_10d = float(high_d.iloc[-11:-1].max())
            low_10d = float(low_d.iloc[-11:-1].min())
            high_52w = float(high_d.max())

            avg_vol_20d = float(df_d["Volume"].iloc[-21:-1].mean())
            today_d_vol = float(df_d["Volume"].iloc[-1])
            daily_vol_ratio = round(today_d_vol / avg_vol_20d, 2) if avg_vol_20d > 0 else 1.0

            ret_1m = ((float(close_d.iloc[-1]) - float(close_d.iloc[-22])) / float(close_d.iloc[-22])) * 100
            ret_6m = ((float(close_d.iloc[-1]) - float(close_d.iloc[-126])) / float(close_d.iloc[-126])) * 100 if len(close_d) >= 126 else ret_1m

            latest_date = df_i.index[-1].date()
            today_df = df_i[df_i.index.date == latest_date].copy()
            if len(today_df) < max(orb_bars, 2):
                continue
            ltp = float(today_df["Close"].iloc[-1])
            day_chg_pct = ((ltp - pdc) / pdc) * 100
            last_high = float(today_df["High"].iloc[-1])
            last_low = float(today_df["Low"].iloc[-1])
            clv = round(float(compute_clv(last_high, last_low, ltp)), 2)

            tp = (today_df["High"] + today_df["Low"] + today_df["Close"]) / 3
            cum_vol = today_df["Volume"].cumsum()
            if float(cum_vol.iloc[-1]) == 0:
                continue
            vwap = float((tp * today_df["Volume"]).cumsum().iloc[-1] / cum_vol.iloc[-1])

            # --- Institutional BTST / STBT & Next-Day Watchlist Classifier ---
            d_clv = round(float(compute_clv(float(high_d.iloc[-1]), float(low_d.iloc[-1]), ltp)), 2)
            if (
                ltp > vwap
                and ltp > d_med_ema
                and adx_14 >= 22.0
                and d_clv >= 0.60
                and daily_vol_ratio >= 1.25
                and 1.0 <= day_chg_pct <= 7.0
            ):
                tmrw_sig = f"BTST LONG (D-CLV +{d_clv} | Vol {daily_vol_ratio}x)"
            elif (
                ltp < vwap
                and ltp < d_med_ema
                and adx_14 >= 22.0
                and d_clv <= -0.60
                and daily_vol_ratio >= 1.25
                and -7.0 <= day_chg_pct <= -1.0
            ):
                tmrw_sig = f"STBT SHORT (D-CLV {d_clv} | Vol {daily_vol_ratio}x)"
            elif (is_nr7 or is_ttm_squeeze) and adx_14 >= 20.0 and abs(d_clv) >= 0.45:
                side_lbl = "LONG" if d_clv >= 0 else "SHORT"
                tmrw_sig = f"NEXT-DAY COIL {side_lbl} (NR7/Squeeze | D-CLV {d_clv:+.2f})"
            else:
                tmrw_sig = "NONE"

            i_fast_ema = float(today_df["Close"].ewm(span=fast_ema, adjust=False).mean().iloc[-1])
            i_med_ema = float(today_df["Close"].ewm(span=med_ema, adjust=False).mean().iloc[-1])

            orb_high = float(today_df["High"].iloc[:orb_bars].max())
            orb_low = float(today_df["Low"].iloc[:orb_bars].min())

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
            avg_bar_vol = float(recent_vols.mean()) if len(recent_vols) >= 3 else 0
            last_bar_vol = float(today_df["Volume"].iloc[-1])
            vol_spike = round(last_bar_vol / avg_bar_vol, 2) if avg_bar_vol > 0 else 1.0

            recent_6 = today_df.iloc[-6:]
            coil_range_pct = ((float(recent_6["High"].max()) - float(recent_6["Low"].min())) / max(ltp, 1)) * 100
            is_intraday_coil = bool(len(today_df) >= 6 and coil_range_pct <= 0.65)
            squeeze_score = 0
            squeeze_reasons = []
            if is_ttm_squeeze:
                squeeze_score += 35
                squeeze_reasons.append("BB-KC Squeeze")
            if is_nr7:
                squeeze_score += 25
                squeeze_reasons.append("NR7 Coil")
            if is_intraday_coil:
                squeeze_score += 20
                squeeze_reasons.append(f"Tight {interval} Coil ({coil_range_pct:.2f}%)")
            if abs(ltp - pdh) / max(pdh, 1) <= 0.008 or abs(ltp - pdl) / max(pdl, 1) <= 0.008:
                squeeze_score += 20
                squeeze_reasons.append("At PDH/PDL Trigger")

            if squeeze_score >= 45:
                if ltp >= vwap and ltp >= d_med_ema:
                    pre_breakout_bias = f"COILED BULLISH ({' + '.join(squeeze_reasons)})"
                elif ltp < vwap and ltp < d_med_ema:
                    pre_breakout_bias = f"COILED BEARISH ({' + '.join(squeeze_reasons)})"
                else:
                    pre_breakout_bias = f"COILED EITHER-SIDE ({' + '.join(squeeze_reasons)})"
            else:
                pre_breakout_bias = "NONE"

            sym = ticker.replace(".NS", "")
            sector = SECTOR_MAP.get(sym, "Other F&O")
            dist_52w_high = round(((ltp - high_52w) / high_52w) * 100, 2)

            inv_status, is_inv = detect_invalidation_status(
                today_df, ltp, vwap, pdh, pdl, orb_high, orb_low, day_chg_pct, atr_pct
            )

            if day_chg_pct >= 0:
                if ltp > pdh and ltp > vwap and ltp > orb_high and adx_14 >= 20.0 and clv >= 0.25:
                    intra_setup = "A+ LONG (PDH+ORB+VWAP)"
                    sl_level = max(pdh, vwap) * 0.997
                elif ltp > vwap and ltp > i_fast_ema and adx_14 >= 18.0 and clv >= 0.0:
                    intra_setup = f"TREND LONG (>VWAP & EMA{fast_ema})"
                    sl_level = vwap * 0.996
                else:
                    intra_setup = "WATCH LONG"
                    sl_level = vwap * 0.996
            else:
                if ltp < pdl and ltp < vwap and ltp < orb_low and adx_14 >= 20.0 and clv <= -0.25:
                    intra_setup = "A+ SHORT (PDL+ORB+VWAP)"
                    sl_level = min(pdl, vwap) * 1.003
                elif ltp < vwap and ltp < i_fast_ema and adx_14 >= 18.0 and clv <= 0.0:
                    intra_setup = f"TREND SHORT (<VWAP & EMA{fast_ema})"
                    sl_level = vwap * 1.004
                else:
                    intra_setup = "WATCH SHORT"
                    sl_level = vwap * 1.004

            if vol_spike >= 2.0 and ltp > vwap and ltp > i_fast_ema and clv >= 0.30:
                scalp_sig = f"SCALP BUY ({interval} Spike + >EMA{fast_ema})"
            elif vol_spike >= 2.0 and ltp < vwap and ltp < i_fast_ema and clv <= -0.30:
                scalp_sig = f"SCALP SELL ({interval} Spike + <EMA{fast_ema})"
            else:
                scalp_sig = "NONE"


            if ltp > d_med_ema > d_slow_ema and 52 <= rsi_14 <= 74 and (ltp >= high_10d * 0.995 or daily_vol_ratio >= 1.3):
                swing_sig = f"SWING BUY (10d Breakout + EMA{med_ema}>{slow_ema})"
            elif ltp < d_med_ema < d_slow_ema and 26 <= rsi_14 <= 48 and (ltp <= low_10d * 1.005 or daily_vol_ratio >= 1.3):
                swing_sig = f"SWING SHORT (10d Breakdown + EMA{med_ema}<{slow_ema})"
            else:
                swing_sig = "NONE"

            if ltp > d_slow_ema > d_lt_sma and dist_52w_high >= -6.0 and ret_1m >= 4.0:
                short_term_sig = f"POSITIONAL BUY (>EMA{slow_ema} & SMA{lt_sma})"
            elif ltp < d_slow_ema < d_lt_sma and ret_1m <= -5.0:
                short_term_sig = f"POSITIONAL SHORT (<EMA{slow_ema} & SMA{lt_sma})"
            else:
                short_term_sig = "NONE"

            dist_lt_sma = ((ltp - d_lt_sma) / max(d_lt_sma, 1)) * 100
            if ltp > d_lt_sma and d_slow_ema > d_lt_sma and 0 <= dist_lt_sma <= 15.0 and ret_6m > 5.0:
                long_term_sig = f"ACCUMULATE (Above SMA{lt_sma})"
            elif ltp > d_lt_sma and ret_6m > 15.0:
                long_term_sig = "CORE HOLD / BUY ON DIPS"
            else:
                long_term_sig = "NONE"

            # --- 1. Asymmetric Strategy Archetype Tagging ---
            asym_strategies = []
            if squeeze_score >= 55 and adx_14 >= 18.0 and abs(clv) >= 0.25:
                asym_strategies.append("1. Volatility Coil")
            if (
                ("TREND LONG" in intra_setup or "TREND SHORT" in intra_setup)
                and adx_14 >= 25.0
                and abs(clv) >= 0.25
            ):
                asym_strategies.append("2. Strong Trend Pullback")
            if (
                "SWING" in swing_sig
                and dist_52w_high >= -5.0
                and daily_vol_ratio >= 1.3
                and adx_14 >= 22.0
            ):
                asym_strategies.append("3. RS Leader Breakout")
            asym_tag = " + ".join(asym_strategies) if asym_strategies else "Standard"

            # --- 2. Automatic Risk-to-Reward & Position Sizing ---
            if "COILED" in pre_breakout_bias or "WATCH" in intra_setup or tmrw_sig != "NONE":
                if day_chg_pct >= 0:
                    entry_price = round(max(ltp, pdh, orb_high), 2)
                    sl_level = round(min(sl_level, entry_price - (0.75 * atr_14)), 2)
                else:
                    entry_price = round(min(ltp, pdl, orb_low), 2)
                    sl_level = round(max(sl_level, entry_price + (0.75 * atr_14)), 2)
            else:
                entry_price = round(ltp, 2)
                if day_chg_pct >= 0 and sl_level >= entry_price:
                    sl_level = round(entry_price - (0.75 * atr_14), 2)
                elif day_chg_pct < 0 and sl_level <= entry_price:
                    sl_level = round(entry_price + (0.75 * atr_14), 2)

            risk_per_share = abs(entry_price - sl_level)
            if risk_per_share < (entry_price * 0.002):
                risk_per_share = round(entry_price * 0.003, 2)
                sl_level = (
                    (entry_price - risk_per_share)
                    if day_chg_pct >= 0
                    else (entry_price + risk_per_share)
                )

            rr_mult = 3.0 if "1. Volatility Coil" in asym_tag else 2.5
            target_price = (
                (entry_price + (risk_per_share * rr_mult))
                if day_chg_pct >= 0
                else (entry_price - (risk_per_share * rr_mult))
            )
            suggested_qty = max(1, int(max_risk_rs // risk_per_share))
            if ltp >= high_52w * 0.998 and day_chg_pct > 0:
                entry_price = round(max(ltp, high_52w), 2)
                sl_level = round(max(vwap, entry_price - (1.0 * atr_14)), 2)
                risk_per_share = max(abs(entry_price - sl_level), round(entry_price * 0.004, 2))
                rr_mult = 3.0
                target_price = round(entry_price + (risk_per_share * rr_mult), 2)
                suggested_qty = max(1, int(max_risk_rs // risk_per_share))

            rows.append({
                "Symbol": sym, "Sector": sector, "Ticker": ticker,
                "LTP": round(ltp, 2), "Day Chg %": round(day_chg_pct, 2),
                "RVOL": rvol, "Bar Spike": vol_spike, "ATR %": round(atr_pct, 2),
                "ATR Rs": round(atr_14, 2), "VWAP": round(vwap, 2),
                "PDH": round(pdh, 2), "PDL": round(pdl, 2),
                "ORB High": round(orb_high, 2), "ORB Low": round(orb_low, 2),
                "Suggested SL": round(sl_level, 2),
                "Invalidation Status": inv_status, "Is_Invalidated": is_inv,
                f"Intraday EMA{fast_ema}": round(i_fast_ema, 2),
                f"Intraday EMA{med_ema}": round(i_med_ema, 2),
                f"Daily EMA{med_ema}": round(d_med_ema, 2),
                f"Daily EMA{slow_ema}": round(d_slow_ema, 2),
                f"Daily SMA{lt_sma}": round(d_lt_sma, 2),
                "RSI (14)": round(rsi_14, 1), "52W High": round(high_52w, 2),
                "Dist 52W %": dist_52w_high, "1M Ret %": round(ret_1m, 2), "6M Ret %": round(ret_6m, 2),
                "Daily Vol Ratio": daily_vol_ratio,
                "Squeeze Score": squeeze_score, "Pre-Breakout Signal": pre_breakout_bias,
                "Intra Setup": intra_setup, "Scalp Signal": scalp_sig,
                "Swing Signal": swing_sig, "Short-Term Signal": short_term_sig,
                "Long-Term Signal": long_term_sig,
                "ADX (14)": adx_14,
                "CLV": clv,
                "Daily CLV": d_clv,
                "Tomorrow Setup": tmrw_sig,
                "Asym Strategy": asym_tag,
                "Entry Price": entry_price,
                "Stop Loss": round(sl_level, 2),
                "Target Price": round(target_price, 2),
                "R:R": f"1:{rr_mult:.1f}",                
                "Qty (Shares)": suggested_qty,
            })
        except Exception:
            continue
    return pd.DataFrame(rows)

def compute_bottom_up_breadth(full_df):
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
        (grouped["Avg_Chg_Pct"] > 0.4) & (grouped["Above_VWAP"] > grouped["Stocks"] / 2),
        "ACCUMULATION (Long Sector)",
        np.where(
            (grouped["Avg_Chg_Pct"] < -0.4) & (grouped["Above_VWAP"] < grouped["Stocks"] / 2),
            "DISTRIBUTION (Short Sector)",
            "MIXED / ROTATION"
        )
    )
    
    return grouped.sort_values(by="Avg_Chg_Pct", ascending=False).reset_index(drop=True)

def evaluate_active_position(pos, row, fast_ema):
    ltp = float(row["LTP"])
    vwap = float(row["VWAP"])
    ema_f = float(row[f"Intraday EMA{fast_ema}"])
    ema50 = float(row.get("Daily EMA50", vwap))
    sma200 = float(row.get("Daily SMA200", ema50))
    atr_rs = float(row["ATR Rs"])
    rvol = float(row["RVOL"])

    entry = float(pos["entry"])
    init_sl = float(pos["sl"])
    target = float(pos["target"])
    qty = int(pos["qty"])
    side = pos["side"]
    horizon = pos.get("horizon", "Intraday")

    if side in ("PENDING LONG", "PENDING SHORT"):
        is_p_long = (side == "PENDING LONG")
        ref_ltp = float(pos.get("ref_ltp", ltp))
        wait_for_up = (entry >= ref_ltp)
        dist_pct = round((abs(entry - ltp) / max(ltp, 1)) * 100, 2)
        triggered = (ltp >= entry) if wait_for_up else (ltp <= entry)

        if triggered:
            action = f"🚀 ENTRY TRIGGERED ({side}): LTP ₹{ltp} reached Planned Entry ₹{entry} — Execute Trade!"
        elif dist_pct <= 0.50:
            action = f"🔔 ABOUT TO TRIGGER ({dist_pct}% away): Approaching Planned Entry ₹{entry} — Keep Order Ready"
        elif (is_p_long and ltp <= init_sl) or ((not is_p_long) and ltp >= init_sl):
            action = f"❌ SETUP INVALIDATED BEFORE ENTRY: Breached SL ₹{init_sl} — Cancel Watch"
        else:
            dir_word = "rise to" if wait_for_up else "drop to"
            action = f"👀 WATCHING ({dist_pct}% away — waiting for price to {dir_word} ₹{entry})"

        return {
            "Symbol": pos["symbol"], "Side": side, "Qty": qty,
            "Entry": entry, "LTP": ltp, "Live P&L (₹)": 0.0, "P&L %": 0.0,
            "R-Multiple": "PENDING", "Init SL": init_sl,
            "Smart Trailing SL": init_sl, "Orig Target": target,
            "Revised Target": target, "Guardian Verdict": action
        }

    if side == "LONG":
        pnl_rs = round((ltp - entry) * qty, 2)
        pnl_pct = round(((ltp - entry) / entry) * 100, 2)
        init_risk = max(entry - init_sl, entry * 0.003)
        r_multiple = round((ltp - entry) / init_risk, 2)
        dist_sl_pct = round(((ltp - init_sl) / max(ltp, 1)) * 100, 2)
        dist_tgt_pct = round(((target - ltp) / max(ltp, 1)) * 100, 2)

        if horizon == "Short-Term (2-8W)":
            suggested_sl = round(max(init_sl, ema50), 2)
        elif horizon == "Long-Term (6M-3Y)":
            suggested_sl = round(max(init_sl, sma200 * 0.98), 2)
        elif horizon == "Swing (3-15D)":
            suggested_sl = round(max(init_sl, entry if r_multiple >= 1.0 else init_sl, ltp - 1.5 * atr_rs), 2)
        elif r_multiple >= 1.5:
            suggested_sl = round(max(init_sl, entry + 0.5 * init_risk, min(vwap, ema_f) * 0.998), 2)
        elif r_multiple >= 0.8:
            suggested_sl = round(max(init_sl, entry, vwap * 0.997), 2)
        else:
            suggested_sl = round(max(init_sl, vwap * 0.996), 2)

        revised_target = round(max(target, ltp + 0.75 * atr_rs), 2) if r_multiple >= 1.0 else target

        if ltp <= init_sl:
            action = f"🚨 EXIT NOW: Hard SL ₹{init_sl} Hit — Cut Loss Immediately"
        elif 0 < dist_sl_pct <= 0.35:
            action = f"⚠️ NEAR STOP-LOSS ({dist_sl_pct}% away from ₹{init_sl}): Unfavourable Move — Prepare Exit"
        elif r_multiple >= 0.8 and ltp < suggested_sl and horizon in ("Scalping", "Intraday", "Swing (3-15D)"):
            action = f"🛡️ EXIT NOW (PROFIT SAVE): Trailing SL ₹{suggested_sl} Breached"
        elif ltp < vwap and ltp < ema_f and pnl_rs < 0:
            action = f"⚠️ UNFAVOURABLE MOVE: Lost VWAP (₹{vwap}) & EMA{fast_ema} — Tighten SL to ₹{init_sl}"
        elif ltp >= target:
            action = f"🚀 TARGET HIT: Book 60–70%, Trail SL to ₹{suggested_sl} & Revise Target to ₹{revised_target}"
        elif 0 < dist_tgt_pct <= 0.40:
            action = f"🎯 NEAR TARGET ({dist_tgt_pct}% away from ₹{target}): Trail SL to ₹{suggested_sl}"
        elif r_multiple >= 1.0:
            action = f"✅ IN PROFIT (+{r_multiple}R): Trail SL to ₹{suggested_sl} | Next Target ₹{revised_target}"
        else:
            action = f"⏳ HOLD: Above VWAP (₹{vwap}) | Trail SL ₹{suggested_sl}"
    else:
        pnl_rs = round((entry - ltp) * qty, 2)
        pnl_pct = round(((entry - ltp) / entry) * 100, 2)
        init_risk = max(init_sl - entry, entry * 0.003)
        r_multiple = round((entry - ltp) / init_risk, 2)
        dist_sl_pct = round(((init_sl - ltp) / max(ltp, 1)) * 100, 2)
        dist_tgt_pct = round(((ltp - target) / max(ltp, 1)) * 100, 2)

        if r_multiple >= 1.5:
            suggested_sl = round(min(init_sl, entry - 0.5 * init_risk, max(vwap, ema_f) * 1.002), 2)
        elif r_multiple >= 0.8:
            suggested_sl = round(min(init_sl, entry, vwap * 1.003), 2)
        else:
            suggested_sl = round(min(init_sl, vwap * 1.004), 2)

        revised_target = round(min(target, ltp - 0.75 * atr_rs), 2) if r_multiple >= 1.0 else target

        if ltp >= init_sl:
            action = f"🚨 EXIT NOW: Hard SL ₹{init_sl} Hit — Cover Short Immediately"
        elif 0 < dist_sl_pct <= 0.35:
            action = f"⚠️ NEAR STOP-LOSS ({dist_sl_pct}% away from ₹{init_sl}): Unfavourable Move — Prepare Cover"
        elif r_multiple >= 0.8 and ltp > suggested_sl:
            action = f"🛡️ EXIT NOW (PROFIT SAVE): Trailing SL ₹{suggested_sl} Breached"
        elif ltp > vwap and ltp > ema_f and pnl_rs < 0:
            action = f"⚠️ UNFAVOURABLE MOVE: Reclaimed VWAP (₹{vwap}) & EMA{fast_ema} — Tighten SL to ₹{init_sl}"
        elif ltp <= target:
            action = f"🚀 TARGET HIT: Book 60–70%, Trail SL to ₹{suggested_sl} & Revise Target to ₹{revised_target}"
        elif 0 < dist_tgt_pct <= 0.40:
            action = f"🎯 NEAR TARGET ({dist_tgt_pct}% away from ₹{target}): Trail SL to ₹{suggested_sl}"
        elif r_multiple >= 1.0:
            action = f"✅ IN PROFIT (+{r_multiple}R): Trail SL to ₹{suggested_sl} | Next Target ₹{revised_target}"
        else:
            action = f"⏳ HOLD SHORT: Below VWAP (₹{vwap}) | Trail SL ₹{suggested_sl}"

    return {
        "Symbol": pos["symbol"], "Side": side, "Qty": qty,
        "Entry": entry, "LTP": ltp, "Live P&L (₹)": pnl_rs, "P&L %": pnl_pct,
        "R-Multiple": f"{r_multiple}R", "Init SL": init_sl,
        "Smart Trailing SL": suggested_sl, "Orig Target": target,
        "Revised Target": revised_target, "Guardian Verdict": action
    }

def add_chart_indicators(df, show_bb=True, show_st=True):
    if show_bb:
        mid = df["Close"].rolling(20).mean()
        std = df["Close"].rolling(20).std()
        df["BB_UPPER"] = mid + 2 * std
        df["BB_LOWER"] = mid - 2 * std

    if show_st:
        hl2 = (df["High"] + df["Low"]) / 2
        tr = pd.concat([
            df["High"] - df["Low"],
            (df["High"] - df["Close"].shift()).abs(),
            (df["Low"] - df["Close"].shift()).abs()
        ], axis=1).max(axis=1)
        atr = tr.rolling(10).mean()
        upper = hl2 + 3 * atr
        lower = hl2 - 3 * atr
        st_line = [np.nan] * len(df)
        trend = 1
        for i in range(1, len(df)):
            if pd.isna(atr.iloc[i]):
                continue
            if df["Close"].iloc[i] > upper.iloc[i - 1]:
                trend = 1
            elif df["Close"].iloc[i] < lower.iloc[i - 1]:
                trend = -1
            st_line[i] = lower.iloc[i] if trend == 1 else upper.iloc[i]
        df["SUPERTREND"] = st_line

    df["RSI14"] = compute_rsi(df["Close"], 14)
    return df

@st.cache_data(ttl=300)
def compute_liquidity_and_swings(ticker, d_swing=10, w_swing=20, m_swing=63):
    df_1y = yf.download(ticker, period="max", interval="1d", progress=False)
    if isinstance(df_1y.columns, pd.MultiIndex):
        df_1y.columns = df_1y.columns.get_level_values(0)
    if len(df_1y) < 30:
        return None

    w52_high = round(float(df_1y["High"].iloc[-min(252, len(df_1y)) :].max()), 2)
    w52_low = round(float(df_1y["Low"].iloc[-min(252, len(df_1y)) :].min()), 2)
    ath = round(float(df_1y["High"].max()), 2)
    atl = round(float(df_1y["Low"].min()), 2)

    pdo, pdh, pdl, pdc = get_prev_day_ohlc(df_1y)
    ohlc = {
        "PDO": round(pdo, 2),
        "PDH": round(pdh, 2),
        "PDL": round(pdl, 2),
        "PDC": round(pdc, 2),
    }

    hist = df_1y.iloc[:-1]
    d_len = min(int(d_swing), len(hist))
    w_len = min(int(w_swing), len(hist))
    m_len = min(int(m_swing), len(hist))

    swings = {
        "D_SH": round(float(hist["High"].iloc[-d_len:].max()), 2),
        "D_SL": round(float(hist["Low"].iloc[-d_len:].min()), 2),
        "W_SH": round(float(hist["High"].iloc[-w_len:].max()), 2),
        "W_SL": round(float(hist["Low"].iloc[-w_len:].min()), 2),
        "M_SH": round(float(hist["High"].iloc[-m_len:].max()), 2),
        "M_SL": round(float(hist["Low"].iloc[-m_len:].min()), 2),
    }

    # --- Dual Institutional Liquidity Zones (Supply Above LTP & Demand Below LTP) ---
    curr_close = float(df_1y["Close"].iloc[-1])
    recent_90 = hist.iloc[-min(90, len(hist)) :].copy()
    recent_90["TP"] = (recent_90["High"] + recent_90["Low"] + recent_90["Close"]) / 3.0

    above_df = recent_90[recent_90["High"] >= curr_close]
    if not above_df.empty:
        sup_idx = above_df["Volume"].idxmax()
        sup_poc = round(float(above_df.loc[sup_idx, "TP"]), 2)
        sup_hi = round(float(above_df.loc[sup_idx, "High"]), 2)
        sup_lo = round(float(above_df.loc[sup_idx, "Low"]), 2)
    else:
        sup_poc = swings["W_SH"]
        sup_hi = swings["M_SH"]
        sup_lo = swings["D_SH"]

    below_df = recent_90[recent_90["Low"] <= curr_close]
    if not below_df.empty:
        dem_idx = below_df["Volume"].idxmax()
        dem_poc = round(float(below_df.loc[dem_idx, "TP"]), 2)
        dem_hi = round(float(below_df.loc[dem_idx, "High"]), 2)
        dem_lo = round(float(below_df.loc[dem_idx, "Low"]), 2)
    else:
        dem_poc = swings["W_SL"]
        dem_hi = swings["D_SL"]
        dem_lo = swings["M_SL"]

    # --- Short-Term (20D) & Long-Term (200D SMA / 63D) Support & Resistance ---
    ema20_val = round(float(df_1y["Close"].ewm(span=20, adjust=False).mean().iloc[-1]), 2)
    ema50_val = round(float(df_1y["Close"].ewm(span=50, adjust=False).mean().iloc[-1]), 2)
    sma200_val = round(float(df_1y["Close"].rolling(min(200, len(df_1y))).mean().iloc[-1]), 2)

    return {
        "ohlc": ohlc,
        "swings": swings,
        "extremes": {"W52_H": w52_high, "W52_L": w52_low, "ATH": ath, "ATL": atl},
        "supply_zone": {"poc": sup_poc, "hi": sup_hi, "lo": sup_lo},
        "demand_zone": {"poc": dem_poc, "hi": dem_hi, "lo": dem_lo},
        "sr_levels": {
            "ST_RES": swings["W_SH"],
            "ST_SUP": swings["W_SL"],
            "LT_RES": swings["M_SH"],
            "LT_SUP": swings["M_SL"],
            "EMA20": ema20_val,
            "EMA50": ema50_val,
            "SMA200": sma200_val,
        },
        "poc": dem_poc,
        "liq_high": sup_hi,
        "liq_low": dem_lo,
    }
@st.fragment
def plot_custom_chart(ticker, label_name, timeframe_mode, interval, fast_ema, med_ema, slow_ema, lt_sma, row_meta=None, pos_overlay=None):
    from plotly.subplots import make_subplots

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    show_bb = c1.checkbox("Bollinger (20,2)", value=True, key=f"bb_{label_name}_{timeframe_mode}")
    show_st = c2.checkbox("Supertrend", value=True, key=f"st_{label_name}_{timeframe_mode}")
    show_rsi = c3.checkbox("RSI (14)", value=True, key=f"rsi_{label_name}_{timeframe_mode}")
    show_ohlc = c4.checkbox("Prev Day OHLC", value=True, key=f"ohlc_{label_name}_{timeframe_mode}")
    show_liq = c5.checkbox("Liquidity & Swings", value=True, key=f"liq_{label_name}_{timeframe_mode}")
    level_horizon = c6.selectbox("Action Levels", ["Screener Aligned", "Intraday", "Scalping", "Swing (3-15D)", "Short-Term (2-8W)", "Long-Term (6M-3Y)"], key=f"lvl_{label_name}_{timeframe_mode}")

    z1, z2, z3, z4 = st.columns(4)
    zoom_window = z1.selectbox(
        "Zoom Time Window",
        ["Full Session / Range", "Last 1 Hr", "Last 2 Hrs", "Last 4 Hrs"] if timeframe_mode == "Intraday (Custom Tick)" else ["Last 6 Months (130D)", "Last 1 Month (22D)", "Last 3 Months (65D)", "Full 1 Year (250D)"],
        key=f"zoom_{label_name}_{timeframe_mode}"
    )
    is_intra_mode = timeframe_mode == "Intraday (Custom Tick)"
    unit_lbl = "Candles" if is_intra_mode else "Days"
    unit_short = "c" if is_intra_mode else "D"

    d_swing = z2.number_input(
        f"Short Swing ({unit_lbl})",
        min_value=1,
        max_value=10,
        value=5 if is_intra_mode else 5,
        step=1,
        key=f"dsw_{label_name}_{timeframe_mode}",
    )
    w_swing = z3.number_input(
        f"Med Swing ({unit_lbl})",
        min_value=5,
        max_value=30,
        value=15 if is_intra_mode else 20,
        step=1,
        key=f"wsw_{label_name}_{timeframe_mode}",
    )
    m_swing = z4.number_input(
        f"Long Swing ({unit_lbl})",
        min_value=10,
        max_value=250,
        value=45 if is_intra_mode else 63,
        step=5,
        key=f"msw_{label_name}_{timeframe_mode}",
    )
    layer_choices = [
        "🎯 Buy/Sell/SL/TGT",
        "📊 Supply/Demand Liq",
        "📐 ST & LT S/R",
        "⛰️ Custom Swings",
        "🏆 52W & ATH/ATL",
    ]
    selected_layers = st.pills(
        "Plot Overlays on Chart (Click to Add/Remove):",
        options=layer_choices,
        default=["🎯 Buy/Sell/SL/TGT", "📊 Supply/Demand Liq", "📐 ST & LT S/R"],
        selection_mode="multi",
        key=f"layers_{label_name}_{timeframe_mode}",
    ) or list()
    scale_to_candles_only = st.checkbox(
        "🕯️ Crisp Candle Zoom (Fit Y-Axis Strictly to Candles — Ignore Far SL/TGT/Macro)",
        value=False,
        key=f"fit_c_{label_name}_{timeframe_mode}",
    )

    if timeframe_mode == "Intraday (Custom Tick)":
        df = yf.download(ticker, period=get_period_for_interval(interval), interval=interval, progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = add_chart_indicators(df, show_bb, show_st)
        plot_df = df[df.index.date == df.index[-1].date()].copy()
        if len(plot_df) < 5:
            plot_df = df.iloc[-60:].copy()
        tp = (plot_df["High"] + plot_df["Low"] + plot_df["Close"]) / 3
        cum_v = plot_df["Volume"].cumsum()
        has_vwap = float(cum_v.iloc[-1]) > 0
        if has_vwap:
            plot_df["VWAP"] = (tp * plot_df["Volume"]).cumsum() / cum_v
        plot_df["EMA_A"] = plot_df["Close"].ewm(span=fast_ema, adjust=False).mean()
        plot_df["EMA_B"] = plot_df["Close"].ewm(span=med_ema, adjust=False).mean()
        name_a, name_b = f"EMA {fast_ema}", f"EMA {med_ema}"

        mins_per_bar = {"1m": 1, "2m": 2, "5m": 5, "15m": 15, "30m": 30, "60m": 60}.get(interval, 5)
        if zoom_window == "Last 1 Hr":
            plot_df = plot_df.iloc[-max(int(60 / mins_per_bar), 3):]
        elif zoom_window == "Last 2 Hrs":
            plot_df = plot_df.iloc[-max(int(120 / mins_per_bar), 4):]
        elif zoom_window == "Last 4 Hrs":
            plot_df = plot_df.iloc[-max(int(240 / mins_per_bar), 6):]
    else:
        df = yf.download(ticker, period="1y", interval="1d", progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = add_chart_indicators(df, show_bb, show_st)
        df["EMA_A"] = df["Close"].ewm(span=med_ema, adjust=False).mean()
        df["EMA_B"] = df["Close"].ewm(span=slow_ema, adjust=False).mean()
        has_vwap = False
        name_a, name_b = f"EMA {med_ema}", f"EMA {slow_ema}"

        if zoom_window == "Last 1 Month (22D)":
            plot_df = df.iloc[-22:].copy()
        elif zoom_window == "Last 3 Months (65D)":
            plot_df = df.iloc[-65:].copy()
        elif zoom_window == "Full 1 Year (250D)":
            plot_df = df.iloc[-250:].copy()
        else:
            plot_df = df.iloc[-130:].copy()
    struct_data = compute_liquidity_and_swings(ticker, int(d_swing), int(w_swing), int(m_swing))
    if is_intra_mode and struct_data and len(df) >= 2:
        hist_i = df.iloc[:-1] if len(df) > 2 else df
        c1_n = min(int(d_swing), len(hist_i))
        c2_n = min(int(w_swing), len(hist_i))
        c3_n = min(int(m_swing), len(hist_i))
        struct_data["swings"] = {
            "D_SH": round(float(hist_i["High"].iloc[-c1_n:].max()), 2),
            "D_SL": round(float(hist_i["Low"].iloc[-c1_n:].min()), 2),
            "W_SH": round(float(hist_i["High"].iloc[-c2_n:].max()), 2),
            "W_SL": round(float(hist_i["Low"].iloc[-c2_n:].min()), 2),
            "M_SH": round(float(hist_i["High"].iloc[-c3_n:].max()), 2),
            "M_SL": round(float(hist_i["Low"].iloc[-c3_n:].min()), 2),
        }

    fmt_str = "%H:%M" if timeframe_mode == "Intraday (Custom Tick)" else "%d %b %y"
    if hasattr(plot_df.index, "strftime"):
        plot_df.index = plot_df.index.strftime(fmt_str)

    # --- Live Chart Telemetry Strip (CMP, Range, VWAP Bias, Vol Surge) ---
    curr_c = float(plot_df["Close"].iloc[-1])
    curr_o = float(plot_df["Open"].iloc[0])
    sess_hi = float(plot_df["High"].max())
    sess_lo = float(plot_df["Low"].min())
    chg_win = round(((curr_c - curr_o) / max(curr_o, 1)) * 100, 2)
    last_v = float(plot_df["Volume"].iloc[-1])
    avg_v10 = float(plot_df["Volume"].iloc[-11:-1].mean()) if len(plot_df) >= 4 else max(last_v, 1.0)
    v_mult = round(last_v / max(avg_v10, 1.0), 2)
    vwap_status = (
        f"Above VWAP (₹{round(float(plot_df['VWAP'].iloc[-1]), 2)})"
        if has_vwap and curr_c >= float(plot_df["VWAP"].iloc[-1])
        else (f"Below VWAP (₹{round(float(plot_df['VWAP'].iloc[-1]), 2)})" if has_vwap else "Daily Trend")
    )
    st.caption(
        f"**CMP:** `₹{curr_c:,.2f}` ({chg_win:+.2f}% in window)  |  "
        f"**Window High/Low:** `₹{sess_hi:,.2f}` / `₹{sess_lo:,.2f}`  |  "
        f"**Bias:** `{vwap_status}`  |  "
        f"**Last Bar Vol:** `{v_mult}x` 10-bar avg"
    )

    # --- 3-Row Institutional Layout: Price (64%) + Volume (16%) + RSI (20%) ---
    if show_rsi:
        rows_cnt, vol_row, rsi_row = 3, 2, 3
        heights = [0.64, 0.16, 0.20]
    else:
        rows_cnt, vol_row, rsi_row = 2, 2, None
        heights = [0.78, 0.22]

    fig = make_subplots(
        rows=rows_cnt,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.035,
        row_heights=heights,
    )

    # Crisp Candlesticks with Distinct Body & Wick Contrast
    fig.add_trace(
        go.Candlestick(
            x=plot_df.index,
            open=plot_df["Open"],
            high=plot_df["High"],
            low=plot_df["Low"],
            close=plot_df["Close"],
            name="Price",
            increasing=dict(line=dict(color="#15803d", width=1.3), fillcolor="#22c55e"),
            decreasing=dict(line=dict(color="#b91c1c", width=1.3), fillcolor="#ef4444"),
        ),
        row=1,
        col=1,
    )
    if has_vwap:
        fig.add_trace(
            go.Scatter(x=plot_df.index, y=plot_df["VWAP"], mode="lines", line=dict(color="#f59e0b", width=2.3), name="VWAP"),
            row=1,
            col=1,
        )
    fig.add_trace(
        go.Scatter(x=plot_df.index, y=plot_df["EMA_A"], mode="lines", line=dict(color="#0284c7", width=1.7), name=name_a),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(x=plot_df.index, y=plot_df["EMA_B"], mode="lines", line=dict(color="#7c3aed", width=1.7, dash="dot"), name=name_b),
        row=1,
        col=1,
    )

    if show_bb and "BB_UPPER" in plot_df:
        fig.add_trace(
            go.Scatter(x=plot_df.index, y=plot_df["BB_UPPER"], mode="lines", line=dict(color="rgba(147,51,234,0.5)", width=1.1), name="BB Upper"),
            row=1,
            col=1,
        )
        fig.add_trace(
            go.Scatter(x=plot_df.index, y=plot_df["BB_LOWER"], mode="lines", line=dict(color="rgba(147,51,234,0.5)", width=1.1), fill="tonexty", fillcolor="rgba(147,51,234,0.05)", name="BB Lower"),
            row=1,
            col=1,
        )
    if show_st and "SUPERTREND" in plot_df:
        fig.add_trace(
            go.Scatter(x=plot_df.index, y=plot_df["SUPERTREND"], mode="lines", line=dict(color="#eab308", width=1.9), name="Supertrend"),
            row=1,
            col=1,
        )

    # --- Institutional Volume Bars With Surge Highlighting (Gold = >= 1.8x Avg) ---
    vol_ma = plot_df["Volume"].rolling(10, min_periods=1).mean()
    vol_colors = []
    for idx_v in range(len(plot_df)):
        v_cur = float(plot_df["Volume"].iloc[idx_v])
        v_avg = float(vol_ma.iloc[idx_v])
        is_up_c = float(plot_df["Close"].iloc[idx_v]) >= float(plot_df["Open"].iloc[idx_v])
        if v_avg > 0 and v_cur >= 1.8 * v_avg:
            vol_colors.append("#f59e0b")  # Institutional Volume Surge (Amber/Gold)
        elif is_up_c:
            vol_colors.append("rgba(34, 197, 94, 0.65)")
        else:
            vol_colors.append("rgba(239, 68, 68, 0.65)")

    fig.add_trace(
        go.Bar(x=plot_df.index, y=plot_df["Volume"], marker_color=vol_colors, name="Volume (Gold=Surge)", showlegend=True),
        row=vol_row,
        col=1,
    )
    fig.add_trace(
        go.Scatter(x=plot_df.index, y=vol_ma, mode="lines", line=dict(color="#475569", width=1.2), name="Vol MA(10)", showlegend=False),
        row=vol_row,
        col=1,
    )
    fig.update_yaxes(title_text="Vol", gridcolor="rgba(100,116,139,0.14)", row=vol_row, col=1)

    vis_low = float(plot_df["Low"].min())
    vis_high = float(plot_df["High"].max())
    vis_span = max(vis_high - vis_low, vis_high * 0.004)
    y_min_bound = vis_low - (0.50 * vis_span)
    y_max_bound = vis_high + (0.50 * vis_span)

    raw_lines = list()
    macro_notes = list()

    def add_lvl(price, tag, color, dash, width=1.3, force_show=False, is_action=False):
        if price is None or pd.isna(price):
            return
        val = round(float(price), 2)
        if force_show or (y_min_bound <= val <= y_max_bound):
            raw_lines.append({
                "price": val,
                "tag": tag,
                "color": color,
                "dash": dash,
                "width": width,
                "is_action": is_action,
            })
        else:
            macro_notes.append(f"{tag}")

    if show_ohlc and struct_data:
        o = struct_data["ohlc"]
        if "PDO" in o:
            add_lvl(o["PDO"], f"PDO {o['PDO']}", "#a855f7", "dot", 1.2)
        add_lvl(o["PDH"], f"PDH {o['PDH']}", "#16a34a", "dash", 1.3)
        add_lvl(o["PDL"], f"PDL {o['PDL']}", "#dc2626", "dash", 1.3)
        add_lvl(o["PDC"], f"PDC {o['PDC']}", "#64748b", "dot", 1.2)

    if struct_data:
        s = struct_data["swings"]
        if "📊 Supply/Demand Liq" in selected_layers:
            curr_px = float(plot_df["Close"].iloc[-1])
            if timeframe_mode == "Intraday (Custom Tick)" and len(plot_df) >= 6:
                p_df = plot_df.copy()
                p_df["TP"] = (p_df["High"] + p_df["Low"] + p_df["Close"]) / 3.0
                above_i = p_df[p_df["High"] > curr_px]
                below_i = p_df[p_df["Low"] < curr_px]
                if not above_i.empty:
                    s_idx = above_i["Volume"].idxmax()
                    s_poc = round(float(above_i.loc[s_idx, "TP"]), 2)
                    s_lo = round(max(curr_px, float(above_i.loc[s_idx, "Low"])), 2)
                    s_hi = round(float(above_i.loc[s_idx, "High"]), 2)
                else:
                    s_poc = round(float(struct_data["ohlc"]["PDH"]), 2)
                    s_lo = round(max(curr_px, s_poc * 0.998), 2)
                    s_hi = round(max(s_lo + 0.05, s_poc * 1.002), 2)

                if not below_i.empty:
                    d_idx = below_i["Volume"].idxmax()
                    d_poc = round(float(below_i.loc[d_idx, "TP"]), 2)
                    d_hi = round(min(curr_px, float(below_i.loc[d_idx, "High"])), 2)
                    d_lo = round(float(below_i.loc[d_idx, "Low"]), 2)
                else:
                    d_poc = round(float(struct_data["ohlc"]["PDL"]), 2)
                    d_hi = round(min(curr_px, d_poc * 1.002), 2)
                    d_lo = round(min(d_hi - 0.05, d_poc * 0.998), 2)
            else:
                sz = struct_data.get("supply_zone") or {}
                dz = struct_data.get("demand_zone") or {}
                s_poc = sz.get("poc", s["W_SH"])
                s_lo = round(max(curr_px, float(sz.get("lo", s_poc))), 2)
                s_hi = round(max(s_lo + 0.05, float(sz.get("hi", s_poc))), 2)
                d_poc = dz.get("poc", s["W_SL"])
                d_hi = round(min(curr_px, float(dz.get("hi", d_poc))), 2)
                d_lo = round(min(d_hi - 0.05, float(dz.get("lo", d_poc))), 2)

            fig.add_hrect(y0=s_lo, y1=s_hi, fillcolor="rgba(239, 68, 68, 0.16)", line_width=0, row=1, col=1)
            add_lvl(s_poc, f"🔴 Supply Liq (Res) {s_poc}", "#dc2626", "dashdot", 1.5, force_show=True)
            fig.add_hrect(y0=d_lo, y1=d_hi, fillcolor="rgba(34, 197, 94, 0.16)", line_width=0, row=1, col=1)
            add_lvl(d_poc, f"🟢 Demand Liq (Sup) {d_poc}", "#16a34a", "dashdot", 1.5, force_show=True)

        if "📐 ST & LT S/R" in selected_layers:
            sr = struct_data.get("sr_levels", {})
            add_lvl(s["W_SH"], f"ST-Res ({int(w_swing)}{unit_short}) {s['W_SH']}", "#ea580c", "dash", 1.3, force_show=True)
            add_lvl(s["W_SL"], f"ST-Sup ({int(w_swing)}{unit_short}) {s['W_SL']}", "#0d9488", "dash", 1.3, force_show=True)
            add_lvl(s["M_SH"], f"LT-Res ({int(m_swing)}{unit_short}) {s['M_SH']}", "#991b1b", "solid", 1.4, force_show=True)
            add_lvl(s["M_SL"], f"LT-Sup ({int(m_swing)}{unit_short}) {s['M_SL']}", "#065f46", "solid", 1.4, force_show=True)
            if sr.get("EMA50"):
                add_lvl(sr["EMA50"], f"EMA50 (ST) {sr['EMA50']}", "#6366f1", "dot", 1.2)
            if sr.get("SMA200"):
                add_lvl(sr["SMA200"], f"SMA200 (LT) {sr['SMA200']}", "#4f46e5", "dash", 1.3)

        if "⛰️ Custom Swings" in selected_layers:
            add_lvl(s["D_SH"], f"{int(d_swing)}{unit_short}-Hi {s['D_SH']}", "#15803d", "dot", 1.2, force_show=True)
            add_lvl(s["D_SL"], f"{int(d_swing)}{unit_short}-Lo {s['D_SL']}", "#b91c1c", "dot", 1.2, force_show=True)
            add_lvl(s["W_SH"], f"{int(w_swing)}{unit_short}-Hi {s['W_SH']}", "#16a34a", "dash", 1.2, force_show=True)
            add_lvl(s["W_SL"], f"{int(w_swing)}{unit_short}-Lo {s['W_SL']}", "#dc2626", "dash", 1.2, force_show=True)
            add_lvl(s["M_SH"], f"{int(m_swing)}{unit_short}-Hi {s['M_SH']}", "#166534", "solid", 1.3, force_show=True)
            add_lvl(s["M_SL"], f"{int(m_swing)}{unit_short}-Lo {s['M_SL']}", "#991b1b", "solid", 1.3, force_show=True)

        if "🏆 52W & ATH/ATL" in selected_layers:
            ex = struct_data.get("extremes", {})
            add_lvl(ex.get("ATH"), f"ATH {ex.get('ATH')}", "#9333ea", "solid", 1.5, force_show=True)
            add_lvl(ex.get("W52_H"), f"52W-Hi {ex.get('W52_H')}", "#2563eb", "dash", 1.4, force_show=True)
            add_lvl(ex.get("W52_L"), f"52W-Lo {ex.get('W52_L')}", "#e11d48", "dash", 1.4, force_show=True)
            add_lvl(ex.get("ATL"), f"ATL {ex.get('ATL')}", "#881337", "dot", 1.3)

    if "🎯 Buy/Sell/SL/TGT" in selected_layers:
        if pos_overlay:
            side_str = str(pos_overlay.get("Side", "LONG")).upper()
            is_short_pos = "SHORT" in side_str
            e_arrow = "▼ SELL ENTRY" if is_short_pos else "▲ BUY ENTRY"
            e_col = "#ea580c" if is_short_pos else "#16a34a"
            add_lvl(pos_overlay["Entry"], f"{e_arrow} ₹{pos_overlay['Entry']}", e_col, "solid", 2.4, force_show=True, is_action=True)
            add_lvl(pos_overlay["Smart Trailing SL"], f"🛑 SL ₹{pos_overlay['Smart Trailing SL']}", "#dc2626", "dash", 2.4, force_show=True, is_action=True)
            add_lvl(pos_overlay["Revised Target"], f"🎯 TGT ₹{pos_overlay['Revised Target']}", "#0284c7", "dot", 2.4, force_show=True, is_action=True)
        elif row_meta is not None:
            ltp = float(row_meta.get("LTP", plot_df["Close"].iloc[-1]))
            atr_rs = float(row_meta.get("ATR Rs", ltp * 0.015))
            side_meta = str(row_meta.get("Side", "LONG" if float(row_meta.get("CLV", 0)) >= 0 else "SHORT")).upper()
            is_bull = (side_meta == "LONG")

            if level_horizon == "Screener Aligned" and "Entry Price" in row_meta and "Stop Loss" in row_meta and "Target Price" in row_meta:
                b_p = round(float(row_meta["Entry Price"]), 2)
                s_p = round(float(row_meta["Stop Loss"]), 2)
                t_p = round(float(row_meta["Target Price"]), 2)
                rr_lbl = str(row_meta.get("R:R", ""))
                e_arrow = "▲ BUY TRIGGER" if is_bull else "▼ SELL TRIGGER"
                e_col = "#16a34a" if is_bull else "#ea580c"
                add_lvl(b_p, f"{e_arrow} ₹{b_p}", e_col, "solid", 2.4, force_show=True, is_action=True)
                add_lvl(s_p, f"🛑 SL ₹{s_p}", "#dc2626", "dash", 2.4, force_show=True, is_action=True)
                add_lvl(t_p, f"🎯 TGT ({rr_lbl}) ₹{t_p}", "#0284c7", "dot", 2.4, force_show=True, is_action=True)
            else:
                if level_horizon == "Scalping":
                    b_p, s_p, t_p = round(ltp, 2), round(ltp * (0.995 if is_bull else 1.005), 2), round(ltp * (1.008 if is_bull else 0.992), 2)
                elif level_horizon == "Intraday":
                    b_p = round(float(row_meta.get("Entry Price", ltp)), 2)
                    s_p = round(float(row_meta.get("Stop Loss", row_meta.get("Suggested SL", ltp * 0.995))), 2)
                    t_p = round(float(row_meta.get("Target Price", ltp + (1.5 * atr_rs if is_bull else -1.5 * atr_rs))), 2)
                elif level_horizon == "Swing (3-15D)":
                    b_p = round(float(row_meta.get(f"Daily EMA{med_ema}", ltp)), 2)
                    s_p = round(b_p - (1.5 * atr_rs if is_bull else -1.5 * atr_rs), 2)
                    t_p = round(b_p + (3.75 * atr_rs if is_bull else -3.75 * atr_rs), 2)
                elif level_horizon == "Short-Term (2-8W)":
                    b_p = round(float(row_meta.get("52W High", ltp)) * 0.98, 2)
                    s_p = round(float(row_meta.get(f"Daily EMA{slow_ema}", ltp)) * 0.98, 2)
                    t_p = round(b_p * 1.12, 2)
                else:
                    b_p = round(float(row_meta.get(f"Daily EMA{slow_ema}", ltp)), 2)
                    s_p = round(float(row_meta.get(f"Daily SMA{lt_sma}", ltp)) * 0.97, 2)
                    t_p = round(b_p * 1.25, 2)

                e_arrow = "▲ BUY" if is_bull else "▼ SELL"
                e_col = "#16a34a" if is_bull else "#ea580c"
                add_lvl(b_p, f"{e_arrow} ₹{b_p}", e_col, "solid", 2.4, force_show=True, is_action=True)
                add_lvl(s_p, f"🛑 SL ₹{s_p}", "#dc2626", "dash", 2.4, force_show=True, is_action=True)
                add_lvl(t_p, f"🎯 TGT ₹{t_p}", "#0284c7", "dot", 2.4, force_show=True, is_action=True)

    raw_lines.sort(key=lambda x: (x["price"], 1 if x["is_action"] else 0), reverse=True)
    merged = list()
    for item in raw_lines:
        if (
            merged
            and not item["is_action"]
            and not merged[-1]["is_action"]
            and abs(merged[-1]["price"] - item["price"]) / max(item["price"], 1) < 0.002
        ):
            if item["tag"] not in merged[-1]["tag"]:
                merged[-1]["tag"] += f" | {item['tag']}"
        else:
            merged.append(item)

    if scale_to_candles_only:
        # Fit tightly to candles + immediate intraday/nearby lines within 1.5% of price
        near_prices = [
            float(m["price"]) for m in merged
            if np.isfinite(float(m["price"])) and abs(float(m["price"]) - vis_high) / max(vis_high, 1) <= 0.015
        ]
        core_y = [vis_low, vis_high] + near_prices
        final_y_min = min(core_y) - (0.08 * vis_span)
        final_y_max = max(core_y) + (0.08 * vis_span)
    else:
        # Show EVERY selected overlay line (ST/LT S&R, Swings, Target, 52W/ATH) in full view
        all_plotted = [vis_low, vis_high] + [float(m["price"]) for m in merged if np.isfinite(float(m["price"]))]
        full_span = max(max(all_plotted) - min(all_plotted), vis_span)
        final_y_min = min(all_plotted) - (0.06 * full_span)
        final_y_max = max(all_plotted) + (0.06 * full_span)

    total_y_range = max(final_y_max - final_y_min, 1.0)

    min_gap = total_y_range * 0.048
    disp_positions = [min(max(float(m["price"]), final_y_min + 0.02 * total_y_range), final_y_max - 0.02 * total_y_range) for m in merged]
    for _ in range(4):
        for idx_p in range(1, len(disp_positions)):
            if disp_positions[idx_p - 1] - disp_positions[idx_p] < min_gap:
                disp_positions[idx_p] = disp_positions[idx_p - 1] - min_gap
        if disp_positions and disp_positions[-1] < final_y_min + (0.02 * total_y_range):
            shift_up = (final_y_min + (0.02 * total_y_range)) - disp_positions[-1]
            disp_positions = [p + shift_up for p in disp_positions]

    last_x = plot_df.index[-1]
    for m, disp_y in zip(merged, disp_positions):
        try:
            y_val = float(m["price"])
            if not np.isfinite(y_val):
                continue
            is_act = m["is_action"]
            short_tag = m["tag"] if len(m["tag"]) <= 44 else m["tag"][:41] + "..."

            fig.add_hline(
                y=y_val,
                line_dash=m["dash"],
                line_color=m["color"],
                line_width=2.4 if is_act else m["width"],
                opacity=1.0 if is_act else 0.72,
                row=1,
                col=1,
            )

            if is_act:
                is_up = ("BUY" in m["tag"]) or ("TGT" in m["tag"] and "SELL" not in m["tag"])
                arrow_sym = "triangle-up" if is_up else "triangle-down"
                fig.add_trace(go.Scatter(
                    x=[last_x],
                    y=[y_val],
                    mode="markers",
                    marker=dict(symbol=arrow_sym, size=14, color=m["color"], line=dict(width=1.5, color="#ffffff")),
                    hovertext=m["tag"],
                    hoverinfo="text",
                    showlegend=False,
                ), row=1, col=1)

            fig.add_annotation(
                x=1.006,
                xref="paper",

                y=disp_y,
                yref="y1",
                text=short_tag,
                hovertext=f"Exact Level: ₹{y_val} — {m['tag']}",
                showarrow=False,
                xanchor="left",
                yanchor="middle",
                font=dict(size=10.5 if is_act else 9.0, color="#ffffff"),
                bgcolor=m["color"] if is_act else "rgba(30, 41, 59, 0.88)",
                bordercolor="#ffffff" if is_act else m["color"],
                borderwidth=1.5 if is_act else 1,
                borderpad=3,
            )
        except Exception:
            continue

    fig.update_yaxes(
        range=[final_y_min, final_y_max],
        gridcolor="rgba(100,116,139,0.18)",
        tickprefix="₹",
        row=1,
        col=1,
    )
    if show_rsi and rsi_row:
        fig.add_trace(
            go.Scatter(x=plot_df.index, y=plot_df["RSI14"], mode="lines", line=dict(color="#7c3aed", width=2.0), name="RSI (14)"),
            row=rsi_row,
            col=1,
        )
        fig.add_hrect(y0=70, y1=100, fillcolor="rgba(239, 68, 68, 0.08)", line_width=0, row=rsi_row, col=1)
        fig.add_hrect(y0=0, y1=30, fillcolor="rgba(34, 197, 94, 0.08)", line_width=0, row=rsi_row, col=1)
        fig.add_hline(y=70, line_dash="dash", line_color="#dc2626", line_width=1.2, row=rsi_row, col=1)
        fig.add_hline(y=50, line_dash="dot", line_color="#d97706", line_width=1.2, row=rsi_row, col=1)
        fig.add_hline(y=30, line_dash="dash", line_color="#16a34a", line_width=1.2, row=rsi_row, col=1)
        fig.update_yaxes(title_text="RSI", range=[0, 100], tickvals=[30, 50, 70], gridcolor="rgba(100,116,139,0.14)", row=rsi_row, col=1)

    if timeframe_mode == "Intraday (Custom Tick)":
        tick_idx = [i for i, lbl in enumerate(plot_df.index) if lbl.endswith(":00") or lbl.endswith(":30") or i == len(plot_df) - 1]
    else:
        seen_months = set()
        tick_idx = []
        for i, lbl in enumerate(plot_df.index):
            m_key = lbl[3:]
            if m_key not in seen_months:
                seen_months.add(m_key)
                tick_idx.append(i)

    fig.update_xaxes(
        type="category",
        tickmode="array",
        tickvals=tick_idx,
        ticktext=[plot_df.index[i] for i in tick_idx],
        gridcolor="rgba(100,116,139,0.14)",
        showspikes=True,
        spikemode="across",
        spikesnap="cursor",
        spikecolor="#64748b",
        spikethickness=1,
        spikedash="dot",
    )
    fig.update_yaxes(
        showspikes=True,
        spikemode="across",
        spikecolor="#64748b",
        spikethickness=1,
        spikedash="dot",
    )

    fig.update_layout(
        title=dict(text=f"{label_name} — {level_horizon} ({zoom_window})", y=0.985, x=0.01, font=dict(size=15)),
        xaxis_rangeslider_visible=False,
        xaxis2_rangeslider_visible=False,
        xaxis3_rangeslider_visible=False,
        bargap=0.38,
        hovermode="x unified",
        height=780 if show_rsi else 650,
        margin=dict(l=60, r=285, t=105, b=35),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.01,
            xanchor="left",
            x=0.0,
            bgcolor="rgba(15, 23, 42, 0.06)",
            borderwidth=0,
            font=dict(size=11),
        ),
    )
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": True, "scrollZoom": True})
    if macro_notes:
        st.caption(f"📐 **Higher-Timeframe Macro Levels (Outside Current Zoom):** {' • '.join(macro_notes)}")

def fetch_stock_news(symbol, max_items=3):
    try:
        clean_sym = symbol.replace("&", "and")
        params = urllib.parse.urlencode({"q": f"{clean_sym} NSE stock news India", "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
        dot = chr(46)
        slash = chr(47)
        rss_host = f"news{dot}google{dot}com{slash}rss{slash}search"
        rss_url = f"https:{slash}{slash}{rss_host}?{params}"

        resp = requests.get(rss_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
        feed = feedparser.parse(resp.content)
        headlines = [f"- {entry.title}" for entry in feed.entries[:max_items]]
        return "\n".join(headlines) if headlines else "- No major recent headlines."
    except Exception:
        return "- News unavailable."


def call_gemini_safe(api_key, prompt_text):
    import time as py_time
    clean_key = api_key.strip().strip('"').strip("'")
    client = genai.Client(api_key=clean_key)
    last_err = ""
    for model_name in ("gemini-3.5-flash-lite", "gemini-3.5-flash"):
        for attempt in range(2):
            try:
                return client.models.generate_content(model=model_name, contents=prompt_text).text
            except Exception as e:
                last_err = str(e)
                if "429" in last_err or "503" in last_err:
                    py_time.sleep(2)
                    continue
                break
    return f"⚠️ **Gemini API Notice:** `{last_err}`"
@st.cache_data(ttl=600)
def evaluate_batch_catalysts(api_key, symbols_tuple, directions_tuple):
    """Fetch live news for top index candidates and return a structured Catalyst Verdict per symbol."""
    if not api_key or not symbols_tuple:
        return {}
    news_payload = []
    for sym, direction in zip(symbols_tuple, directions_tuple):
        headlines = fetch_stock_news(sym)
        news_payload.append(f"SYMBOL: {sym} | PROPOSED SIDE: {direction}\nHEADLINES:\n{headlines}\n")

    prompt = (
        "You are an institutional NSE risk & catalyst screener. For each stock below, check if live news/catalysts "
        "SUPPORT, are NEUTRAL, or CONTRADICT/WARN against the proposed trade direction.\n"
        "Return STRICTLY one line per stock in this exact format (no extra prose):\n"
        "SYMBOL | STATUS | 6-WORD REASON\n"
        "Where STATUS must be one of: ✅ CATALYST ALIGNED, ➖ NEUTRAL / TECHNICAL, or 🚫 NEWS CONFLICT\n\n"
        + "\n".join(news_payload)
    )
    raw = call_gemini_safe(api_key, prompt)
    verdicts = {}
    for line in raw.splitlines():
        parts = [p.strip() for p in line.split("|")]
        if len(parts) >= 3:
            verdicts[parts[0].upper()] = f"{parts[1]} — {parts[2]}"
    return verdicts

NSE_INDEX_CSV_URLS = {
    "NIFTY 50": (
        "https://niftyindices.com"
    ),
    "BANK NIFTY": (
        "https://niftyindices.com"
    ),
    "NIFTY IT": (
        "https://niftyindices.com"
    ),
    "NIFTY AUTO": (
        "https://niftyindices.com"
    ),
    "NIFTY PHARMA": (
        "https://niftyindices.com"
    ),
    "NIFTY METAL": (
        "https://niftyindices.com"
    ),
    "NIFTY ENERGY": (
        "https://niftyindices.com"
    ),
}

@st.cache_data(ttl=86400)
def fetch_all_nse_indices_live():
    """Auto-fetch official NSE Index constituent CSVs with zero manual stock lists."""
    from io import StringIO
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/csv,text/plain,*/*",
    }
    live_map = {}
    for idx_name, url in NSE_INDEX_CSV_URLS.items():
        try:
            resp = requests.get(url, headers=headers, timeout=8)
            if resp.status_code == 200 and "Symbol" in resp.text:
                df_idx = pd.read_csv(StringIO(resp.text))
                syms = set(df_idx["Symbol"].dropna().str.strip().str.upper().tolist())
                if syms:
                    live_map[idx_name] = syms
        except Exception:
            continue
    return live_map

def run_institutional_gemini(api_key, horizon_choice, index_df, breadth_df, subset_df, interval, fast_ema, med_ema, slow_ema, num_picks=5):
    blocks = []
    candidate_limit = min(len(subset_df), max(num_picks * 2, 6))
    for _, r in subset_df.head(candidate_limit).iterrows():
        news = fetch_stock_news(r["Symbol"])
        blocks.append(
            f"STOCK: {r['Symbol']} ({r['Sector']}) | LTP: Rs {r['LTP']} | Day: {r['Day Chg %']}% | "
            f"1M: {r['1M Ret %']}% | 6M: {r['6M Ret %']}% | RSI: {r['RSI (14)']} | ATR: {r['ATR %']}% | "
            f"ADX(14): {r.get('ADX (14)', 'N/A')} | CLV: {r.get('CLV', 'N/A')}\n"
            f"Asymmetric Strategy Archetype: {r.get('Asym Strategy', 'Standard')} | "
            f"Pre-Breakout Compression -> Score: {r['Squeeze Score']}/100 ({r['Pre-Breakout Signal']})\n"
            f"Pre-Calculated Risk Plan -> Entry Trigger: Rs {r.get('Entry Price', r['LTP'])}, "
            f"Stop Loss: Rs {r.get('Stop Loss', r['Suggested SL'])}, Target: Rs {r.get('Target Price', 'N/A')}, "
            f"R:R: {r.get('R:R', '1:2.5')}, Suggested Qty: {r.get('Qty (Shares)', 'N/A')} shares\n"
            f"Levels -> PDH: Rs {r['PDH']}, PDL: Rs {r['PDL']}, VWAP: Rs {r['VWAP']}, "
            f"EMA{fast_ema}: Rs {r[f'Intraday EMA{fast_ema}']}, Daily EMA{med_ema}: Rs {r[f'Daily EMA{med_ema}']}, Daily EMA{slow_ema}: Rs {r[f'Daily EMA{slow_ema}']}\n"
            f"Volume -> RVOL: {r['RVOL']}x, {interval} Bar Spike: {r['Bar Spike']}x, 20D Vol Ratio: {r['Daily Vol Ratio']}x\n"
            f"Invalidation Check: {r['Invalidation Status']}\n"
            f"News:\n{news}\n"
        )

    _, vix_regime, nifty_1m_ret = get_vix_and_nifty_bench()
    curr_dt_str = get_ist_now().strftime("%d %B %Y, %I:%M %p IST")

    prompt = "\n\n".join([
        f"Current Date & Time: {curr_dt_str}.",
        f"Deliver a direct, institutional-grade NSE equity market analysis and actionable trade plan for **{horizon_choice}** using {interval} candles and EMA({fast_ema}/{med_ema}/{slow_ema}).",
        "STRICT INSTITUTIONAL DESK RULES:\n"
        "- Start directly with **1. Market Regime & Order-Flow Verdict**. Do NOT write 'TO:', 'FROM:', 'DATE:', 'MEMO', or 'INSTITUTIONAL DESK BRIEFING' headers.\n"
        "- SINGLE DIRECTIONAL BIAS ONLY: Commit to ONE clear direction (either LONG or SHORT) per stock based on VWAP, EMA alignment, Day Chg %, and CLV sign (+CLV = LONG only, -CLV = SHORT only). NEVER output two-sided 'Long above X / Short below Y' hedging.\n"
        "- CONFLUENCE & R:R GATE: Prioritize stocks tagged under 'Asymmetric Strategy Archetype' (1. Volatility Coil, 2. Strong Trend Pullback, 3. RS Leader Breakout) with ADX(14) >= 20 and |CLV| >= 0.25. Reject weak/choppy candidates with ADX < 18.\n"
        "- EXACT EXECUTION LEVELS: Use the pre-calculated Entry Trigger, Stop Loss, Target, R:R, and Suggested Qty from the candidate data.\n"
        f"- Anchor all dates, levels, and catalysts strictly to live market data as of {curr_dt_str}.",
        f"VOLATILITY & BENCHMARK REGIME: {vix_regime} | Nifty 50 1M Return: {nifty_1m_ret}%",
        "1. TOP-DOWN INDEX REGIME:", index_df[["Index", "LTP", "Change %", "PDH", "PDL", "Bias"]].to_string(index=False),
        "2. BOTTOM-UP SECTOR BREADTH:", breadth_df.to_string(index=False),
        f"3. CANDIDATE STOCKS ({horizon_choice.upper()}):", "".join(blocks),
        "4. REQUIRED OUTPUT SECTIONS:\n"
        "### 1. Market Regime & Order-Flow Verdict\n"
        "Synthesize index posture, India VIX regime, sector rotation, and whether institutions are accumulating, distributing, or coiling.\n"
        f"### 2. Top {num_picks} High-Conviction Picks\n"
        "For each pick, provide a clean bulleted breakdown:\n"
        "- **Direction & Archetype:** LONG or SHORT + Asymmetric Strategy tag, ADX(14), and CLV reading.\n"
        "- **Why Institutions Are Positioning Now:** Live catalyst, volume/squeeze confirmation, and Relative Strength vs. Nifty 50.\n"
        "- **Exact Entry Trigger (₹):** Single directional entry trigger price.\n"
        "- **Structural Stop-Loss (₹) & Position Size:** Exact stop level and Suggested Qty.\n"
        "- **Profit Targets & R:R:** Target 1 (₹), Target 2 (₹), and Risk-to-Reward ratio.\n"
        "- **Invalidation Rule:** Exact condition that cancels the setup."
    ])

    return call_gemini_safe(api_key, prompt)


now_ist = get_ist_now()
market_open = is_nse_market_open(now_ist)
fno_list = get_nse_fno_universe()

st.title("🏛️ NSE Institutional Pre-Breakout & Active Position Desk")
status_badge = "🟢 NSE LIVE SESSION" if market_open else "🔴 NSE MARKET CLOSED (Last Session Data)"
st.caption(f"{status_badge} | {now_ist.strftime('%d %b %Y, %I:%M %p IST')}")

with st.sidebar:
    st.header("🎛️ Custom Chart & Indicators")
    custom_interval = st.selectbox("Intraday Time Tick", ["1m", "2m", "5m", "15m", "30m", "60m"], index=2)
    c1, c2 = st.columns(2)
    fast_ema = c1.number_input("Fast EMA", min_value=3, max_value=50, value=9, step=1)
    med_ema = c2.number_input("Medium EMA", min_value=5, max_value=100, value=20, step=1)
    c3, c4 = st.columns(2)
    slow_ema = c3.number_input("Slow EMA", min_value=10, max_value=200, value=50, step=5)
    lt_sma = c4.number_input("Long-Term SMA", min_value=50, max_value=300, value=200, step=10)

    st.divider()
    st.header("⚙️ Risk & Screener Filters")
    capital = st.number_input("Trading Capital (₹)", min_value=10000, value=100000, step=10000)
    risk_pct = st.slider("Max Risk per Trade (%)", min_value=0.5, max_value=3.0, value=1.0, step=0.25)
    max_risk_rs = capital * (risk_pct / 100)
    st.info(f"**Max Risk / Trade:** ₹{max_risk_rs:,.0f}")

    min_rvol = st.slider("Min Intraday RVOL", 0.5, 4.0, 1.15, 0.05)
    min_atr = st.slider("Min 14-Day ATR (%)", 0.8, 5.0, 1.2, 0.1)
    hide_invalidated = st.checkbox("Hide Invalidated / Trap Setups", value=False)

    auto_refresh = st.toggle("⏱️ Auto-Refresh (5m Live Hours)", value=True)
    if auto_refresh and market_open:
        components.html("<script>setTimeout(function(){ window.parent.location.reload(); }, 300000);</script>", height=0)

    api_key = st.secrets.get("GEMINI_API_KEY", "")
    if not api_key:
        api_key = st.text_input("Free Gemini API Key", type="password")
    gh_token = st.secrets.get("GITHUB_TOKEN", "")
    if not gh_token:
        gh_token = st.text_input("GitHub Token (for 24/7 Position Alerts)", type="password")

    if st.button("🔄 Refresh All Market Scans", width="stretch"):
        st.cache_data.clear()
        st.rerun()
index_df = fetch_index_context(custom_interval)
if not index_df.empty:
    cols = st.columns(len(index_df))
    for i, row in index_df.iterrows():
        with cols[i]:
            st.metric(label=f"{row['Index']} ({row['Bias'].split()[0]})", value=f"{row['LTP']:,.2f}", delta=f"{row['Change %']}%")

st.divider()

with st.spinner(f"Scanning {len(fno_list)} NSE stocks on {custom_interval} candles with EMA({fast_ema}/{med_ema}/{slow_ema}) & SMA({lt_sma})..."):
    full_df = scan_institutional_engine(fno_list, custom_interval, fast_ema, med_ema, slow_ema, lt_sma, max_risk_rs)

if not full_df.empty and "Symbol" in full_df.columns:
    st.session_state["last_good_df"] = full_df.copy()
    st.session_state["last_good_time"] = get_ist_now().strftime("%I:%M %p IST")
elif "last_good_df" in st.session_state and not st.session_state["last_good_df"].empty:
    full_df = st.session_state["last_good_df"].copy()
    st.warning(
        f"⚠️ Live Yahoo Finance feed briefly throttled — displaying last verified scan from "
        f"**{st.session_state.get('last_good_time', 'earlier')}**."
    )
@st.fragment
def render_interactive_index_desk(
    full_df, index_df, market_open, min_rvol, min_atr, max_risk_rs, api_key, gh_token
):
        # --- Interactive Index Click-to-Filter & Stock Quick-Inspect ---
   
    # --- 100% Automated NSE Index Constituent Sync & Rebalancing Alert ---
    LIVE_INDEX_MAP = fetch_all_nse_indices_live()

    # Automatic change detection against session/saved snapshot (zero manual lists)
    if "prev_nifty50_set" not in st.session_state and "NIFTY 50" in LIVE_INDEX_MAP:
        st.session_state["prev_nifty50_set"] = LIVE_INDEX_MAP["NIFTY 50"]
    elif "NIFTY 50" in LIVE_INDEX_MAP:
        added_n50 = sorted(list(LIVE_INDEX_MAP["NIFTY 50"] - st.session_state["prev_nifty50_set"]))
        removed_n50 = sorted(list(st.session_state["prev_nifty50_set"] - LIVE_INDEX_MAP["NIFTY 50"]))
        if added_n50 or removed_n50:
            st.warning(
                f"🚨 **NIFTY 50 Rebalancing Detected:** Added `{', '.join(added_n50) or 'None'}` | "
                f"Removed `{', '.join(removed_n50) or 'None'}` — Index filter auto-updated!"
            )
            st.session_state["prev_nifty50_set"] = LIVE_INDEX_MAP["NIFTY 50"]

    FALLBACK_SECTOR_MAP = {
        "BANK NIFTY": ["BANKING", "FINANCE", "FINANCIAL"],
        "NIFTY IT": ["IT"],
        "NIFTY AUTO": ["AUTO"],
        "NIFTY PHARMA": ["PHARMA", "HEALTHCARE"],
        "NIFTY METAL": ["METAL"],
        "NIFTY ENERGY": ["ENERGY", "OIL", "POWER"],
    }

    INDEX_OPTIONS = ["NIFTY 50", "BANK NIFTY", "NIFTY IT", "NIFTY AUTO", "NIFTY PHARMA", "NIFTY METAL", "NIFTY ENERGY", "All F&O"]
    selected_idx = st.pills(
        "🏛️ Quick-Filter Prospective Trades by Index:",
        options=INDEX_OPTIONS,
        default="NIFTY 50",
    )

    if selected_idx:
        with st.container(border=True):
            is_live_csv = selected_idx in LIVE_INDEX_MAP
            source_tag = f"Live NSE CSV ({len(LIVE_INDEX_MAP[selected_idx])} stocks)" if is_live_csv else ("Full NSE F&O Universe" if selected_idx == "All F&O" else "Sector Map")
            st.markdown(f"### 🎯 {selected_idx} [{source_tag}] — All-In-One Verified Setups")

            idx_df = full_df.copy()
            if selected_idx == "All F&O":
                idx_df = full_df.copy()
            elif is_live_csv:
                idx_df = idx_df[idx_df["Symbol"].isin(LIVE_INDEX_MAP[selected_idx])]
            elif selected_idx in FALLBACK_SECTOR_MAP and "Sector" in idx_df.columns:
                idx_df = idx_df[
                    idx_df["Sector"].str.upper().str.contains("|".join(FALLBACK_SECTOR_MAP[selected_idx]), na=False)
                ]


            # 1. Index vs. Market Trend Alignment Check
            nifty_chg = float(index_df[index_df["Index"].str.contains("NIFTY 50", case=False, na=False)]["Change %"].iloc[0]) if not index_df.empty else 0.0
            idx_match = index_df[index_df["Index"].str.contains(selected_idx.replace("NIFTY ", ""), case=False, na=False)] if not index_df.empty else pd.DataFrame()
            idx_chg = float(idx_match["Change %"].iloc[0]) if not idx_match.empty else nifty_chg
            idx_bias = str(idx_match["Bias"].iloc[0]) if not idx_match.empty else ("BULLISH" if idx_chg >= 0 else "BEARISH")
            rel_vs_nifty = round(idx_chg - nifty_chg, 2)
            st.caption(
                f"**Index vs. Market Regime:** `{selected_idx}` ({idx_chg:+.2f}%, {idx_bias}) vs. `NIFTY 50` ({nifty_chg:+.2f}%) | "
                f"**Relative Strength:** `{rel_vs_nifty:+.2f}%`"
            )

            # 2. Unified 3-Mode Institutional Filter (Balanced / Ultra-Strict / BTST & STBT)
            tmrw_mode_label = (
                "🌅 Next-Day Watchlist (Enter on 9:15 AM Confirmation)"
                if not market_open
                else "⚡ Live BTST / STBT Watchlist (Closing Momentum)"
            )
            gate_mode = st.radio(
                "Scan Mode:",
                [
                    "Balanced Institutional (ADX ≥ 20, |CLV| ≥ 0.25)",
                    "Ultra-Strict A+ (ADX ≥ 25, |CLV| ≥ 0.40)",
                    tmrw_mode_label,
                    "🔓 All Stocks (No Gate)",
                ],
                horizontal=True,
                key=f"gate_{selected_idx}",
            )
            is_tomorrow = gate_mode == tmrw_mode_label
            is_strict = "Ultra-Strict" in gate_mode
            is_unfiltered = "No Gate" in gate_mode


            if is_unfiltered:
                qual_df = idx_df.copy()
                if not qual_df.empty:
                    qual_df["Side"] = np.where(qual_df["CLV"] >= 0, "LONG", "SHORT")
                    qual_df["Conviction"] = (
                        qual_df["ADX (14)"] + (qual_df["CLV"].abs() * 30) + (qual_df["RVOL"] * 10)
                    ).round(1)
            elif is_tomorrow:
                tmrw_ok = (idx_df["Tomorrow Setup"] != "NONE") if "Tomorrow Setup" in idx_df.columns else False
                valid_ok = (~idx_df["Is_Invalidated"]) if "Is_Invalidated" in idx_df.columns else True
                qual_df = idx_df[tmrw_ok & valid_ok].copy()
                if not qual_df.empty:
                    qual_df["Side"] = np.where(qual_df["Daily CLV"] >= 0, "LONG", "SHORT")
                    qual_df["Conviction"] = (
                        qual_df["ADX (14)"] + (qual_df["Daily CLV"].abs() * 30) + (qual_df["Daily Vol Ratio"] * 10)
                    ).round(1)
            else:
                min_adx_req = 25.0 if is_strict else 20.0
                min_clv_req = 0.40 if is_strict else 0.25
                eff_rvol = min_rvol if is_strict else round(min_rvol * 0.85, 2)
                eff_atr = min_atr if is_strict else round(min_atr * 0.85, 2)

                rvol_ok = idx_df["RVOL"] >= eff_rvol
                atr_ok = idx_df["ATR %"] >= eff_atr
                valid_ok = (~idx_df["Is_Invalidated"]) if "Is_Invalidated" in idx_df.columns else True
                adx_ok = (idx_df["ADX (14)"] >= min_adx_req) if "ADX (14)" in idx_df.columns else True
                clv_ok = (idx_df["CLV"].abs() >= min_clv_req) if "CLV" in idx_df.columns else True
                has_signal = (
                    ((idx_df["Asym Strategy"] != "Standard") if "Asym Strategy" in idx_df.columns else False)

                    | idx_df["Intra Setup"].str.contains("A\\+|TREND", na=False)
                    | (idx_df["Swing Signal"] != "NONE")
                    | (idx_df["Pre-Breakout Signal"] != "NONE")
                )
                dir_aligned = (
                    ((idx_df["CLV"] >= 0) & ((idx_chg >= -0.5) | (idx_df["Day Chg %"] >= 1.5)))

                    | ((idx_df["CLV"] < 0) & ((idx_chg <= 0.5) | (idx_df["Day Chg %"] <= -1.5)))
                )
                qual_df = idx_df[rvol_ok & atr_ok & valid_ok & adx_ok & clv_ok & has_signal & dir_aligned].copy()


            if qual_df.empty:
                st.info(
                    f"No stocks in {selected_idx} currently pass all gates (Index Trend + RVOL ≥ {min_rvol} + ATR ≥ {min_atr}% + ADX ≥ 25 + |CLV| ≥ 0.40 + No Traps)."
                )
            else:
                # Rank by Conviction Score and keep Top 6
                multi_bonus = qual_df["Asym Strategy"].str.contains("\\+", na=False).astype(int) * 40
                active_bonus = (~qual_df["Intra Setup"].str.contains("WATCH", na=False)).astype(int) * 25
                qual_df["Conviction"] = (
                    multi_bonus + active_bonus + qual_df["ADX (14)"] + (qual_df["CLV"].abs() * 20) + (qual_df["RVOL"] * 5)
                ).round(1)
                qual_df = qual_df.sort_values("Conviction", ascending=False).head(6).reset_index(drop=True)

                # 3. Automatic Live News & Catalyst Verification
                qual_df["Side"] = np.where(qual_df["CLV"] >= 0, "LONG", "SHORT")
                if api_key:
                    with st.spinner(f"Auto-verifying live news & catalysts for top {len(qual_df)} {selected_idx} setups..."):
                        cat_map = evaluate_batch_catalysts(
                            api_key,
                            tuple(qual_df["Symbol"].tolist()),
                            tuple(qual_df["Side"].tolist()),
                        )
                    qual_df["Catalyst / News"] = qual_df["Symbol"].map(
                        lambda s: cat_map.get(s.upper(), "➖ NEUTRAL / TECHNICAL — No adverse headline")
                    )
                else:
                    qual_df["Catalyst / News"] = "🔑 Add Gemini Key in sidebar for auto-news check"

                display_cols = [
                    c for c in [
                        "Daily CLV",
                        "Tomorrow Setup",
                        "Symbol", "Side", "Conviction", "Asym Strategy", "Catalyst / News",
                        "LTP", "Entry Price", "Stop Loss", "Target Price", "R:R", "Qty (Shares)",
                        "RVOL", "ADX (14)", "CLV"
                    ] if c in qual_df.columns
                ]

                def color_verified_rows(row):
                    cat_txt = str(row.get("Catalyst / News", ""))
                    setup_txt = str(row.get("Intra Setup", ""))
                    # Orange if News Conflict OR still waiting for Watch trigger
                    if "NEWS CONFLICT" in cat_txt or "WATCH" in setup_txt:
                        return ["background-color: rgba(245, 158, 11, 0.22); font-weight: 600"] * len(row)
                    if str(row.get("Side", "")) == "SHORT":
                        return ["background-color: rgba(239, 68, 68, 0.20); font-weight: 600"] * len(row)
                    return ["background-color: rgba(16, 185, 129, 0.20); font-weight: 600"] * len(row)

                styled_qual = (
                    qual_df[display_cols]
                    .style.apply(color_verified_rows, axis=1)
                    .format({
                        "Conviction": "{:.1f}",
                        "LTP": "{:.2f}",
                        "Entry Price": "{:.2f}",
                        "Stop Loss": "{:.2f}",
                        "Target Price": "{:.2f}",
                        "RVOL": "{:.2f}",
                        "ADX (14)": "{:.1f}",
                        "CLV": "{:.2f}",
                    }, na_rep="-")
                )

                event = st.dataframe(
                    styled_qual,
                    width="stretch",
                    hide_index=True,
                    on_select="rerun",
                    selection_mode="single-row",
                )

                selected_rows = event.selection.rows if event and hasattr(event, "selection") else []
                if selected_rows:
                    pick = qual_df.iloc[selected_rows[0]]
                    st.divider()
                    st.markdown(
                        f"#### 📌 Execution Plan: **{pick['Symbol']}** ({pick.get('Side', '')} | {pick.get('Asym Strategy')}) — `{pick.get('Catalyst / News')}`"
                    )
                    m1, m2, m3, m4, m5, m6 = st.columns(6)
                    m1.metric("Current LTP", f"₹{pick['LTP']:,.2f}", f"{pick['Day Chg %']}%")
                    m2.metric("Entry Trigger", f"₹{pick.get('Entry Price', pick['LTP']):,.2f}")
                    m3.metric("Stop Loss", f"₹{pick['Stop Loss']:,.2f}")
                    m4.metric("Target Price", f"₹{pick['Target Price']:,.2f}", pick.get("R:R", ""))
                    m5.metric("Position Size", f"{pick['Qty (Shares)']} Qty", f"Risk ₹{max_risk_rs:,.0f}")
                    m6.metric("RVOL / ADX / CLV", f"{pick.get('RVOL')}x | {pick.get('ADX (14)')} | {pick.get('CLV')}")

                    st.divider()
                    pick_side = str(pick.get("Side", "LONG" if float(pick.get("CLV", 0)) >= 0 else "SHORT"))
                    pick_entry = float(pick.get("Entry Price", pick["LTP"]))
                    pick_ltp = float(pick["LTP"])
                    pick_sl = float(pick["Stop Loss"])
                    pick_tgt = float(pick["Target Price"])
                    pick_qty = int(pick["Qty (Shares)"])

                    # Auto-detect if entry is immediate (LONG/SHORT) or waiting for trigger (PENDING)
                    is_pending = (
                        (not market_open)
                        or (pick_side == "LONG" and pick_ltp < pick_entry * 0.999)
                        or (pick_side == "SHORT" and pick_ltp > pick_entry * 1.001)
                    )

                    guard_side = f"PENDING {pick_side}" if is_pending else pick_side

                    g_btn_col, g_info_col = st.columns([2, 3])
                    with g_btn_col:
                        if st.button(
                            f"🛡️ Send {pick['Symbol']} ({guard_side}) to Position Guardian",
                            type="primary",
                            key=f"send_guard_{pick['Symbol']}",
                        ):
                            cur_positions, cur_sha = load_github_positions(gh_token)
                            updated_pos = [p for p in cur_positions if p["symbol"] != pick["Symbol"]]
                            updated_pos.append({
                                "symbol": pick["Symbol"],
                                "side": guard_side,
                                "entry": round(pick_entry, 2),
                                "ref_ltp": round(pick_ltp, 2),
                                "qty": pick_qty,
                                "sl": round(pick_sl, 2),
                                "target": round(pick_tgt, 2),
                                "added_at": get_ist_now().strftime("%d %b %Y %I:%M %p IST"),
                            })
                            ok, msg = save_github_positions(gh_token, updated_pos, cur_sha)
                            if ok:
                                st.success(f"✅ {pick['Symbol']} ({guard_side}) saved to Active Position Guardian! {msg}")
                                st.rerun()
                            else:
                                st.warning(msg)
                    with g_info_col:
                        st.caption(
                            f"**Auto-Mode:** `{guard_side}` | Entry: `₹{pick_entry:.2f}` | "
                            f"SL: `₹{pick_sl:.2f}` | Target: `₹{pick_tgt:.2f}` | Qty: `{pick_qty}`"
                        )
                else:
                    st.caption(
                        "🟢 Green = All-Clear Long (Index Aligned + RVOL + ADX ≥ 25 + CLV ≥ +0.40 + Clean News) | "
                        "🔴 Red = All-Clear Short | 🟠 Orange = Wait for Trigger or News Conflict"
                    )

if full_df.empty:
    st.warning("Market data temporarily unavailable. Click Refresh All Market Scans.")
else:
    breadth_df = compute_bottom_up_breadth(full_df)
    with st.expander("📊 Bottom-Up F&O Market Breadth & Sector Accumulation/Distribution", expanded=False):
        adv_c = int((full_df["Day Chg %"] > 0).sum())
        dec_c = int((full_df["Day Chg %"] < 0).sum())
        vwap_c = int((full_df["LTP"] > full_df["VWAP"]).sum())
        b1, b2, b3 = st.columns(3)
        b1.metric("F&O Advance / Decline", f"{adv_c} Adv / {dec_c} Dec", f"Ratio: {round(adv_c / max(dec_c, 1), 2)}")
        b2.metric("Above VWAP", f"{vwap_c} / {len(full_df)}", f"{round((vwap_c / len(full_df)) * 100, 1)}% Bullish")
        b3.metric("Top Sector", breadth_df.iloc[0]["Sector"], f"{breadth_df.iloc[0]['Avg_Chg_Pct']}% Avg")
        st.dataframe(breadth_df, width="stretch", hide_index=True)

    render_interactive_index_desk(
        full_df,
        index_df,
        market_open,
        min_rvol,
        min_atr,
        max_risk_rs,
        api_key,
        gh_token,
    )
                    
    tab_guard, tab_coil, tab_idx, tab_scalp, tab_intra, tab_swing, tab_short, tab_long = st.tabs([
        "🛡️ Active Position Guardian",
        "💥 Pre-Breakout Coil",
        "🏛️ Index & Constituents",
        f"⚡ Scalping ({custom_interval})",
        f"📈 Intraday ({custom_interval})",
        "🌊 Swing (3–15D)",
        "🎯 Short-Term (2–8W)",
        "💎 Long-Term (6M–3Y)"
    ])

    with tab_guard:
        st.subheader("🛡️ Active Position Guardian (Automated Profit-Locking & Exit Watchdog)")
        positions_list, file_sha = load_github_positions(gh_token)

        with st.expander("➕ Add / Update an Open Trade Position", expanded=True):
            p1, p2, p3, p4, p5, p6 = st.columns(6)
            p_sym = p1.selectbox("Stock Symbol", full_df["Symbol"].sort_values().tolist(), key="guard_sym")
            default_ltp = float(full_df[full_df["Symbol"] == p_sym]["LTP"].iloc[0])
            p_side = p2.selectbox("Direction", ["LONG", "SHORT", "PENDING LONG", "PENDING SHORT"], key="guard_side")
            p_entry = p3.number_input("Entry Price (₹)", min_value=1.0, value=default_ltp, step=0.5, key="guard_entry")
            p_qty = p4.number_input("Quantity", min_value=1, value=100, step=10, key="guard_qty")
            p_sl = p5.number_input("Initial Stop-Loss (₹)", min_value=1.0, value=round(default_ltp * (0.99 if "LONG" in p_side else 1.01), 2), step=0.5, key="guard_sl")
            p_target = p6.number_input("Expected Target (₹)", min_value=1.0, value=round(default_ltp * (1.02 if "LONG" in p_side else 0.98), 2), step=0.5, key="guard_tgt")

            if st.button("💾 Save & Start Watching Position", type="primary"):
                updated = [p for p in positions_list if p["symbol"] != p_sym]
                updated.append({
                    "symbol": p_sym, "side": p_side,
                    "entry": p_entry, "ref_ltp": default_ltp, "qty": p_qty, "sl": p_sl, "target": p_target,
                    "added_at": get_ist_now().strftime("%d %b %Y %I:%M %p IST")
                })

                ok, msg = save_github_positions(gh_token, updated, file_sha)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.warning(msg)

        if not positions_list:
            st.info("No open positions currently being watched. Add a trade above to start live Guardian tracking.")
        else:
            eval_rows = []
            for pos in positions_list:
                match_row = full_df[full_df["Symbol"] == pos["symbol"]]
                if not match_row.empty:
                    eval_rows.append(evaluate_active_position(pos, match_row.iloc[0], fast_ema))

            if eval_rows:
                eval_df = pd.DataFrame(eval_rows)
                st.dataframe(eval_df, width="stretch", hide_index=True)

                for _, er in eval_df.iterrows():
                    verdict = er["Guardian Verdict"]
                    if "EXIT NOW" in verdict or "EARLY EXIT" in verdict:
                        st.error(f"**{er['Symbol']} ({er['Side']}):** {verdict} | Live P&L: ₹{er['Live P&L (₹)']}")
                    elif "TARGET" in verdict or "IN PROFIT" in verdict:
                        st.success(f"**{er['Symbol']} ({er['Side']}):** {verdict} | Live P&L: ₹{er['Live P&L (₹)']}")
                    else:
                        st.info(f"**{er['Symbol']} ({er['Side']}):** {verdict} | Live P&L: ₹{er['Live P&L (₹)']}")

                g_col1, g_col2 = st.columns([2, 1])
                with g_col1:
                    watch_sym = st.selectbox("Inspect Guardian Chart", eval_df["Symbol"].tolist(), key="watch_chart_sym")
                with g_col2:
                    st.write("")
                    if st.button(f"🗑️ Remove / Close {watch_sym}"):
                        remaining = [p for p in positions_list if p["symbol"] != watch_sym]
                        save_github_positions(gh_token, remaining, file_sha)
                        st.rerun()

                w_eval = eval_df[eval_df["Symbol"] == watch_sym].iloc[0].to_dict()
                w_row = full_df[full_df["Symbol"] == watch_sym].iloc[0] 
                                      
    with tab_coil:
        st.subheader("💥 Institutional Pre-Breakout Coil Scanner (Stocks About to Shoot Either Side)")
        coil_df = full_df[full_df["Squeeze Score"] >= 45].sort_values(by=["Squeeze Score", "RVOL"], ascending=[False, False]).copy()
        if coil_df.empty:
            st.info("No extreme volatility squeeze coils detected right now.")
        else:
            coil_df["Long Breakout Trigger"] = np.maximum(coil_df["PDH"], coil_df["ORB High"]).round(2)
            coil_df["Short Breakdown Trigger"] = np.minimum(coil_df["PDL"], coil_df["ORB Low"]).round(2)
            st.dataframe(
                coil_df[["Symbol", "Sector", "LTP", "Squeeze Score", "Pre-Breakout Signal", "Long Breakout Trigger", "Short Breakdown Trigger", "VWAP", "RVOL", "ATR %"]],
                width="stretch", hide_index=True
            )

    with tab_idx:
        st.subheader("🏛️ Index & Constituent Stocks Explorer")
        selected_index = st.radio("Select Index:", list(INDICES.keys()), horizontal=True)
        idx_ticker = INDICES[selected_index]
        idx_meta = index_df[index_df["Index"] == selected_index].iloc[0].to_dict() if not index_df.empty and selected_index in index_df["Index"].values else None

        idx_chart_mode = st.selectbox(f"{selected_index} Chart Timeframe", ["Intraday (Custom Tick)", "Daily (Custom EMAs & SMA)"], key="idx_chart_mode")
        
        plot_custom_chart(
            idx_ticker, selected_index, idx_chart_mode, custom_interval,
            fast_ema, med_ema, slow_ema, lt_sma, row_meta=idx_meta
        ),
            

        const_tickers = INDEX_CONSTITUENTS[selected_index]
        const_df = full_df[full_df["Ticker"].isin(const_tickers)].sort_values(by="Day Chg %", ascending=False).reset_index(drop=True)
        st.markdown(f"#### All {len(const_df)} Constituent Stocks in **{selected_index}**")
        const_cols = [
            "Symbol", "LTP", "Day Chg %", "RVOL", "Bar Spike", "ATR %",
            "VWAP", f"Intraday EMA{fast_ema}", f"Daily EMA{med_ema}", f"Daily EMA{slow_ema}",
            "RSI (14)", "Pre-Breakout Signal", "Intra Setup"
        ]
        st.dataframe(const_df[const_cols], width="stretch", hide_index=True)

        if not const_df.empty:
            c_left, c_right = st.columns([1, 1])
            with c_left:
                picked_const_sym = st.selectbox(f"Inspect Chart of {selected_index} Stock", const_df["Symbol"].tolist(), key="const_sym_pick")
            with c_right:
                const_chart_mode = st.selectbox("Chart Mode", ["Intraday (Custom Tick)", "Daily (Custom EMAs & SMA)"], key="const_chart_mode")
            c_row = const_df[const_df["Symbol"] == picked_const_sym].iloc[0]
            
            plot_custom_chart(
                c_row["Ticker"], c_row["Symbol"], const_chart_mode, custom_interval,
                fast_ema, med_ema, slow_ema, lt_sma, row_meta=c_row.to_dict()
            ),
                

    with tab_scalp:
        scalp_df = full_df[full_df["Scalp Signal"] != "NONE"].copy()
        if scalp_df.empty:
            st.info(f"No extreme {custom_interval} volume spike scalps right now.")
        else:
            scalp_df["Scalp SL (0.5%)"] = np.where(scalp_df["Scalp Signal"].str.contains("BUY"), (scalp_df["LTP"] * 0.995).round(2), (scalp_df["LTP"] * 1.005).round(2))
            scalp_df["Target 1 (0.8%)"] = np.where(scalp_df["Scalp Signal"].str.contains("BUY"), (scalp_df["LTP"] * 1.008).round(2), (scalp_df["LTP"] * 0.992).round(2))
            scalp_df["MIS Qty"] = (max_risk_rs / (scalp_df["LTP"] * 0.005)).astype(int)
            st.dataframe(scalp_df[["Symbol", "Sector", "LTP", "Day Chg %", "Bar Spike", "RVOL", "VWAP", "Scalp SL (0.5%)", "Target 1 (0.8%)", "MIS Qty", "Scalp Signal"]], width="stretch", hide_index=True)
    with tab_intra:
        intra_df = full_df[(full_df["RVOL"] >= min_rvol) & (full_df["ATR %"] >= min_atr)].copy()
        if hide_invalidated and not intra_df.empty:
            intra_df = intra_df[~intra_df["Is_Invalidated"]].copy()

        risk_sh = (intra_df["LTP"] - intra_df["Suggested SL"]).abs().replace(0, np.nan)
        intra_df["MIS Qty"] = (max_risk_rs / risk_sh).fillna(0).astype(int)

        intra_cols = [
            "Symbol", "Sector", "LTP", "Day Chg %", "RVOL", "ATR %",
            "VWAP", "PDH", "PDL", "Suggested SL", "MIS Qty", "Intra Setup", "Invalidation Status"
        ]
        gainers_df = intra_df[intra_df["Day Chg %"] >= 0].sort_values(
            by=["Is_Invalidated", "RVOL"], ascending=[True, False]
        ).reset_index(drop=True)
        losers_df = intra_df[intra_df["Day Chg %"] < 0].sort_values(
            by=["Is_Invalidated", "RVOL"], ascending=[True, False]
        ).reset_index(drop=True)

        sub_g, sub_l = st.tabs([
            f"🟢 Top Gainers / Longs ({len(gainers_df)})",
            f"🔴 Top Losers / Shorts ({len(losers_df)})"
        ])
        with sub_g:
            st.dataframe(gainers_df[intra_cols], width="stretch", hide_index=True)
        with sub_l:
            st.dataframe(losers_df[intra_cols], width="stretch", hide_index=True)

    with tab_swing:
        swing_df = full_df[full_df["Swing Signal"] != "NONE"].sort_values(
            by="Daily Vol Ratio", ascending=False
        ).copy()
        if swing_df.empty:
            st.info("No stocks currently match strict Swing Breakout criteria.")
        else:
            is_buy = swing_df["Swing Signal"].str.contains("BUY")
            swing_df["Swing SL (1.5x ATR)"] = np.where(
                is_buy,
                (swing_df["LTP"] - 1.5 * swing_df["ATR Rs"]).round(2),
                (swing_df["LTP"] + 1.5 * swing_df["ATR Rs"]).round(2)
            )
            swing_df["Target 1 (1:2 R:R)"] = np.where(
                is_buy,
                (swing_df["LTP"] + 3.0 * swing_df["ATR Rs"]).round(2),
                (swing_df["LTP"] - 3.0 * swing_df["ATR Rs"]).round(2)
            )
            swing_df["CNC Qty"] = (max_risk_rs / (1.5 * swing_df["ATR Rs"]).replace(0, np.nan)).fillna(0).astype(int)
            st.dataframe(
                swing_df[[
                    "Symbol", "Sector", "LTP", "RSI (14)", f"Daily EMA{med_ema}",
                    f"Daily EMA{slow_ema}", "Daily Vol Ratio", "Swing SL (1.5x ATR)",
                    "Target 1 (1:2 R:R)", "CNC Qty", "Swing Signal"
                ]],
                width="stretch",
                hide_index=True
            )

    with tab_short:
        st_df = full_df[full_df["Short-Term Signal"] != "NONE"].sort_values(
            by="1M Ret %", ascending=False
        ).copy()
        if st_df.empty:
            st.info("No stocks currently match strict 52-Week High Positional criteria.")
        else:
            is_buy = st_df["Short-Term Signal"].str.contains("BUY")
            st_df[f"SL (EMA{slow_ema})"] = st_df[f"Daily EMA{slow_ema}"]
            st_df["Target (+12%)"] = np.where(
                is_buy,
                (st_df["LTP"] * 1.12).round(2),
                (st_df["LTP"] * 0.88).round(2)
            )
            risk_st = (st_df["LTP"] - st_df[f"SL (EMA{slow_ema})"]).abs().replace(0, np.nan)
            st_df["CNC Qty"] = (max_risk_rs / risk_st).fillna(0).astype(int)
            st.dataframe(
                st_df[[
                    "Symbol", "Sector", "LTP", "1M Ret %", "52W High", "Dist 52W %",
                    f"Daily EMA{slow_ema}", f"Daily SMA{lt_sma}", f"SL (EMA{slow_ema})",
                    "Target (+12%)", "CNC Qty", "Short-Term Signal"
                ]],
                width="stretch",
                hide_index=True
            )

    with tab_long:
        lt_df = full_df[full_df["Long-Term Signal"] != "NONE"].sort_values(
            by="6M Ret %", ascending=False
        ).copy()
        if lt_df.empty:
            st.info("No stocks currently meet long-term accumulation criteria.")
        else:
            lt_df["Accumulation Zone"] = (
                (lt_df[f"Daily EMA{slow_ema}"] * 0.99).round(2).astype(str)
                + " - "
                + lt_df["LTP"].astype(str)
            )
            lt_df["Thesis Invalidation"] = (lt_df[f"Daily SMA{lt_sma}"] * 0.97).round(2)
            st.dataframe(
                lt_df[[
                    "Symbol", "Sector", "LTP", "6M Ret %", f"Daily EMA{slow_ema}",
                    f"Daily SMA{lt_sma}", "RSI (14)", "Accumulation Zone",
                    "Thesis Invalidation", "Long-Term Signal"
                ]],
                width="stretch",
                hide_index=True
            )

    
    st.divider()
    st.subheader("🤖 Institutional Proprietary Desk AI Analyst")
    horizon_options = (
        "Pre-Breakout Coil (Big Moves Either Side)",
        f"Scalping ({custom_interval})",
        f"Intraday ({custom_interval})",
        "Swing Trading (3–15 Days)",
        "Short-Term Positional (2–8 Weeks)",
        "Long-Term Investment (6M–3Y)",
    )
    horizon_choice = st.selectbox(
        "Select Strategy Horizon for Institutional AI Analysis",
        options=horizon_options,
        key="desk_horizon_select"
    )
    num_picks = st.selectbox(
        "Number of Picks",
        options=(3, 5, 8, 10),
        index=1,
        key="desk_num_picks_select"
    )

    if st.button(f"Generate Institutional {horizon_choice} Analysis", type="primary", key="desk_generate_btn"):

        if not api_key:
            st.error("Please add your Gemini API key in Streamlit Secrets or the sidebar.")
        else:
            target_map = {
                "Pre-Breakout Coil (Big Moves Either Side)": coil_df if not coil_df.empty else intra_df,
                f"Scalping ({custom_interval})": scalp_df if not scalp_df.empty else intra_df,
                f"Intraday ({custom_interval})": pd.concat([gainers_df.head(5), losers_df.head(5)], ignore_index=True),
                "Swing Trading (3–15 Days)": swing_df if not swing_df.empty else full_df,
                "Short-Term Positional (2–8 Weeks)": st_df if not st_df.empty else full_df,
                "Long-Term Investment (6M–3Y)": lt_df if not lt_df.empty else full_df
            }
            with st.spinner(f"Running institutional order-flow & catalyst analysis for {horizon_choice}..."):
                report = run_institutional_gemini(
                    api_key, horizon_choice, index_df, breadth_df, target_map[horizon_choice],
                    custom_interval, fast_ema, med_ema, slow_ema, num_picks=num_picks
                )
                st.markdown(report)
                if not report.startswith("⚠️"):
                    ok, msg = save_github_snapshot(
                        st.secrets.get("GITHUB_TOKEN", ""),
                        {
                            "timestamp_ist": get_ist_now().strftime("%Y-%m-%d %H:%M:%S"),
                            "subject": "Market Desk",
                            "horizon": horizon_choice,
                            "report": report,
                        },
                    )
                    if ok:
                        cached_load_snapshots.clear()
                        st.success(msg)
                    else:
                        st.warning(msg)
    with st.expander("🎛️ Custom Parameter & Indicator Strategy Builder (Build Your Own Scan)", expanded=False):
        st.caption(
            "**Institutional Reference Guide:** "
            "`ADX > 20` (Trending, `> 25` Strong) • "
            "`CLV > +0.25` (Long) / `< -0.25` (Short) • "
            "`RVOL > 1.25x` (Surge `> 1.8x`) • "
            "`RSI > 55 & < 74` (Bull) / `< 45 & > 26` (Bear) • "
            "`Squeeze > 55` (BB/KC Coil)"
        )
        cs1, cs2, cs3, cs4 = st.columns(4)
        c_dir = cs1.selectbox(
            "Trade Bias (CLV > + or < -)",
            ["ANY (Long & Short)", "LONG Only (CLV > +)", "SHORT Only (CLV < -)"],
            help="LONG enforces CLV > +threshold; SHORT enforces CLV < -threshold.",
            key="cust_dir",
        )
        c_adx = cs2.slider(
            "Min ADX (14) [Ref: > 20 | A+ > 25]",
            0.0,
            50.0,
            20.0,
            1.0,
            help="ADX < 18 = Choppy/Avoid | ADX > 20 = Trending | ADX > 25 = Strong Institutional Trend",
            key="cust_adx",
        )
        c_clv = cs3.slider(
            "Min |CLV| [Long > +0.25 | Short < -0.25]",
            0.0,
            1.0,
            0.25,
            0.05,
            help="Close Location Value: > +0.25 bullish close (> +0.60 BTST) | < -0.25 bearish close (< -0.60 STBT)",
            key="cust_clv",
        )
        c_rvol = cs4.slider(
            "Min Intraday RVOL [Ref: > 1.25x]",
            0.0,
            5.0,
            1.25,
            0.05,
            help="Relative Volume: < 1.0x weak | > 1.25x institutional participation | > 1.80x volume surge",
            key="cust_rvol",
        )

        cs5, cs6, cs7, cs8 = st.columns(4)
        c_rsi = cs5.slider(
            "RSI (14) [Bull >55,<74 | Bear <45,>26]",
            0,
            100,
            (30, 75),
            help="Bullish momentum sweet spot: > 55 and < 74 | Bearish momentum: < 45 and > 26 | 45-55 = Neutral",
            key="cust_rsi",
        )
        c_dvol = cs6.slider(
            "Min Daily Vol Ratio [Ref: > 1.25x]",
            0.0,
            5.0,
            1.0,
            0.05,
            help="Today's daily volume vs 20D avg: > 1.25x confirms accumulation/distribution",
            key="cust_dvol",
        )
        c_sqz = cs7.slider(
            "Min Squeeze Score [Coil > 45 | A+ > 55]",
            0,
            100,
            0,
            5,
            help="Volatility Compression (BB inside KC + NR7 + Tight Range): > 45 Coiled | > 55 High-Conviction Coil",
            key="cust_sqz",
        )
        c_sort = cs8.selectbox(
            "Rank Results By",
            ["ADX (14)", "RVOL", "Daily Vol Ratio", "Squeeze Score", "Day Chg %"],
            key="cust_sort",
        )

        ma_rules = st.pills(
            "Mandatory Price & Moving Average Conditions (Optional):",
            options=[
                "Price > VWAP",
                "Price < VWAP",
                "Above PDH (Breakout)",
                "Below PDL (Breakdown)",
                f"Price > Daily EMA{med_ema}",
                f"EMA{med_ema} > EMA{slow_ema} > SMA{lt_sma}",
                "Within 5% of 52W High",
                "Exclude Invalidated / Traps",
            ],
            default=["Exclude Invalidated / Traps"],
            selection_mode="multi",
            key="cust_ma_rules",
        ) or list()

        st.session_state["custom_strategy_rules"] = (
            f"Direction={c_dir} | Min ADX={c_adx} | Min |CLV|={c_clv} | Min RVOL={c_rvol}x | "
            f"Min Daily Vol={c_dvol}x | RSI Range={c_rsi[0]}-{c_rsi[1]} | Min Squeeze={c_sqz} | "
            f"Mandatory Rules={', '.join(ma_rules) if ma_rules else 'None'}"
        )

        cdf = full_df.copy()
        if "LONG Only" in c_dir:
            cdf = cdf[cdf["CLV"] >= c_clv]
        elif "SHORT Only" in c_dir:
            cdf = cdf[cdf["CLV"] <= -c_clv]
        else:
            cdf = cdf[cdf["CLV"].abs() >= c_clv]

        cdf = cdf[
            (cdf["ADX (14)"] >= c_adx)
            & (cdf["RVOL"] >= c_rvol)
            & (cdf["Daily Vol Ratio"] >= c_dvol)
            & (cdf["RSI (14)"] >= c_rsi[0])
            & (cdf["RSI (14)"] <= c_rsi[1])
            & (cdf["Squeeze Score"] >= c_sqz)
        ]

        if "Price > VWAP" in ma_rules:
            cdf = cdf[cdf["LTP"] > cdf["VWAP"]]
        if "Price < VWAP" in ma_rules:
            cdf = cdf[cdf["LTP"] < cdf["VWAP"]]
        if "Above PDH (Breakout)" in ma_rules:
            cdf = cdf[cdf["LTP"] > cdf["PDH"]]
        if "Below PDL (Breakdown)" in ma_rules:
            cdf = cdf[cdf["LTP"] < cdf["PDL"]]
        if f"Price > Daily EMA{med_ema}" in ma_rules:
            cdf = cdf[cdf["LTP"] > cdf[f"Daily EMA{med_ema}"]]
        if f"EMA{med_ema} > EMA{slow_ema} > SMA{lt_sma}" in ma_rules:
            cdf = cdf[(cdf[f"Daily EMA{med_ema}"] > cdf[f"Daily EMA{slow_ema}"]) & (cdf[f"Daily EMA{slow_ema}"] > cdf[f"Daily SMA{lt_sma}"])]
        if "Within 5% of 52W High" in ma_rules:
            cdf = cdf[cdf["Dist 52W %"] >= -5.0]
        if "Exclude Invalidated / Traps" in ma_rules and "Is_Invalidated" in cdf.columns:
            cdf = cdf[~cdf["Is_Invalidated"]]

        cdf = cdf.sort_values(by=c_sort, ascending=False)
        st.markdown(f"**Matching Stocks:** `{len(cdf)}` found")
        if cdf.empty:
            st.info("No stocks match your custom filter combination right now. Try relaxing ADX, RVOL, or MA rules.")
        else:
            show_cols = [
                "Symbol", "Sector", "LTP", "Day Chg %", "ADX (14)", "CLV", "Daily CLV",
                "RVOL", "Daily Vol Ratio", "RSI (14)", "Squeeze Score",
                "Entry Price", "Stop Loss", "Target Price", "R:R", "Qty (Shares)", "Invalidation Status"
            ]
            st.dataframe(cdf[[c for c in show_cols if c in cdf.columns]], width="stretch", hide_index=True)

u1, u2, u3 = st.columns([1.3, 1.3, 1.2])
with u1:
    default_syms = sorted([t.replace(".NS", "") for t in fno_list])
    avail_syms = (
        full_df["Symbol"].sort_values().tolist()
        if (not full_df.empty and "Symbol" in full_df.columns)
        else default_syms
    )
    u_sym = st.selectbox("Select F&O Stock", avail_syms, key="univ_sym")

with u2:
    custom_typed_sym = (
        st.text_input(
            "Or Type Any NSE Ticker (Optional)",
            value="",
            placeholder="e.g. IRFC, KPITTECH, MAZDOCK",
            key="univ_custom_sym",
        )
        .strip()
        .upper()
        .replace(".NS", "")
    )

with u3:
    u_mode = st.selectbox(
        "Chart Timeframe",
        ["Intraday (Custom Tick)", "Daily (Custom EMAs & SMA)"],
        key="univ_mode",
    )

active_sym = custom_typed_sym if custom_typed_sym else u_sym
active_ticker = f"{active_sym}.NS"

# --- Single-Stock Instant Institutional Metrics Card ---
@st.cache_data(ttl=180)
def fetch_single_stock_inst_metrics(tkr, itv):
    try:
        df_d = yf.download(tkr, period="6mo", interval="1d", progress=False)
        df_i = yf.download(tkr, period=get_period_for_interval(itv), interval=itv, progress=False)
        if isinstance(df_d.columns, pd.MultiIndex):
            df_d.columns = df_d.columns.get_level_values(0)
        if isinstance(df_i.columns, pd.MultiIndex):
            df_i.columns = df_i.columns.get_level_values(0)
        if df_d.empty or len(df_d) < 30 or df_i.empty:
            return None

        close_d, high_d, low_d = df_d["Close"], df_d["High"], df_d["Low"]
        _, pdh, pdl, pdc = get_prev_day_ohlc(df_d)
        adx_val = round(float(compute_adx(high_d, low_d, close_d, 14).iloc[-1]), 1)
        if pd.isna(adx_val):
            adx_val = 0.0

        avg_vol_20d = float(df_d["Volume"].iloc[-21:-1].mean())
        d_vol_rat = round(float(df_d["Volume"].iloc[-1]) / avg_vol_20d, 2) if avg_vol_20d > 0 else 1.0

        latest_dt = df_i.index[-1].date()
        t_df = df_i[df_i.index.date == latest_dt].copy()
        if len(t_df) < 2:
            t_df = df_i.iloc[-20:].copy()

        ltp_v = round(float(t_df["Close"].iloc[-1]), 2)
        chg_v = round(((ltp_v - pdc) / max(pdc, 1)) * 100, 2)
        clv_i = round(float(compute_clv(float(t_df["High"].iloc[-1]), float(t_df["Low"].iloc[-1]), ltp_v)), 2)
        clv_d = round(float(compute_clv(float(high_d.iloc[-1]), float(low_d.iloc[-1]), ltp_v)), 2)

        tp_i = (t_df["High"] + t_df["Low"] + t_df["Close"]) / 3.0
        vwap_v = float((tp_i * t_df["Volume"]).cumsum().iloc[-1] / max(float(t_df["Volume"].cumsum().iloc[-1]), 1.0))

        bars_el = len(t_df)
        past_dts = sorted(list(set(df_i.index.date)))[:-1]
        p_vols = [
            float(df_i[df_i.index.date == d]["Volume"].iloc[:bars_el].sum())
            for d in past_dts[-4:]
            if len(df_i[df_i.index.date == d]) >= bars_el
        ]
        rvol_v = round(float(t_df["Volume"].sum()) / max(float(np.mean(p_vols)), 1.0), 2) if p_vols else 1.0

        orb_b = get_orb_bars_count(itv)
        orb_h = float(t_df["High"].iloc[:orb_b].max())
        orb_l = float(t_df["Low"].iloc[:orb_b].min())
        tr_d = pd.concat([high_d - low_d, (high_d - close_d.shift()).abs(), (low_d - close_d.shift()).abs()], axis=1).max(axis=1)
        atr_p = (float(tr_d.rolling(14).mean().iloc[-1]) / max(pdc, 1)) * 100
        inv_st, is_inv = detect_invalidation_status(t_df, ltp_v, vwap_v, pdh, pdl, orb_h, orb_l, chg_v, atr_p)

        ema20_d = float(close_d.ewm(span=20, adjust=False).mean().iloc[-1])
        if is_inv:
            move_sig = f"⚠️ CAUTION ({inv_st}) — Wait for Structure"
        elif adx_val >= 25 and clv_i >= 0.30 and ltp_v > vwap_v and ltp_v > ema20_d:
            move_sig = "🚀 STRONG BULLISH TREND — Continuation / Breakout"
        elif adx_val >= 25 and clv_i <= -0.30 and ltp_v < vwap_v and ltp_v < ema20_d:
            move_sig = "🔻 STRONG BEARISH TREND — Breakdown / Sell Rallies"
        elif adx_val >= 20 and ltp_v > vwap_v:
            move_sig = "📈 MODERATE BULLISH — Hold Above VWAP"
        elif adx_val >= 20 and ltp_v < vwap_v:
            move_sig = "📉 MODERATE BEARISH — Weak Below VWAP"
        else:
            move_sig = "⏸️ CHOPPY / RANGE-BOUND — Avoid Trend Entries"

        return {
            "LTP": ltp_v,
            "Chg": chg_v,
            "ADX": adx_val,
            "CLV": clv_i,
            "D_CLV": clv_d,
            "RVOL": rvol_v,
            "D_Vol": d_vol_rat,
            "Inv": inv_st,
            "Move": move_sig,
        }
    except Exception:
        return None

u_row_meta = None
if not full_df.empty and "Symbol" in full_df.columns and active_sym in full_df["Symbol"].values:
    u_row = full_df[full_df["Symbol"] == active_sym].iloc[0]
    u_row_meta = u_row.to_dict()
    m_ltp, m_chg = u_row["LTP"], u_row["Day Chg %"]
    m_adx, m_clv, m_dclv = u_row["ADX (14)"], u_row["CLV"], u_row["Daily CLV"]
    m_rvol, m_dvol, m_inv = u_row["RVOL"], u_row["Daily Vol Ratio"], u_row["Invalidation Status"]
    m_move = f"{u_row['Intra Setup']} | {u_row.get('Tomorrow Setup', 'NONE')}"
else:
    live_m = fetch_single_stock_inst_metrics(active_ticker, custom_interval)
    if live_m:
        m_ltp, m_chg = live_m["LTP"], live_m["Chg"]
        m_adx, m_clv, m_dclv = live_m["ADX"], live_m["CLV"], live_m["D_CLV"]
        m_rvol, m_dvol, m_inv = live_m["RVOL"], live_m["D_Vol"], live_m["Inv"]
        m_move = live_m["Move"]
    else:
        m_ltp = None

if m_ltp is not None:
    with st.container(border=True):
        st.markdown(f"#### 🏛️ Instant Institutional Metrics: **{active_sym}** (`₹{m_ltp:,.2f}` | `{m_chg:+.2f}%`) — **{m_move}**")
        ic1, ic2, ic3, ic4, ic5, ic6 = st.columns(6)
        ic1.metric(
            "ADX (14) Trend",
            f"{m_adx}",
            "Strong ≥25 | Trend ≥20" if m_adx >= 20 else "Choppy (<20 Ref)",
            delta_color="normal" if m_adx >= 20 else "off",
        )
        ic2.metric(
            "Intraday CLV",
            f"{m_clv:+.2f}",
            "Bull ≥+0.25 | Bear ≤-0.25" if abs(m_clv) >= 0.25 else "Neutral (±0.25 Ref)",
            delta_color="normal" if m_clv >= 0.25 else ("inverse" if m_clv <= -0.25 else "off"),
        )
        ic3.metric(
            "Daily CLV",
            f"{m_dclv:+.2f}",
            "BTST ≥+0.60 | STBT ≤-0.60" if abs(m_dclv) >= 0.60 else "Ref: ±0.40 / ±0.60",
            delta_color="normal" if m_dclv >= 0.40 else ("inverse" if m_dclv <= -0.40 else "off"),
        )
        ic4.metric(
            "Intraday RVOL",
            f"{m_rvol}x",
            "Active ≥1.25x Ref" if m_rvol >= 1.25 else "Low Vol (<1.25x Ref)",
            delta_color="normal" if m_rvol >= 1.25 else "off",
        )
        ic5.metric(
            "Daily Vol Ratio",
            f"{m_dvol}x",
            "Inst. Surge ≥1.25x" if m_dvol >= 1.25 else "Normal (<1.25x Ref)",
            delta_color="normal" if m_dvol >= 1.25 else "off",
        )
        ic6.metric(
            "Structure Status",
            "CLEAN" if "VALID" in str(m_inv).upper() or "CLEAR" in str(m_inv).upper() else "WARNING",
            str(m_inv)[:28],
            delta_color="normal" if "VALID" in str(m_inv).upper() or "CLEAR" in str(m_inv).upper() else "inverse",
        )

    plot_custom_chart(
        active_ticker, active_sym, u_mode, custom_interval,
        fast_ema, med_ema, slow_ema, lt_sma, row_meta=u_row_meta
    )
else:
    st.warning(f"Could not fetch live metrics for `{active_sym}`. Verify the exact NSE symbol.")
st.divider()
@st.cache_data(ttl=60)
def cached_load_snapshots(gh_token):
    return load_github_snapshots(gh_token)

with st.expander("📜 Saved Research Snapshots (Now vs. Then Comparison & Live Performance)", expanded=False):
    saved_snaps, _, snap_err = cached_load_snapshots(st.secrets.get("GITHUB_TOKEN", ""))
    if snap_err:
        st.error(snap_err)

    if not saved_snaps:
        st.info("No saved research snapshots yet. Generate an AI report in any section to save your first snapshot.")
    else:
        st.caption(f"Total Saved Snapshots: {len(saved_snaps)}")
        rev_snaps = list(reversed(saved_snaps))
        options = [
            f"{i+1}. {s.get('timestamp_ist', 'Unknown')} | {s.get('subject', 'Market Desk')} — {s.get('horizon', 'General')}"
            for i, s in enumerate(rev_snaps)
        ]

        def render_snapshot_card(snap_obj):
            sym_tag = snap_obj.get("symbol")
            entry_ltp = snap_obj.get("ltp_at_call")
            if sym_tag and entry_ltp:
                if sym_tag and entry_ltp and not full_df.empty and "Symbol" in full_df.columns:
                    live_match = full_df[full_df["Symbol"] == sym_tag]
                    if not live_match.empty:
                        curr_ltp = float(live_match["LTP"].iloc[0])
                        chg_since = round(((curr_ltp - float(entry_ltp)) / float(entry_ltp)) * 100, 2)
                        st.metric(
                            label=f"{sym_tag} Performance Since Report",
                            value=f"₹{curr_ltp:,.2f} (Now)",
                            delta=f"{chg_since}% vs ₹{entry_ltp} (Then)"
                        )
            st.markdown(snap_obj.get("report", ""))

        col_a, col_b = st.columns(2)
        with col_a:
            sel_now = st.selectbox("Select Snapshot A (Latest / Now)", options, index=0, key="snap_now")
            render_snapshot_card(rev_snaps[options.index(sel_now)])
        with col_b:
            default_then = 1 if len(options) > 1 else 0
            sel_then = st.selectbox("Select Snapshot B (Previous / Then)", options, index=default_then, key="snap_then")
            render_snapshot_card(rev_snaps[options.index(sel_then)])
st.divider()

st.subheader("🔎 Universal Any-Stock Institutional AI Audit & Multibagger Radar")

u_tab1, u_tab2 = st.tabs([
    "🎯 Audit Any NSE Stock (All Horizons)",
    "🏆 Institutional 'Strong Buy' & Multibagger Radar"
])

with u_tab1:
    ua1, ua2, ua3 = st.columns([1.5, 1.5, 1.2])
    any_sym = ua1.text_input("Enter Any NSE Symbol (e.g., IRFC, KPITTECH, SUZLON, TATAPOWER)", value="BEL").strip().upper().replace(".NS", "")
    any_horizon = ua2.selectbox(
        "Select Strategy Horizon",
        ["Scalping", "Intraday", "Swing (3–15D)", "Short-Term (2–8W)", "Long-Term (6M–3Y)"],
        key="any_stock_horizon"
    )
    any_side = ua3.selectbox("Trade Bias", ["LONG / BUY", "SHORT / SELL"], key="any_stock_side")
    use_custom_rules = st.checkbox(
        "🎛️ Enforce My Custom Strategy Builder Rules in This AI Audit",
        value=True,
        key="audit_use_custom",
    )

    if st.button(f"🧠 Run Institutional & Stalwarts Audit on {any_sym}", type="primary", key="run_any_audit"):
        if not api_key:
            st.error("Please add your Gemini API key in Streamlit Secrets or the sidebar.")
        elif not any_sym:
            st.warning("Please enter a valid NSE stock symbol.")
        else:
            with st.spinner(f"Fetching live OHLCV, institutional targets & market stalwarts' view for {any_sym}..."):
                tkr = f"{any_sym}.NS"
                df_d = yf.download(tkr, period="1y", interval="1d", progress=False)
                df_i = yf.download(tkr, period="5d", interval=custom_interval, progress=False)
                if isinstance(df_d.columns, pd.MultiIndex):
                    df_d.columns = df_d.columns.get_level_values(0)
                if isinstance(df_i.columns, pd.MultiIndex):
                    df_i.columns = df_i.columns.get_level_values(0)

                if df_d.empty or len(df_d) < 30:
                    st.error(f"Could not fetch NSE data for `{any_sym}`. Verify the exact NSE ticker symbol.")
                else:
                    ltp_a = round(float(df_i["Close"].iloc[-1]) if not df_i.empty else float(df_d["Close"].iloc[-1]), 2)
                    _, pdh_raw, pdl_raw, _ = get_prev_day_ohlc(df_d)
                    pdh_a = round(pdh_raw, 2)
                    pdl_a = round(pdl_raw, 2)
                    ema20_a = round(float(df_d["Close"].ewm(span=med_ema, adjust=False).mean().iloc[-1]), 2)
                    ema50_a = round(float(df_d["Close"].ewm(span=slow_ema, adjust=False).mean().iloc[-1]), 2)
                    sma200_a = round(float(df_d["Close"].rolling(lt_sma).mean().iloc[-1]), 2) if len(df_d) >= lt_sma else ema50_a
                    rsi_a = round(float(compute_rsi(df_d["Close"], 14).iloc[-1]), 1)
                    h52_a = round(float(df_d["High"].max()), 2)

                    tr_a = pd.concat([
                        df_d["High"] - df_d["Low"],
                        (df_d["High"] - df_d["Close"].shift()).abs(),
                        (df_d["Low"] - df_d["Close"].shift()).abs()
                    ], axis=1).max(axis=1)
                    atr_a = round(float(tr_a.rolling(14).mean().iloc[-1]), 2)

                    inst_headlines = fetch_stock_news(
                        f"{any_sym} NSE stock brokerage target upgrade FII DII institutional buy", max_items=6
                    )
                    curr_dt_str = get_ist_now().strftime("%d %B %Y")
                    curr_yr = get_ist_now().year
                    inst_headlines = fetch_stock_news(
                        f"{any_sym} NSE stock brokerage target upgrade FII DII institutional buy {curr_yr}", max_items=6
                    )

                    any_prompt = (
                        f"Current Date: {curr_dt_str} (Year {curr_yr}).\n"
                        f"You are a Multi-Institutional Equity Research & Execution Desk synthesizing live technicals with consensus views across top Indian & global brokerages (Motilal Oswal, ICICI Direct, Kotak, Axis, Jefferies, Morgan Stanley), mutual funds, and market stalwarts.\n"
                        f"STRICT RULE: Anchor ALL dates, prices, targets, and catalysts strictly to {curr_dt_str} ({curr_yr}) live data below. Never output 2023/2024 dates or fictional single-firm memos.\n\n"
                        f"Deliver a comprehensive **{any_horizon}** ({any_side}) trade & investment audit for **{any_sym}** (NSE):\n"
                        f"- Live CMP ({curr_dt_str}): ₹{ltp_a} | 52W High: ₹{h52_a} | PDH: ₹{pdh_a} | PDL: ₹{pdl_a}\n"
                        f"- Moving Averages: Daily EMA{med_ema}=₹{ema20_a}, EMA{slow_ema}=₹{ema50_a}, SMA{lt_sma}=₹{sma200_a} | RSI(14)={rsi_a} | ATR(14)=₹{atr_a}\n"
                        f"- User Capital: ₹{capital:,.0f} | Max Risk/Trade: ₹{max_risk_rs:,.0f} ({risk_pct}%)\n"
                        f"- User's Custom Indicator Checklist: {st.session_state.get('custom_strategy_rules', 'Default Institutional') if use_custom_rules else 'Standard Multi-Factor'}\n"
                        f"- DUAL-LAYER AUDIT REQUIREMENT: First provide a 'Custom Strategy Scorecard' grading each user rule PASS/FAIL. Second, provide an 'Independent Institutional & News Audit' that evaluates brokerage consensus, FII/DII flows, news catalysts, and higher-timeframe structure independently—explicitly warning if external risks contradict the user's custom rules.\n"
                        f"- Live {curr_yr} Brokerage, Institutional & Market Stalwarts News:\n{inst_headlines}\n\n"
                        f"Provide a structured, high-conviction report:\n"
                        f"1. **{curr_yr} Multi-Institutional & Market Stalwarts Consensus:** Brokerage ratings, target prices, FII/DII or fund house positioning, and fundamental catalysts.\n"
                        f"2. **Exact {any_horizon} Entry Trigger (₹):** Ideal breakout or pullback entry zone.\n"
                        f"3. **Structural Stop-Loss & Trailing Rule (₹):** Exact stop-loss level and whether to use intraday or close-only trailing.\n"
                        f"4. **Profit Target 1 & Target 2 (₹) + Position Size:** Exact rupee targets based on liquidity zones & ATR, plus recommended share quantity for ₹{max_risk_rs:,.0f} max risk."
                    )

                    clean_k = api_key.strip().strip('"').strip("'")
                    try:
                        vc = genai.Client(api_key=clean_k)
                        res_text = vc.models.generate_content(model="gemini-3.5-flash-lite", contents=any_prompt).text
                    except Exception as e:
                        res_text = call_gemini_safe(api_key, any_prompt)
                    st.markdown(res_text)
                    if not res_text.startswith("⚠️"):
                        ok_a, msg_a = save_github_snapshot(
                            st.secrets.get("GITHUB_TOKEN", ""),
                            {
                                "timestamp_ist": get_ist_now().strftime("%Y-%m-%d %H:%M:%S"),
                                "subject": f"{any_sym} ({any_side})",
                                "symbol": any_sym,
                                "ltp_at_call": ltp_a,
                                "horizon": any_horizon,
                                "report": res_text,
                            },
                        )
                        if ok_a:
                            cached_load_snapshots.clear()
                            st.success(msg_a)



                    
with u_tab2:
    r1, r2 = st.columns([2, 1])
    radar_horizon = r1.selectbox(
        "Select Strategy & Institutional Recommendation Horizon",
        [
            "Intraday & Scalping Momentum (High-Beta All NSE)",
            "Swing & Short-Term Positional (Strong Buy Consensus)",
            "Long-Term Wealth Compounders (1–3 Years Institutional Favorites)",
            "High-Conviction Multibagger Candidates (3–5 Years All NSE)"
        ],
        key="radar_cat"
    )
    r2.write("")
    if r2.button("🚀 Scan All NSE Stocks & Multi-Institutional Consensus", type="primary", key="run_radar_btn"):
        if not api_key:
            st.error("Please add your Gemini API key in Streamlit Secrets or the sidebar.")
        else:
            with st.spinner(f"Scanning broader NSE universe (Beyond F&O) & 2026 institutional consensus for {radar_horizon}..."):
                curr_yr = get_ist_now().year
                macro_news = fetch_stock_news(
                    f"NSE India stocks strong buy brokerage target upgrade FII DII {curr_yr}", max_items=8
                )

                # Broader NSE Beyond-F&O Midcap/Smallcap + High-Momentum Basket
                beyond_fno = [
                    "IRFC.NS", "RVNL.NS", "SUZLON.NS", "KPITTECH.NS", "TATAPOWER.NS",
                    "MAZDOCK.NS", "COCHINSHIP.NS", "IREDA.NS", "HUDCO.NS", "NBCC.NS",
                    "SJVN.NS", "NHPC.NS", "ETERNAL.NS", "PAYTM.NS", "POLICYBZR.NS",
                    "JIOFIN.NS", "ADANIPOWER.NS", "TATAELXSI.NS", "DIXON.NS", "KAYNES.NS",
                    "CDSL.NS", "BSE.NS", "ANGELONE.NS", "MCX.NS", "VBL.NS"
                ]
                existing_tickers = set(full_df["Ticker"].values) if (not full_df.empty and "Ticker" in full_df.columns) else set()
                extra_tickers = [t for t in beyond_fno if t not in existing_tickers]
                extra_rows = []
                if extra_tickers:
                    ex_d = yf.download(extra_tickers, period="6mo", interval="1d", group_by="ticker", progress=False, threads=True)
                    for t in extra_tickers:
                        try:
                            d = ex_d[t].dropna(how="all")
                            if len(d) < 60:
                                continue
                            ltp_e = round(float(d["Close"].iloc[-1]), 2)
                            ema50_e = round(float(d["Close"].ewm(span=50, adjust=False).mean().iloc[-1]), 2)
                            ret1m_e = round(((ltp_e - float(d["Close"].iloc[-22])) / float(d["Close"].iloc[-22])) * 100, 2)
                            ret6m_e = round(((ltp_e - float(d["Close"].iloc[-120])) / float(d["Close"].iloc[-120])) * 100, 2)
                            v_rat_e = round(float(d["Volume"].iloc[-1]) / max(float(d["Volume"].iloc[-21:-1].mean()), 1), 2)
                            extra_rows.append({
                                "Symbol": t.replace(".NS", ""), "Sector": "NSE Mid/SmallCap",
                                "LTP": ltp_e, "1M Ret %": ret1m_e, "6M Ret %": ret6m_e,
                                "RSI (14)": round(float(compute_rsi(d["Close"], 14).iloc[-1]), 1),
                                "Daily EMA50": ema50_e, "Daily Vol Ratio": v_rat_e
                            })
                        except Exception:
                            continue

                base_cols = ["Symbol", "Sector", "LTP", "1M Ret %", "6M Ret %", "RSI (14)", f"Daily EMA{slow_ema}", "Daily Vol Ratio"]
                if not full_df.empty and all(c in full_df.columns for c in base_cols):
                    base_df = full_df[base_cols].rename(columns={f"Daily EMA{slow_ema}": "Daily EMA50"})
                    combined_df = pd.concat([base_df, pd.DataFrame(extra_rows)], ignore_index=True)
                else:
                    combined_df = pd.DataFrame(extra_rows)
                    
                sort_col = "Daily Vol Ratio" if "Intraday" in radar_horizon else "6M Ret %"
                top_quant = combined_df.sort_values(by=[sort_col, "1M Ret %"], ascending=[False, False]).head(18)
                quant_summary = top_quant.to_string(index=False)

                radar_prompt = (
                    f"Current Date: {get_ist_now().strftime('%d %B %Y')} (Year {curr_yr}).\n"
                    f"You are an Institutional Equity Research Aggregator synthesizing consensus across top domestic & global brokerages (Motilal Oswal, ICICI Direct, Jefferies, Morgan Stanley, Kotak, Axis), mutual fund holdings, and market stalwarts.\n"
                    f"Screen and recommend the Top 6 NSE stocks (mix of F&O and Beyond-F&O Midcap/Smallcap leaders) for: **{radar_horizon}**.\n\n"
                    f"STRICT RULES:\n"
                    f"- Anchor ALL prices, targets, and catalysts strictly to {curr_yr} live market data below. Ignore any outdated 2023/2024 target prices.\n"
                    f"- Do NOT attribute recommendations to a single fictional CIO; synthesize multi-institutional consensus.\n\n"
                    f"LIVE {curr_yr} NSE TECHNICAL & VOLUME LEADERS (F&O + BEYOND-F&O):\n{quant_summary}\n\n"
                    f"RECENT {curr_yr} INSTITUTIONAL BROKERAGE & FII/DII HEADLINES:\n{macro_news}\n\n"
                    f"Deliver a structured Markdown table and concise breakdown for each Top 6 Stock:\n"
                    f"1. **Stock & Segment** (F&O or Beyond-F&O) + **Multi-Institutional Consensus** (`STRONG BUY` / `ACCUMULATE`)\n"
                    f"2. **{curr_yr} Institutional & Stalwarts Thesis:** Brokerage upgrades, FII/mutual fund accumulation, earnings/order-book visibility, and volume confirmation.\n"
                    f"3. **Exact Entry Trigger (₹)** for {radar_horizon}\n"
                    f"4. **Stop-Loss / Invalidation (₹)**\n"
                    f"5. **{curr_yr} Target Price (₹) & Expected Upside (%)**"
                )

                clean_k = api_key.strip().strip('"').strip("'")
                try:
                    vc = genai.Client(api_key=clean_k)
                    radar_out = vc.models.generate_content(model="gemini-3.5-flash-lite", contents=radar_prompt).text
                except Exception as e:
                    radar_out = call_gemini_safe(api_key, radar_prompt)
                st.markdown(radar_out)
                if not radar_out.startswith("⚠️"):
                    ok_r, msg_r = save_github_snapshot(
                        st.secrets.get("GITHUB_TOKEN", ""),
                        {
                            "timestamp_ist": get_ist_now().strftime("%Y-%m-%d %H:%M:%S"),
                            "subject": "All-NSE Radar",
                            "horizon": radar_horizon,
                            "report": radar_out,
                        },
                    )
                    if ok_r:
                        cached_load_snapshots.clear()
                        st.success(msg_r)


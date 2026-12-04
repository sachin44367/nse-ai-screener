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
    url = "https://" + f"github.com{GITHUB_REPO}/contents/{POSITIONS_PATH}"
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
    url = "https://" + f"github.com{GITHUB_REPO}/contents/{POSITIONS_PATH}"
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
                pdc = float(df_d["Close"].iloc[-2])
                pdh = float(df_d["High"].iloc[-2])
                pdl = float(df_d["Low"].iloc[-2])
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
def scan_institutional_engine(tickers, interval, fast_ema, med_ema, slow_ema, lt_sma):
    rows = []
    period_i = get_period_for_interval(interval)
    orb_bars = get_orb_bars_count(interval)

    data_d = yf.download(tickers, period="1y", interval="1d", group_by="ticker", progress=False, threads=True)
    data_i = yf.download(tickers, period=period_i, interval=interval, group_by="ticker", progress=False, threads=True)

    for ticker in tickers:
        try:
            df_d = data_d[ticker].dropna(how="all") if len(tickers) > 1 else data_d
            df_i = data_i[ticker].dropna(how="all") if len(tickers) > 1 else data_i
            if len(df_d) < 60 or df_i.empty:
                continue

            close_d = df_d["Close"]
            high_d = df_d["High"]
            low_d = df_d["Low"]

            pdc = float(close_d.iloc[-2])
            pdh = float(high_d.iloc[-2])
            pdl = float(low_d.iloc[-2])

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
            tp = (today_df["High"] + today_df["Low"] + today_df["Close"]) / 3
            cum_vol = today_df["Volume"].cumsum()
            if float(cum_vol.iloc[-1]) == 0:
                continue
            vwap = float((tp * today_df["Volume"]).cumsum().iloc[-1] / cum_vol.iloc[-1])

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
                if ltp > pdh and ltp > vwap and ltp > orb_high:
                    intra_setup = "A+ LONG (PDH+ORB+VWAP)"
                    sl_level = max(pdh, vwap) * 0.997
                elif ltp > vwap and ltp > i_fast_ema:
                    intra_setup = f"TREND LONG (>VWAP & EMA{fast_ema})"
                    sl_level = vwap * 0.996
                else:
                    intra_setup = "WATCH LONG"
                    sl_level = vwap * 0.996
            else:
                if ltp < pdl and ltp < vwap and ltp < orb_low:
                    intra_setup = "A+ SHORT (PDL+ORB+VWAP)"
                    sl_level = min(pdl, vwap) * 1.003
                elif ltp < vwap and ltp < i_fast_ema:
                    intra_setup = f"TREND SHORT (<VWAP & EMA{fast_ema})"
                    sl_level = vwap * 1.004
                else:
                    intra_setup = "WATCH SHORT"
                    sl_level = vwap * 1.004

            if vol_spike >= 2.0 and ltp > vwap and ltp > i_fast_ema:
                scalp_sig = f"SCALP BUY ({interval} Spike + >EMA{fast_ema})"
            elif vol_spike >= 2.0 and ltp < vwap and ltp < i_fast_ema:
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
                "Long-Term Signal": long_term_sig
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
    atr_rs = float(row["ATR Rs"])
    rvol = float(row["RVOL"])

    entry = float(pos["entry"])
    init_sl = float(pos["sl"])
    target = float(pos["target"])
    qty = int(pos["qty"])
    side = pos["side"]

    if side == "LONG":
        pnl_rs = round((ltp - entry) * qty, 2)
        pnl_pct = round(((ltp - entry) / entry) * 100, 2)
        init_risk = max(entry - init_sl, entry * 0.003)
        r_multiple = round((ltp - entry) / init_risk, 2)

        if r_multiple >= 1.5:
            suggested_sl = round(max(init_sl, entry + 0.5 * init_risk, min(vwap, ema_f) * 0.998), 2)
        elif r_multiple >= 0.8:
            suggested_sl = round(max(init_sl, entry, vwap * 0.997), 2)
        else:
            suggested_sl = round(max(init_sl, vwap * 0.996), 2)

        if ltp <= init_sl:
            action = "🚨 EXIT NOW: Hard Stop-Loss Hit"
            revised_target = target
        elif r_multiple >= 0.8 and ltp < suggested_sl:
            action = "🛡️ EXIT NOW (PROFIT SAVE): Trailing Stop Breached"
            revised_target = target
        elif ltp < vwap and ltp < ema_f and pnl_rs < 0:
            action = "⚠️ EARLY EXIT WARNING: Lost VWAP & Fast EMA"
            revised_target = target
        elif ltp >= target:
            if rvol >= 1.4 and ltp > vwap and ltp > ema_f:
                revised_target = round(ltp + 0.75 * atr_rs, 2)
                action = f"🚀 TARGET HIT + STRONG MOMENTUM: Book 60%, Trail SL to ₹{suggested_sl} & Revise Target to ₹{revised_target}"
            else:
                revised_target = target
                action = "🎯 TARGET REACHED (Momentum Slowing): Book 100% Profit Now"
        elif r_multiple >= 1.0:
            revised_target = round(max(target, ltp + 0.6 * atr_rs), 2)
            action = f"✅ IN PROFIT (+{r_multiple}R): Trail SL up to ₹{suggested_sl} to lock gains"
        else:
            revised_target = target
            action = f"⏳ HOLD TRADE: Structure intact above VWAP (₹{vwap})"
    else:
        pnl_rs = round((entry - ltp) * qty, 2)
        pnl_pct = round(((entry - ltp) / entry) * 100, 2)
        init_risk = max(init_sl - entry, entry * 0.003)
        r_multiple = round((entry - ltp) / init_risk, 2)

        if r_multiple >= 1.5:
            suggested_sl = round(min(init_sl, entry - 0.5 * init_risk, max(vwap, ema_f) * 1.002), 2)
        elif r_multiple >= 0.8:
            suggested_sl = round(min(init_sl, entry, vwap * 1.003), 2)
        else:
            suggested_sl = round(min(init_sl, vwap * 1.004), 2)

        if ltp >= init_sl:
            action = "🚨 EXIT NOW: Hard Stop-Loss Hit"
            revised_target = target
        elif r_multiple >= 0.8 and ltp > suggested_sl:
            action = "🛡️ EXIT NOW (PROFIT SAVE): Trailing Stop Breached"
            revised_target = target
        elif ltp > vwap and ltp > ema_f and pnl_rs < 0:
            action = "⚠️ EARLY EXIT WARNING: Reclaimed VWAP & Fast EMA"
            revised_target = target
        elif ltp <= target:
            if rvol >= 1.4 and ltp < vwap and ltp < ema_f:
                revised_target = round(ltp - 0.75 * atr_rs, 2)
                action = f"🚀 TARGET HIT + HEAVY SELLING: Book 60%, Trail SL to ₹{suggested_sl} & Revise Target to ₹{revised_target}"
            else:
                revised_target = target
                action = "🎯 TARGET REACHED (Selling Slowing): Book 100% Profit Now"
        elif r_multiple >= 1.0:
            revised_target = round(min(target, ltp - 0.6 * atr_rs), 2)
            action = f"✅ IN PROFIT (+{r_multiple}R): Trail SL down to ₹{suggested_sl} to lock gains"
        else:
            revised_target = target
            action = f"⏳ HOLD SHORT: Structure intact below VWAP (₹{vwap})"

    return {
        "Symbol": pos["symbol"], "Side": side, "Qty": qty,
        "Entry": entry, "LTP": ltp, "Live P&L (₹)": pnl_rs, "P&L %": pnl_pct,
        "R-Multiple": f"{r_multiple}R", "Init SL": init_sl,
        "Smart Trailing SL": suggested_sl, "Orig Target": target,
        "Revised Target": revised_target, "Guardian Verdict": action
    }
def compute_liquidity_and_swings(ticker):
    """Computes Daily OHLC, Daily/Weekly/Monthly Swing Highs & Lows, and High-Liquidity Volume Zones."""
    df_1y = yf.download(ticker, period="1y", interval="1d", progress=False)
    if isinstance(df_1y.columns, pd.MultiIndex):
        df_1y.columns = df_1y.columns.get_level_values(0)
    if len(df_1y) < 30:
        return None

    # Previous Completed Day OHLC
    prev = df_1y.iloc[-2]
    ohlc = {
        "PDO": round(float(prev["Open"]), 2),
        "PDH": round(float(prev["High"]), 2),
        "PDL": round(float(prev["Low"]), 2),
        "PDC": round(float(prev["Close"]), 2)
    }

    # Daily (10D), Weekly (4W / 20D), Monthly (3M / 63D) Swing Highs & Lows
    swings = {
        "D_SH": round(float(df_1y["High"].iloc[-11:-1].max()), 2),
        "D_SL": round(float(df_1y["Low"].iloc[-11:-1].min()), 2),
        "W_SH": round(float(df_1y["High"].iloc[-21:-1].max()), 2),
        "W_SL": round(float(df_1y["Low"].iloc[-21:-1].min()), 2),
        "M_SH": round(float(df_1y["High"].iloc[-64:-1].max()), 2),
        "M_SL": round(float(df_1y["Low"].iloc[-64:-1].min()), 2)
    }

    # Institutional Volume Profile High-Liquidity Zone (60-Day POC + Value Area)
    vp_df = df_1y.iloc[-60:].copy()
    p_min, p_max = float(vp_df["Low"].min()), float(vp_df["High"].max())
    bins = np.linspace(p_min, p_max, 25)
    vol_by_bin = np.zeros(len(bins) - 1)
    for _, r in vp_df.iterrows():
        mid_p = (float(r["High"]) + float(r["Low"]) + float(r["Close"])) / 3
        idx = min(max(int(np.digitize(mid_p, bins)) - 1, 0), len(vol_by_bin) - 1)
        vol_by_bin[idx] += float(r["Volume"])

    poc_idx = int(np.argmax(vol_by_bin))
    poc_price = round((bins[poc_idx] + bins[poc_idx + 1]) / 2, 2)
    high_vol_bins = np.where(vol_by_bin >= vol_by_bin.max() * 0.65)[0]
    liq_low = round(float(bins[high_vol_bins.min()]), 2)
    liq_high = round(float(bins[high_vol_bins.max() + 1]), 2)

    return {"ohlc": ohlc, "swings": swings, "poc": poc_price, "liq_low": liq_low, "liq_high": liq_high}


def plot_custom_chart(ticker, label_name, timeframe_mode, interval, fast_ema, med_ema, slow_ema, lt_sma, row_meta=None, pos_overlay=None):
    from plotly.subplots import make_subplots

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    show_bb = c1.checkbox("Bollinger (20,2)", value=True, key=f"bb_{label_name}_{timeframe_mode}")
    show_st = c2.checkbox("Supertrend", value=True, key=f"st_{label_name}_{timeframe_mode}")
    show_rsi = c3.checkbox("RSI (14)", value=True, key=f"rsi_{label_name}_{timeframe_mode}")
    show_ohlc = c4.checkbox("Daily OHLC", value=True, key=f"ohlc_{label_name}_{timeframe_mode}")
    show_liq = c5.checkbox("Liquidity & Swings", value=True, key=f"liq_{label_name}_{timeframe_mode}")
    level_horizon = c6.selectbox("Action Levels", ["Intraday", "Scalping", "Swing (3-15D)", "Short-Term (2-8W)", "Long-Term (6M-3Y)"], key=f"lvl_{label_name}_{timeframe_mode}")

    struct_data = compute_liquidity_and_swings(ticker)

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
    else:
        df = yf.download(ticker, period="1y", interval="1d", progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = add_chart_indicators(df, show_bb, show_st)
        df["EMA_A"] = df["Close"].ewm(span=med_ema, adjust=False).mean()
        df["EMA_B"] = df["Close"].ewm(span=slow_ema, adjust=False).mean()
        plot_df = df.iloc[-130:].copy()
        has_vwap = False
        name_a, name_b = f"EMA {med_ema}", f"EMA {slow_ema}"

    rows_cnt = 1 + int(show_rsi)
    heights = [0.74, 0.26] if show_rsi else [1.0]
    fig = make_subplots(rows=rows_cnt, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=heights)

    fig.add_trace(go.Candlestick(x=plot_df.index, open=plot_df["Open"], high=plot_df["High"], low=plot_df["Low"], close=plot_df["Close"], name="Price"), row=1, col=1)
    if has_vwap:
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["VWAP"], mode="lines", line=dict(color="orange", width=2), name="VWAP"), row=1, col=1)
    fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["EMA_A"], mode="lines", line=dict(color="#00ff88", width=1.4), name=name_a), row=1, col=1)
    fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["EMA_B"], mode="lines", line=dict(color="#38bdf8", width=1.4, dash="dot"), name=name_b), row=1, col=1)

    if show_bb and "BB_UPPER" in plot_df:
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["BB_UPPER"], mode="lines", line=dict(color="rgba(168,85,247,0.65)", width=1.1), name="BB Upper"), row=1, col=1)
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["BB_LOWER"], mode="lines", line=dict(color="rgba(168,85,247,0.65)", width=1.1), fill="tonexty", fillcolor="rgba(168,85,247,0.06)", name="BB Lower"), row=1, col=1)
    if show_st and "SUPERTREND" in plot_df:
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["SUPERTREND"], mode="lines", line=dict(color="#facc15", width=1.6), name="Supertrend"), row=1, col=1)

    # 1. Daily OHLC Lines
    if show_ohlc and struct_data:
        o = struct_data["ohlc"]
        fig.add_hline(y=o["PDH"], line_dash="dash", line_color="#22c55e", line_width=1.2, annotation_text=f"PDH: {o['PDH']}", annotation_position="top left", row=1, col=1)
        fig.add_hline(y=o["PDL"], line_dash="dash", line_color="#ef4444", line_width=1.2, annotation_text=f"PDL: {o['PDL']}", annotation_position="bottom left", row=1, col=1)
        fig.add_hline(y=o["PDC"], line_dash="dot", line_color="#94a3b8", line_width=1.1, annotation_text=f"PDC: {o['PDC']}", annotation_position="top left", row=1, col=1)
        fig.add_hline(y=o["PDO"], line_dash="dot", line_color="#cbd5e1", line_width=1.0, annotation_text=f"PDO: {o['PDO']}", annotation_position="bottom left", row=1, col=1)

    # 2. High-Liquidity Volume Zone (Shaded Band + POC) & Daily/Weekly/Monthly Swing Highs/Lows
    if show_liq and struct_data:
        s = struct_data["swings"]
        fig.add_hrect(
            y0=struct_data["liq_low"], y1=struct_data["liq_high"],
            fillcolor="rgba(56, 189, 248, 0.14)", line_width=0,
            annotation_text=f"HIGH LIQUIDITY ZONE (₹{struct_data['liq_low']}–₹{struct_data['liq_high']})",
            annotation_position="inside top right", row=1, col=1
        )
        fig.add_hline(y=struct_data["poc"], line_dash="dashdot", line_color="#38bdf8", line_width=1.5, annotation_text=f"POC Liquidity Magnet: ₹{struct_data['poc']}", row=1, col=1)
        fig.add_hline(y=s["D_SH"], line_dash="dot", line_color="#86efac", line_width=1.1, annotation_text=f"Daily Swing High (BSL): {s['D_SH']}", row=1, col=1)
        fig.add_hline(y=s["D_SL"], line_dash="dot", line_color="#fca5a5", line_width=1.1, annotation_text=f"Daily Swing Low (SSL): {s['D_SL']}", row=1, col=1)
        if timeframe_mode != "Intraday (Custom Tick)":
            fig.add_hline(y=s["W_SH"], line_dash="dash", line_color="#4ade80", line_width=1.3, annotation_text=f"Weekly Swing High: {s['W_SH']}", row=1, col=1)
            fig.add_hline(y=s["W_SL"], line_dash="dash", line_color="#f87171", line_width=1.3, annotation_text=f"Weekly Swing Low: {s['W_SL']}", row=1, col=1)
            fig.add_hline(y=s["M_SH"], line_dash="solid", line_color="#16a34a", line_width=1.5, annotation_text=f"Monthly Swing High: {s['M_SH']}", row=1, col=1)
            fig.add_hline(y=s["M_SL"], line_dash="solid", line_color="#dc2626", line_width=1.5, annotation_text=f"Monthly Swing Low: {s['M_SL']}", row=1, col=1)

    # 3. BUY / HOLD / SELL / TARGET Action Lines
    if pos_overlay:
        fig.add_hline(y=pos_overlay["Entry"], line_dash="solid", line_color="#38bdf8", line_width=2, annotation_text=f"BUY ENTRY: ₹{pos_overlay['Entry']}", row=1, col=1)
        fig.add_hline(y=pos_overlay["Smart Trailing SL"], line_dash="dash", line_color="#ff4d4d", line_width=2, annotation_text=f"HOLD / TRAIL SL: ₹{pos_overlay['Smart Trailing SL']}", row=1, col=1)
        fig.add_hline(y=pos_overlay["Revised Target"], line_dash="dot", line_color="#00ff88", line_width=2, annotation_text=f"SELL / BOOK: ₹{pos_overlay['Revised Target']}", row=1, col=1)
    elif row_meta is not None:
        ltp = float(row_meta.get("LTP", plot_df["Close"].iloc[-1]))
        atr_rs = float(row_meta.get("ATR Rs", ltp * 0.015))
        vwap_v = float(row_meta.get("VWAP", ltp))
        is_bull = float(row_meta.get("Day Chg %", 0)) >= 0
        if level_horizon == "Scalping":
            buy_lvl, hold_lvl, sell_sl, tgt_lvl = round(ltp, 2), round(vwap_v, 2), round(ltp * (0.995 if is_bull else 1.005), 2), round(ltp * (1.008 if is_bull else 0.992), 2)
        elif level_horizon == "Intraday":
            buy_lvl, hold_lvl = round(float(row_meta.get("PDH", ltp)) if is_bull else float(row_meta.get("PDL", ltp)), 2), round(vwap_v, 2)
            sell_sl, tgt_lvl = round(float(row_meta.get("Suggested SL", ltp * 0.995)), 2), round(ltp + (1.5 * atr_rs if is_bull else -1.5 * atr_rs), 2)
        elif level_horizon == "Swing (3-15D)":
            buy_lvl, hold_lvl = round(float(row_meta.get(f"Daily EMA{med_ema}", ltp)), 2), round(float(row_meta.get(f"Daily EMA{slow_ema}", ltp)), 2)
            sell_sl, tgt_lvl = round(ltp - (1.5 * atr_rs if is_bull else -1.5 * atr_rs), 2), round(ltp + (3.0 * atr_rs if is_bull else -3.0 * atr_rs), 2)
        elif level_horizon == "Short-Term (2-8W)":
            buy_lvl, hold_lvl = round(float(row_meta.get("52W High", ltp)) * 0.98, 2), round(float(row_meta.get(f"Daily EMA{slow_ema}", ltp)), 2)
            sell_sl, tgt_lvl = round(float(row_meta.get(f"Daily EMA{slow_ema}", ltp)) * 0.98, 2), round(ltp * 1.12, 2)
        else:
            buy_lvl, hold_lvl = round(float(row_meta.get(f"Daily EMA{slow_ema}", ltp)), 2), round(float(row_meta.get(f"Daily SMA{lt_sma}", ltp)), 2)
            sell_sl, tgt_lvl = round(float(row_meta.get(f"Daily SMA{lt_sma}", ltp)) * 0.97, 2), round(ltp * 1.25, 2)

        fig.add_hline(y=buy_lvl, line_dash="solid", line_color="#00ff88", line_width=1.8, annotation_text=f"BUY ({level_horizon}): ₹{buy_lvl}", row=1, col=1)
        fig.add_hline(y=hold_lvl, line_dash="dashdot", line_color="#facc15", line_width=1.5, annotation_text=f"HOLD ABOVE: ₹{hold_lvl}", row=1, col=1)
        fig.add_hline(y=sell_sl, line_dash="dash", line_color="#ff4d4d", line_width=1.8, annotation_text=f"SELL / SL: ₹{sell_sl}", row=1, col=1)
        fig.add_hline(y=tgt_lvl, line_dash="dot", line_color="#38bdf8", line_width=1.8, annotation_text=f"TARGET: ₹{tgt_lvl}", row=1, col=1)

    if show_rsi:
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["RSI14"], mode="lines", line=dict(color="#c084fc", width=1.5), name="RSI (14)"), row=2, col=1)
        fig.add_hline(y=70, line_dash="dash", line_color="red", row=2, col=1)
        fig.add_hline(y=30, line_dash="dash", line_color="green", row=2, col=1)

    fig.update_layout(title=f"{label_name} — OHLC, Multi-TF Swings, Liquidity Zone & Action Levels", xaxis_rangeslider_visible=False, height=640 if show_rsi else 520, template="plotly_dark", legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
    return fig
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


def compute_liquidity_and_swings(ticker):
    df_1y = yf.download(ticker, period="1y", interval="1d", progress=False)
    if isinstance(df_1y.columns, pd.MultiIndex):
        df_1y.columns = df_1y.columns.get_level_values(0)
    if len(df_1y) < 30:
        return None

    prev = df_1y.iloc[-2]
    ohlc = {
        "PDO": round(float(prev["Open"]), 2),
        "PDH": round(float(prev["High"]), 2),
        "PDL": round(float(prev["Low"]), 2),
        "PDC": round(float(prev["Close"]), 2)
    }
    swings = {
        "D_SH": round(float(df_1y["High"].iloc[-11:-1].max()), 2),
        "D_SL": round(float(df_1y["Low"].iloc[-11:-1].min()), 2),
        "W_SH": round(float(df_1y["High"].iloc[-21:-1].max()), 2),
        "W_SL": round(float(df_1y["Low"].iloc[-21:-1].min()), 2),
        "M_SH": round(float(df_1y["High"].iloc[-64:-1].max()), 2),
        "M_SL": round(float(df_1y["Low"].iloc[-64:-1].min()), 2)
    }
    vp_df = df_1y.iloc[-60:].copy()
    p_min, p_max = float(vp_df["Low"].min()), float(vp_df["High"].max())
    bins = np.linspace(p_min, p_max, 25)
    vol_by_bin = np.zeros(len(bins) - 1)
    for _, r in vp_df.iterrows():
        mid_p = (float(r["High"]) + float(r["Low"]) + float(r["Close"])) / 3
        idx = min(max(int(np.digitize(mid_p, bins)) - 1, 0), len(vol_by_bin) - 1)
        vol_by_bin[idx] += float(r["Volume"])

    poc_idx = int(np.argmax(vol_by_bin))
    poc_price = round((bins[poc_idx] + bins[poc_idx + 1]) / 2, 2)
    high_vol_bins = np.where(vol_by_bin >= vol_by_bin.max() * 0.65)[0]
    liq_low = round(float(bins[high_vol_bins.min()]), 2)
    liq_high = round(float(bins[high_vol_bins.max() + 1]), 2)
    return {"ohlc": ohlc, "swings": swings, "poc": poc_price, "liq_low": liq_low, "liq_high": liq_high}


def plot_custom_chart(ticker, label_name, timeframe_mode, interval, fast_ema, med_ema, slow_ema, lt_sma, row_meta=None, pos_overlay=None):
    from plotly.subplots import make_subplots

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    show_bb = c1.checkbox("Bollinger (20,2)", value=True, key=f"bb_{label_name}_{timeframe_mode}")
    show_st = c2.checkbox("Supertrend", value=True, key=f"st_{label_name}_{timeframe_mode}")
    show_rsi = c3.checkbox("RSI (14)", value=True, key=f"rsi_{label_name}_{timeframe_mode}")
    show_ohlc = c4.checkbox("Daily OHLC", value=True, key=f"ohlc_{label_name}_{timeframe_mode}")
    show_liq = c5.checkbox("Liquidity & Swings", value=True, key=f"liq_{label_name}_{timeframe_mode}")
    level_horizon = c6.selectbox("Action Levels", ["Intraday", "Scalping", "Swing (3-15D)", "Short-Term (2-8W)", "Long-Term (6M-3Y)"], key=f"lvl_{label_name}_{timeframe_mode}")

    struct_data = compute_liquidity_and_swings(ticker)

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
    else:
        df = yf.download(ticker, period="1y", interval="1d", progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = add_chart_indicators(df, show_bb, show_st)
        df["EMA_A"] = df["Close"].ewm(span=med_ema, adjust=False).mean()
        df["EMA_B"] = df["Close"].ewm(span=slow_ema, adjust=False).mean()
        plot_df = df.iloc[-130:].copy()
        has_vwap = False
        name_a, name_b = f"EMA {med_ema}", f"EMA {slow_ema}"

    rows_cnt = 1 + int(show_rsi)
    heights = [0.74, 0.26] if show_rsi else [1.0]
    fig = make_subplots(rows=rows_cnt, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=heights)

    fig.add_trace(go.Candlestick(x=plot_df.index, open=plot_df["Open"], high=plot_df["High"], low=plot_df["Low"], close=plot_df["Close"], name="Price"), row=1, col=1)
    if has_vwap:
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["VWAP"], mode="lines", line=dict(color="orange", width=2), name="VWAP"), row=1, col=1)
    fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["EMA_A"], mode="lines", line=dict(color="#00ff88", width=1.4), name=name_a), row=1, col=1)
    fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["EMA_B"], mode="lines", line=dict(color="#38bdf8", width=1.4, dash="dot"), name=name_b), row=1, col=1)

    if show_bb and "BB_UPPER" in plot_df:
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["BB_UPPER"], mode="lines", line=dict(color="rgba(168,85,247,0.65)", width=1.1), name="BB Upper"), row=1, col=1)
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["BB_LOWER"], mode="lines", line=dict(color="rgba(168,85,247,0.65)", width=1.1), fill="tonexty", fillcolor="rgba(168,85,247,0.06)", name="BB Lower"), row=1, col=1)
    if show_st and "SUPERTREND" in plot_df:
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["SUPERTREND"], mode="lines", line=dict(color="#facc15", width=1.6), name="Supertrend"), row=1, col=1)

    if show_ohlc and struct_data:
        o = struct_data["ohlc"]
        fig.add_hline(y=o["PDH"], line_dash="dash", line_color="#22c55e", line_width=1.2, annotation_text=f"PDH: {o['PDH']}", annotation_position="top left", row=1, col=1)
        fig.add_hline(y=o["PDL"], line_dash="dash", line_color="#ef4444", line_width=1.2, annotation_text=f"PDL: {o['PDL']}", annotation_position="bottom left", row=1, col=1)
        fig.add_hline(y=o["PDC"], line_dash="dot", line_color="#94a3b8", line_width=1.1, annotation_text=f"PDC: {o['PDC']}", annotation_position="top left", row=1, col=1)
        fig.add_hline(y=o["PDO"], line_dash="dot", line_color="#cbd5e1", line_width=1.0, annotation_text=f"PDO: {o['PDO']}", annotation_position="bottom left", row=1, col=1)

    if show_liq and struct_data:
        s = struct_data["swings"]
        fig.add_hrect(y0=struct_data["liq_low"], y1=struct_data["liq_high"], fillcolor="rgba(56, 189, 248, 0.14)", line_width=0, annotation_text=f"LIQUIDITY ZONE (₹{struct_data['liq_low']}–₹{struct_data['liq_high']})", annotation_position="inside top right", row=1, col=1)
        fig.add_hline(y=struct_data["poc"], line_dash="dashdot", line_color="#38bdf8", line_width=1.5, annotation_text=f"POC Magnet: ₹{struct_data['poc']}", row=1, col=1)
        fig.add_hline(y=s["D_SH"], line_dash="dot", line_color="#86efac", line_width=1.1, annotation_text=f"Daily Swing High: {s['D_SH']}", row=1, col=1)
        fig.add_hline(y=s["D_SL"], line_dash="dot", line_color="#fca5a5", line_width=1.1, annotation_text=f"Daily Swing Low: {s['D_SL']}", row=1, col=1)
        if timeframe_mode != "Intraday (Custom Tick)":
            fig.add_hline(y=s["W_SH"], line_dash="dash", line_color="#4ade80", line_width=1.3, annotation_text=f"Weekly Swing High: {s['W_SH']}", row=1, col=1)
            fig.add_hline(y=s["W_SL"], line_dash="dash", line_color="#f87171", line_width=1.3, annotation_text=f"Weekly Swing Low: {s['W_SL']}", row=1, col=1)
            fig.add_hline(y=s["M_SH"], line_dash="solid", line_color="#16a34a", line_width=1.5, annotation_text=f"Monthly Swing High: {s['M_SH']}", row=1, col=1)
            fig.add_hline(y=s["M_SL"], line_dash="solid", line_color="#dc2626", line_width=1.5, annotation_text=f"Monthly Swing Low: {s['M_SL']}", row=1, col=1)

    if pos_overlay:
        fig.add_hline(y=pos_overlay["Entry"], line_dash="solid", line_color="#38bdf8", line_width=2, annotation_text=f"BUY ENTRY: ₹{pos_overlay['Entry']}", row=1, col=1)
        fig.add_hline(y=pos_overlay["Smart Trailing SL"], line_dash="dash", line_color="#ff4d4d", line_width=2, annotation_text=f"HOLD / TRAIL SL: ₹{pos_overlay['Smart Trailing SL']}", row=1, col=1)
        fig.add_hline(y=pos_overlay["Revised Target"], line_dash="dot", line_color="#00ff88", line_width=2, annotation_text=f"SELL / BOOK: ₹{pos_overlay['Revised Target']}", row=1, col=1)
    elif row_meta is not None:
        ltp = float(row_meta.get("LTP", plot_df["Close"].iloc[-1]))
        atr_rs = float(row_meta.get("ATR Rs", ltp * 0.015))
        vwap_v = float(row_meta.get("VWAP", ltp))
        is_bull = float(row_meta.get("Day Chg %", 0)) >= 0
        if level_horizon == "Scalping":
            buy_lvl, hold_lvl, sell_sl, tgt_lvl = round(ltp, 2), round(vwap_v, 2), round(ltp * (0.995 if is_bull else 1.005), 2), round(ltp * (1.008 if is_bull else 0.992), 2)
        elif level_horizon == "Intraday":
            buy_lvl, hold_lvl = round(float(row_meta.get("PDH", ltp)) if is_bull else float(row_meta.get("PDL", ltp)), 2), round(vwap_v, 2)
            sell_sl, tgt_lvl = round(float(row_meta.get("Suggested SL", ltp * 0.995)), 2), round(ltp + (1.5 * atr_rs if is_bull else -1.5 * atr_rs), 2)
        elif level_horizon == "Swing (3-15D)":
            buy_lvl, hold_lvl = round(float(row_meta.get(f"Daily EMA{med_ema}", ltp)), 2), round(float(row_meta.get(f"Daily EMA{slow_ema}", ltp)), 2)
            sell_sl, tgt_lvl = round(ltp - (1.5 * atr_rs if is_bull else -1.5 * atr_rs), 2), round(ltp + (3.0 * atr_rs if is_bull else -3.0 * atr_rs), 2)
        elif level_horizon == "Short-Term (2-8W)":
            buy_lvl, hold_lvl = round(float(row_meta.get("52W High", ltp)) * 0.98, 2), round(float(row_meta.get(f"Daily EMA{slow_ema}", ltp)), 2)
            sell_sl, tgt_lvl = round(float(row_meta.get(f"Daily EMA{slow_ema}", ltp)) * 0.98, 2), round(ltp * 1.12, 2)
        else:
            buy_lvl, hold_lvl = round(float(row_meta.get(f"Daily EMA{slow_ema}", ltp)), 2), round(float(row_meta.get(f"Daily SMA{lt_sma}", ltp)), 2)
            sell_sl, tgt_lvl = round(float(row_meta.get(f"Daily SMA{lt_sma}", ltp)) * 0.97, 2), round(ltp * 1.25, 2)

        fig.add_hline(y=buy_lvl, line_dash="solid", line_color="#00ff88", line_width=1.8, annotation_text=f"BUY ({level_horizon}): ₹{buy_lvl}", row=1, col=1)
        fig.add_hline(y=hold_lvl, line_dash="dashdot", line_color="#facc15", line_width=1.5, annotation_text=f"HOLD ABOVE: ₹{hold_lvl}", row=1, col=1)
        fig.add_hline(y=sell_sl, line_dash="dash", line_color="#ff4d4d", line_width=1.8, annotation_text=f"SELL / SL: ₹{sell_sl}", row=1, col=1)
        fig.add_hline(y=tgt_lvl, line_dash="dot", line_color="#38bdf8", line_width=1.8, annotation_text=f"TARGET: ₹{tgt_lvl}", row=1, col=1)

    if show_rsi:
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["RSI14"], mode="lines", line=dict(color="#c084fc", width=1.5), name="RSI (14)"), row=2, col=1)
        fig.add_hline(y=70, line_dash="dash", line_color="red", row=2, col=1)
        fig.add_hline(y=30, line_dash="dash", line_color="green", row=2, col=1)

    fig.update_layout(title=f"{label_name} — OHLC, Multi-TF Swings, Liquidity Zone & Action Levels", xaxis_rangeslider_visible=False, height=640 if show_rsi else 520, template="plotly_dark", legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
    return fig

def fetch_stock_news(symbol, max_items=3):
    try:
        clean_sym = symbol.replace("&", "and")
        params = urllib.parse.urlencode({"q": f"{clean_sym} NSE stock news India", "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
        resp = requests.get("https://" + f"google.com?{params}", headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
        feed = feedparser.parse(resp.content)
        headlines = [f"- {entry.title}" for entry in feed.entries[:max_items]]
        return "\n".join(headlines) if headlines else "- No major recent headlines."
    except Exception:
        return "- News unavailable."


def run_institutional_gemini(api_key, horizon_choice, index_df, breadth_df, subset_df, interval, fast_ema, med_ema, slow_ema):
    clean_key = api_key.strip().strip('"').strip("'")
    blocks = []
    for _, r in subset_df.head(6).iterrows():
        news = fetch_stock_news(r["Symbol"])
        blocks.append(
            f"STOCK: {r['Symbol']} ({r['Sector']}) | LTP: Rs {r['LTP']} | Day: {r['Day Chg %']}% | "
            f"1M: {r['1M Ret %']}% | 6M: {r['6M Ret %']}% | RSI: {r['RSI (14)']} | ATR: {r['ATR %']}%\n"
            f"Pre-Breakout Compression -> Score: {r['Squeeze Score']}/100 ({r['Pre-Breakout Signal']})\n"
            f"Levels -> PDH: Rs {r['PDH']}, PDL: Rs {r['PDL']}, VWAP: Rs {r['VWAP']}, "
            f"EMA{fast_ema}: Rs {r[f'Intraday EMA{fast_ema}']}, Daily EMA{med_ema}: Rs {r[f'Daily EMA{med_ema}']}, Daily EMA{slow_ema}: Rs {r[f'Daily EMA{slow_ema}']}\n"
            f"Volume -> RVOL: {r['RVOL']}x, {interval} Bar Spike: {r['Bar Spike']}x, 20D Vol Ratio: {r['Daily Vol Ratio']}x\n"
            f"Invalidation Check: {r['Invalidation Status']}\n"
            f"News:\n{news}\n"
        )

    prompt = "\n\n".join([
        "You are a Managing Director & Head of Proprietary Trading at a top institutional Indian equity desk.",
        f"Analyze the market and deliver institutional-grade trade plans for **{horizon_choice}** using {interval} candles and EMA({fast_ema}/{med_ema}/{slow_ema}).",
        "1. TOP-DOWN INDEX REGIME:", index_df[["Index", "LTP", "Change %", "PDH", "PDL", "Bias"]].to_string(index=False),
        "2. BOTTOM-UP SECTOR BREADTH:", breadth_df.to_string(index=False),
        f"3. CANDIDATE STOCKS ({horizon_choice.upper()}):", "".join(blocks),
        "4. REQUIRED INSTITUTIONAL OUTPUT:",
        "- **Market Regime & Order-Flow Verdict:** Is smart money accumulating, distributing, or coiling for a volatility expansion?",
        "- **Top 3 High-Conviction Picks:** For each pick, give: (a) Why Institutions Are Positioning Now (catalyst + squeeze/volume/relative strength), "
        "(b) Exact Breakout/Pullback Entry Trigger (both Long trigger & Short trigger if coiled), (c) Structural Stop-Loss, (d) Target 1 & Target 2, and (e) Exact Invalidation Condition."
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
    full_df = scan_institutional_engine(fno_list, custom_interval, fast_ema, med_ema, slow_ema, lt_sma)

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
            p_side = p2.selectbox("Direction", ["LONG", "SHORT"], key="guard_side")
            p_entry = p3.number_input("Entry Price (₹)", min_value=1.0, value=default_ltp, step=0.5, key="guard_entry")
            p_qty = p4.number_input("Quantity", min_value=1, value=100, step=10, key="guard_qty")
            p_sl = p5.number_input("Initial Stop-Loss (₹)", min_value=1.0, value=round(default_ltp * (0.99 if p_side == "LONG" else 1.01), 2), step=0.5, key="guard_sl")
            p_target = p6.number_input("Expected Target (₹)", min_value=1.0, value=round(default_ltp * (1.02 if p_side == "LONG" else 0.98), 2), step=0.5, key="guard_tgt")

            if st.button("💾 Save & Start Watching Position", type="primary"):
                updated = [p for p in positions_list if p["symbol"] != p_sym]
                updated.append({
                    "symbol": p_sym, "side": p_side, "entry": p_entry,
                    "qty": p_qty, "sl": p_sl, "target": p_target,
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
                st.plotly_chart(
                    plot_custom_chart(
                        w_row["Ticker"], f"{watch_sym} (ACTIVE {w_eval['Side']})",
                        "Intraday (Custom Tick)", custom_interval, fast_ema, med_ema, slow_ema, lt_sma,
                        pos_overlay=w_eval
                    ),
                    width="stretch"
                )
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
        st.plotly_chart(
            plot_custom_chart(
                idx_ticker, selected_index, idx_chart_mode, custom_interval,
                fast_ema, med_ema, slow_ema, lt_sma, row_meta=idx_meta
            ),
            width="stretch"
        )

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
            st.plotly_chart(
                plot_custom_chart(
                    c_row["Ticker"], c_row["Symbol"], const_chart_mode, custom_interval,
                    fast_ema, med_ema, slow_ema, lt_sma, row_meta=c_row.to_dict()
                ),
                width="stretch"
            )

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
    horizon_choice = st.selectbox(
        "Select Strategy Horizon for Institutional AI Analysis",
        [
            "Pre-Breakout Coil (Big Moves Either Side)",
            f"Scalping ({custom_interval})",
            f"Intraday ({custom_interval})",
            "Swing Trading (3–15 Days)",
            "Short-Term Positional (2–8 Weeks)",
            "Long-Term Investment (6M–3Y)"
        ]
    )
    if st.button(f"Generate Institutional {horizon_choice} Analysis", type="primary"):
        if not api_key:
            st.error("Please add your Gemini API key in Streamlit Secrets or the sidebar.")
        else:
            target_map = {
                "Pre-Breakout Coil (Big Moves Either Side)": coil_df if not coil_df.empty else intra_df,
                f"Scalping ({custom_interval})": scalp_df if not scalp_df.empty else intra_df,
                f"Intraday ({custom_interval})": pd.concat([gainers_df.head(3), losers_df.head(3)], ignore_index=True),
                "Swing Trading (3–15 Days)": swing_df if not swing_df.empty else full_df,
                "Short-Term Positional (2–8 Weeks)": st_df if not st_df.empty else full_df,
                "Long-Term Investment (6M–3Y)": lt_df if not lt_df.empty else full_df
            }
            with st.spinner(f"Running institutional order-flow & catalyst analysis for {horizon_choice}..."):
                report = run_institutional_gemini(
                    api_key, horizon_choice, index_df, breadth_df, target_map[horizon_choice],
                    custom_interval, fast_ema, med_ema, slow_ema
                )
                st.markdown(report)

    st.divider()
    st.subheader("🕯️ Universal Execution Chart Inspector (with BUY/SELL Signals & Levels)")
    u1, u2 = st.columns([1, 1])
    with u1:
        u_sym = st.selectbox("Select Any NSE Stock", full_df["Symbol"].sort_values().tolist(), key="univ_sym")
    with u2:
        u_mode = st.selectbox("Chart Timeframe", ["Intraday (Custom Tick)", "Daily (Custom EMAs & SMA)"], key="univ_mode")
    u_row = full_df[full_df["Symbol"] == u_sym].iloc[0]
    st.plotly_chart(
        plot_custom_chart(
            u_row["Ticker"], u_row["Symbol"], u_mode, custom_interval,
            fast_ema, med_ema, slow_ema, lt_sma, row_meta=u_row.to_dict()
        ),
        width="stretch"
    )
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
                    pdh_a = round(float(df_d["High"].iloc[-2]), 2)
                    pdl_a = round(float(df_d["Low"].iloc[-2]), 2)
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

                    any_prompt = (
                        f"You are a Managing Director & Head of Institutional Equity Research in Mumbai.\n"
                        f"Deliver a comprehensive **{any_horizon}** ({any_side}) trade & investment audit for **{any_sym}** (NSE):\n"
                        f"- Live CMP: ₹{ltp_a} | 52W High: ₹{h52_a} | PDH: ₹{pdh_a} | PDL: ₹{pdl_a}\n"
                        f"- Moving Averages: Daily EMA{med_ema}=₹{ema20_a}, EMA{slow_ema}=₹{ema50_a}, SMA{lt_sma}=₹{sma200_a} | RSI(14)={rsi_a} | ATR(14)=₹{atr_a}\n"
                        f"- User Capital: ₹{capital:,.0f} | Max Risk/Trade: ₹{max_risk_rs:,.0f} ({risk_pct}%)\n"
                        f"- Live Brokerage, Institutional & Market Stalwarts News:\n{inst_headlines}\n\n"
                        f"Provide a structured, high-conviction report:\n"
                        f"1. **Institutional & Market Stalwarts Consensus:** Brokerage ratings, target prices, FII/DII or fund house positioning, and fundamental catalysts.\n"
                        f"2. **Exact {any_horizon} Entry Trigger (₹):** Ideal breakout or pullback entry zone.\n"
                        f"3. **Structural Stop-Loss & Trailing Rule (₹):** Exact stop-loss level and whether to use intraday or close-only trailing.\n"
                        f"4. **Profit Target 1 & Target 2 (₹) + Position Size:** Exact rupee targets based on liquidity zones & ATR, plus recommended share quantity for ₹{max_risk_rs:,.0f} max risk."
                    )

                    clean_k = api_key.strip().strip('"').strip("'")
                    res_text = "⚠️ AI service temporarily busy."
                    for ver in ["v1beta", "v1"]:
                        try:
                            vc = genai.Client(api_key=clean_k, http_options={"api_version": ver})
                            avail = [m.name.replace("models/", "") for m in vc.models.list() if "flash" in m.name.lower() and "image" not in m.name.lower() and "audio" not in m.name.lower()]
                            for mn in (avail or ["gemini-2.5-flash", "gemini-2.0-flash"])[:2]:
                                res_text = vc.models.generate_content(model=mn, contents=any_prompt).text
                                break
                            if "⚠️" not in res_text:
                                break
                        except Exception as e:
                            res_text = f"⚠️ Gemini Error: `{e}`"
                    st.markdown(res_text)

with u_tab2:
    r1, r2 = st.columns([2, 1])
    radar_horizon = r1.selectbox(
        "Select Institutional Recommendation Category",
        [
            "Swing & Short-Term Positional (Strong Buy Momentum)",
            "Long-Term Wealth Compounders (1–3 Years Institutional Favorites)",
            "High-Conviction Multibagger Candidates (3–5 Years Structural Themes)"
        ],
        key="radar_cat"
    )
    r2.write("")
    if r2.button("🚀 Fetch Institutional Strong Buy Radar", type="primary", key="run_radar_btn"):
        if not api_key:
            st.error("Please add your Gemini API key in Streamlit Secrets or the sidebar.")
        else:
            with st.spinner(f"Scanning live institutional upgrades & screening top NSE leaders for {radar_horizon}..."):
                macro_news = fetch_stock_news("India NSE top brokerage strong buy stock recommendations FII DII multibagger", max_items=6)
                top_quant = full_df.sort_values(by=["6M Ret %", "Daily Vol Ratio"], ascending=[False, False]).head(12)
                quant_summary = top_quant[["Symbol", "Sector", "LTP", "1M Ret %", "6M Ret %", "RSI (14)", "Daily EMA50", "Daily SMA200", "Daily Vol Ratio"]].to_string(index=False)

                radar_prompt = (
                    f"You are the Chief Investment Officer (CIO) of an institutional Indian equity fund.\n"
                    f"Screen and recommend the top 5 high-conviction NSE stocks for: **{radar_horizon}**.\n\n"
                    f"LIVE QUANTITATIVE LEADERS FROM OUR NSE SCREENER:\n{quant_summary}\n\n"
                    f"RECENT INSTITUTIONAL BROKERAGE & FII/DII HEADLINES:\n{macro_news}\n\n"
                    f"For each of the Top 5 Stocks, provide a clean institutional table and breakdown with:\n"
                    f"1. **Stock & Sector** + **Institutional Rating** (`STRONG BUY` / `ACCUMULATE`)\n"
                    f"2. **Institutional & Fundamental Thesis:** Why FIIs, domestic mutual funds, or leading brokerages see strong upward potential (earnings growth, order book, ROE/ROCE, sector tailwinds).\n"
                    f"3. **Technical Accumulation / Entry Zone (₹)**\n"
                    f"4. **Thesis Invalidation / Stop-Loss (₹)**\n"
                    f"5. **Institutional Target Price & Upside Potential (%)**"
                )

                clean_k = api_key.strip().strip('"').strip("'")
                radar_out = "⚠️ AI service temporarily busy."
                for ver in ["v1beta", "v1"]:
                    try:
                        vc = genai.Client(api_key=clean_k, http_options={"api_version": ver})
                        avail = [m.name.replace("models/", "") for m in vc.models.list() if "flash" in m.name.lower() and "image" not in m.name.lower() and "audio" not in m.name.lower()]
                        for mn in (avail or ["gemini-2.5-flash", "gemini-2.0-flash"])[:2]:
                            radar_out = vc.models.generate_content(model=mn, contents=radar_prompt).text
                            break
                        if "⚠️" not in radar_out:
                            break
                    except Exception as e:
                        radar_out = f"⚠️ Gemini Error: `{e}`"
                st.markdown(radar_out)

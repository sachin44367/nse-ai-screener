import os
import re
import io
import json
import pytz
import requests
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, time

IST = pytz.timezone("Asia/Kolkata")
STATE_FILE = "sent_alerts_state.json"
POSITIONS_FILE = "active_positions.json"

raw_token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
match = re.search(r"\d{6,15}:[A-Za-z0-9_-]{25,}", raw_token)
BOT_TOKEN = match.group(0) if match else ""
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
BASE_TG_URL = "https://" + "api.telegram.org/bot" + BOT_TOKEN

FALLBACK_FNO = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS",
    "SBIN.NS", "BHARTIARTL.NS", "AXISBANK.NS", "KOTAKBANK.NS", "LT.NS",
    "M&M.NS", "MARUTI.NS", "SUNPHARMA.NS", "CIPLA.NS", "NTPC.NS",
    "POWERGRID.NS", "TATASTEEL.NS", "HINDALCO.NS", "JSWSTEEL.NS",
    "BAJFINANCE.NS", "BAJAJFINSV.NS", "ADANIENT.NS", "ADANIPORTS.NS",
    "INDUSINDBK.NS", "BEL.NS", "HAL.NS", "TRENT.NS", "DLF.NS", "ETERNAL.NS",
    "PNB.NS", "BANKBARODA.NS", "CANBK.NS", "FEDERALBNK.NS", "IDFCFIRSTB.NS",
    "PFC.NS", "RECLTD.NS", "BHEL.NS", "ONGC.NS", "COALINDIA.NS"
]


def load_sent_state(today_str):
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                data = json.load(f)
            if data.get("date") == today_str:
                return data.get("sent", {})
        except Exception:
            pass
    return {}


def save_sent_state(today_str, sent_dict):
    with open(STATE_FILE, "w") as f:
        json.dump({"date": today_str, "sent": sent_dict}, f)


def load_active_positions():
    if os.path.exists(POSITIONS_FILE):
        try:
            with open(POSITIONS_FILE, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return []


def send_telegram(msg):
    if not BOT_TOKEN or not CHAT_ID:
        print("ERROR: Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID.")
        return
    r = requests.post(
        f"{BASE_TG_URL}/sendMessage",
        json={"chat_id": CHAT_ID, "text": msg, "parse_mode": "Markdown"},
        timeout=10
    )
    print("Telegram API status:", r.status_code)


NIFTY_SNAPSHOT_FILE = "nifty50_snapshot.json"

def compute_adx(high_s, low_s, close_s, period=14):
    up_move = high_s.diff()
    down_move = -low_s.diff()
    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)
    tr = pd.concat([
        high_s - low_s,
        (high_s - close_s.shift()).abs(),
        (low_s - close_s.shift()).abs(),
    ], axis=1).max(axis=1)
    alpha = 1.0 / period
    atr = tr.ewm(alpha=alpha, adjust=False).mean()
    plus_di = 100.0 * (plus_dm.ewm(alpha=alpha, adjust=False).mean() / atr)
    minus_di = 100.0 * (minus_dm.ewm(alpha=alpha, adjust=False).mean() / atr)
    dx = 100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return dx.ewm(alpha=alpha, adjust=False).mean()

def compute_clv(high_val, low_val, close_val):
    hl_range = high_val - low_val
    if hl_range == 0 or pd.isna(hl_range):
        return 0.0
    return ((close_val - low_val) - (high_val - close_val)) / hl_range

def check_nifty50_rebalancing():
    """Fetch official Nifty 50 CSV and return a Telegram alert if constituents changed."""
    url = "https://niftyindices.com"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/csv,text/plain,*/*",
    }
    try:
        resp = requests.get(url, headers=headers, timeout=8)
        if resp.status_code != 200 or "Symbol" not in resp.text:
            return None
        df_n50 = pd.read_csv(io.StringIO(resp.text))
        live_list = sorted(list(set(df_n50["Symbol"].dropna().str.strip().str.upper().tolist())))
        if len(live_list) < 48:
            return None

        prev_set = set()
        if os.path.exists(NIFTY_SNAPSHOT_FILE):
            with open(NIFTY_SNAPSHOT_FILE, "r") as f:
                prev_set = set(json.load(f))

        with open(NIFTY_SNAPSHOT_FILE, "w") as f:
            json.dump(live_list, f)

        if prev_set and set(live_list) != prev_set:
            added = sorted(list(set(live_list) - prev_set))
            removed = sorted(list(prev_set - set(live_list)))
            return (
                f"🚨 *NIFTY 50 REBALANCING ALERT*\n"
                f"Added: `{', '.join(added) if added else 'None'}`\n"
                f"Removed: `{', '.join(removed) if removed else 'None'}`"
            )
    except Exception:
        pass
    return None

def create_nse_session():
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://" + "nseindia.com"
    })
    try:
        session.get("https://" + "nseindia.com", timeout=6)
    except Exception:
        pass
    return session


def fetch_nse_oi_buildup(session, symbol, price_chg_pct):
    try:
        clean_sym = requests.utils.quote(symbol)
        url = "https://" + f"nseindia.com{clean_sym}"
        resp = session.get(url, timeout=6)
        if resp.status_code != 200:
            return "OI: N/A"
        stocks = resp.json().get("stocks", [])
        fut_rows = [s for s in stocks if s.get("metadata", {}).get("instrumentType") == "Stock Futures"]
        if not fut_rows:
            return "OI: N/A"
        oi_pct = float(fut_rows[0].get("marketDeptOrderBook", {}).get("tradeInfo", {}).get("pchangeinOpenInterest", 0))
        if price_chg_pct > 0 and oi_pct > 1.0:
            return f"Long Buildup (OI +{oi_pct:.1f}%)"
        elif price_chg_pct > 0 and oi_pct < -1.0:
            return f"Short Covering (OI {oi_pct:.1f}%)"
        elif price_chg_pct < 0 and oi_pct > 1.0:
            return f"Short Buildup (OI +{oi_pct:.1f}%)"
        elif price_chg_pct < 0 and oi_pct < -1.0:
            return f"Long Unwinding (OI {oi_pct:.1f}%)"
        return f"Neutral OI ({oi_pct:+.1f}%)"
    except Exception:
        return "OI: N/A"


def check_open_positions_guardian(positions, sent_today):
    guardian_alerts = []
    for pos in positions:
        try:
            sym = pos["symbol"]
            ticker = f"{sym}.NS"
            side = pos["side"]
            
            entry = float(pos["entry"])
            init_sl = float(pos["sl"])
            target = float(pos["target"])
            qty = int(pos["qty"])

            df_d = yf.download(ticker, period="20d", interval="1d", progress=False)
            df_i = yf.download(ticker, period="2d", interval="5m", progress=False)
            if isinstance(df_d.columns, pd.MultiIndex):
                df_d.columns = df_d.columns.get_level_values(0)
            if isinstance(df_i.columns, pd.MultiIndex):
                df_i.columns = df_i.columns.get_level_values(0)
            if df_i.empty or len(df_d) < 15:
                continue

            tr = pd.concat([
                df_d["High"] - df_d["Low"],
                (df_d["High"] - df_d["Close"].shift()).abs(),
                (df_d["Low"] - df_d["Close"].shift()).abs()
            ], axis=1).max(axis=1)
            atr_rs = float(tr.rolling(14).mean().iloc[-1])

            latest_date = df_i.index[-1].date()
            today_df = df_i[df_i.index.date == latest_date].copy()
            if today_df.empty:
                continue

            ltp = float(today_df["Close"].iloc[-1])
            tp = (today_df["High"] + today_df["Low"] + today_df["Close"]) / 3
            vwap = float((tp * today_df["Volume"]).cumsum().iloc[-1] / max(float(today_df["Volume"].cumsum().iloc[-1]), 1))
            ema9 = float(today_df["Close"].ewm(span=9, adjust=False).mean().iloc[-1])

            alert_key = None
            msg = ""
            if side in ("PENDING LONG", "PENDING SHORT"):
                is_pl = (side == "PENDING LONG")
                ref_ltp = float(pos.get("ref_ltp", ltp))
                wait_for_up = (entry >= ref_ltp)
                dist_pct = (abs(entry - ltp) / max(ltp, 1)) * 100
                triggered = (ltp >= entry) if wait_for_up else (ltp <= entry)

                if triggered:
                    alert_key = "ENTRY_TRIGGERED"
                    msg = f"🚀 *ENTRY TRIGGERED ({side}): {sym}*\nLTP: ₹{ltp:.2f} reached Planned Entry ₹{entry}!\nAction: Execute entry now | SL: ₹{init_sl} | Target: ₹{target} | Qty: {qty}"
                elif dist_pct <= 0.50:
                    alert_key = "ENTRY_NEARBY"
                    msg = f"🔔 *APPROACHING ENTRY ({side}): {sym}*\nLTP: ₹{ltp:.2f} is within {dist_pct:.2f}% of Planned Entry ₹{entry}!\nAction: Keep order ready | SL: ₹{init_sl} | Target: ₹{target}"
                elif (is_pl and ltp <= init_sl) or ((not is_pl) and ltp >= init_sl):
                    alert_key = "ENTRY_INVALID"
                    msg = f"❌ *SETUP INVALIDATED BEFORE ENTRY: {sym}*\nLTP: ₹{ltp:.2f} breached SL ₹{init_sl}. Cancel pending order."
                if alert_key and sent_today.get(f"GUARD_{sym}_{alert_key}") != "SENT":
                    guardian_alerts.append(msg)
                    sent_today[f"GUARD_{sym}_{alert_key}"] = "SENT"
                continue

            if side == "LONG":
                pnl = round((ltp - entry) * qty, 2)
                risk = max(entry - init_sl, entry * 0.003)
                r_mult = round((ltp - entry) / risk, 2)
                trail_sl = round(
                    max(
                        init_sl,
                        entry if r_mult >= 0.8 else init_sl,
                        min(vwap, ema9) * 0.998 if r_mult >= 1.2 else init_sl
                    ),
                    2
                )

                if ltp <= init_sl:
                    alert_key = "STOP_HIT"
                    msg = (
                        f"🚨 *EXIT ALERT (SL HIT): {sym} LONG*\n"
                        f"LTP: ₹{ltp:.2f} | Entry: ₹{entry} | P&L: ₹{pnl}\n"
                        f"Action: *Exit immediately to cap loss.*"
                    )
                elif r_mult >= 0.8 and ltp < trail_sl:
                    alert_key = "PROFIT_SAVE_EXIT"
                    msg = (
                        f"🛡️ *PROFIT-SAVE EXIT: {sym} LONG*\n"
                        f"LTP: ₹{ltp:.2f} broke Trailing SL ₹{trail_sl} | Locked P&L: ₹{pnl}\n"
                        f"Action: *Exit now to protect profit.*"
                    )
                elif ltp >= target:
                    rev_tgt = round(ltp + 0.75 * atr_rs, 2)
                    alert_key = "TARGET_HIT"
                    msg = (
                        f"🎯 *TARGET REACHED: {sym} LONG*\n"
                        f"LTP: ₹{ltp:.2f} (Target ₹{target} hit!) | Live P&L: +₹{pnl}\n"
                        f"Action: *Book 60–70% profit now. If holding runner, raise SL to ₹{trail_sl} & revise Target to ₹{rev_tgt}.*"
                    )
                elif r_mult >= 1.2:
                    alert_key = "TRAIL_UPDATE"
                    msg = (
                        f"📈 *REVISE STOP-LOSS UP: {sym} LONG (+{r_mult}R)*\n"
                        f"LTP: ₹{ltp:.2f} | Live P&L: +₹{pnl}\n"
                        f"Action: *Move SL up from ₹{init_sl} to ₹{trail_sl} (risk-free profit lock).*"
                    )
            else:
                pnl = round((entry - ltp) * qty, 2)
                risk = max(init_sl - entry, entry * 0.003)
                r_mult = round((entry - ltp) / risk, 2)
                trail_sl = round(
                    min(
                        init_sl,
                        entry if r_mult >= 0.8 else init_sl,
                        max(vwap, ema9) * 1.002 if r_mult >= 1.2 else init_sl
                    ),
                    2
                )
                if ltp >= init_sl:
                    alert_key = "STOP_HIT"
                    msg = (
                        f"🚨 *EXIT ALERT (SL HIT): {sym} SHORT*\n"
                        f"LTP: ₹{ltp:.2f} | Entry: ₹{entry} | P&L: ₹{pnl}\n"
                        f"Action: *Cover short immediately.*"
                    )
                elif r_mult >= 0.8 and ltp > trail_sl:
                    alert_key = "PROFIT_SAVE_EXIT"
                    msg = (
                        f"🛡️ *PROFIT-SAVE EXIT: {sym} SHORT*\n"
                        f"LTP: ₹{ltp:.2f} broke Trailing SL ₹{trail_sl} | Locked P&L: ₹{pnl}\n"
                        f"Action: *Cover now to protect profit.*"
                    )
                elif ltp <= target:
                    rev_tgt = round(ltp - 0.75 * atr_rs, 2)
                    alert_key = "TARGET_HIT"
                    msg = (
                        f"🎯 *TARGET REACHED: {sym} SHORT*\n"
                        f"LTP: ₹{ltp:.2f} (Target ₹{target} hit!) | Live P&L: +₹{pnl}\n"
                        f"Action: *Book 60–70% profit now. If holding runner, lower SL to ₹{trail_sl} & revise Target to ₹{rev_tgt}.*"
                    )
                elif r_mult >= 1.2:
                    alert_key = "TRAIL_UPDATE"
                    msg = (
                        f"📉 *REVISE STOP-LOSS DOWN: {sym} SHORT (+{r_mult}R)*\n"
                        f"LTP: ₹{ltp:.2f} | Live P&L: +₹{pnl}\n"
                        f"Action: *Lower SL from ₹{init_sl} to ₹{trail_sl} (risk-free profit lock).*"
                    )
            if alert_key and sent_today.get(f"GUARD_{sym}_{alert_key}") != "SENT":
                guardian_alerts.append(msg)
                sent_today[f"GUARD_{sym}_{alert_key}"] = "SENT"
        except Exception:
            continue
    return guardian_alerts
def get_fno_tickers():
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
def run_alert_scan(capital=100000, risk_pct=1.0):
    now_ist = datetime.now(IST)
    today_str = now_ist.strftime("%Y-%m-%d")
    is_eod_window = time(15, 10) <= now_ist.time() <= time(15, 35)
    is_btst_window = time(15, 5) <= now_ist.time() <= time(15, 25)
    is_market_hours = (now_ist.weekday() < 5) and (time(9, 15) <= now_ist.time() <= time(15, 35))
    if not is_market_hours:
        print("Outside NSE market hours (9:15 AM - 3:35 PM IST). Skipping scan.")
        return
    sent_today = load_sent_state(today_str)
    all_messages = []
    rebal_msg = check_nifty50_rebalancing()
    if rebal_msg:
        all_messages.append(rebal_msg)

    active_positions = load_active_positions()
    if active_positions:
        guard_msgs = check_open_positions_guardian(active_positions, sent_today)
        all_messages.extend(guard_msgs)
    tickers = get_fno_tickers()
    data_d = yf.download(tickers, period="6mo", interval="1d", group_by="ticker", progress=False, threads=True)
    data_i = yf.download(tickers, period="5d", interval="5m", group_by="ticker", progress=False, threads=True)
    candidates = []
    max_risk = capital * (risk_pct / 100)
    for ticker in tickers:
        try:
            df_d = data_d[ticker].dropna(how="all")
            df_i = data_i[ticker].dropna(how="all")
            if len(df_d) < 55 or df_i.empty:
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
            atr_pct = (atr_14 / pdc) * 100
            daily_ranges = (high_d - low_d).iloc[-8:-1]
            is_nr7 = bool(float(daily_ranges.iloc[-1]) <= float(daily_ranges.min()) * 1.02)
            ema_20 = float(close_d.ewm(span=20, adjust=False).mean().iloc[-1])
            ema_50 = float(close_d.ewm(span=50, adjust=False).mean().iloc[-1])
            high_10d = float(high_d.iloc[-11:-1].max())
            avg_vol_20d = float(df_d["Volume"].iloc[-21:-1].mean())
            d_vol_ratio = round(float(df_d["Volume"].iloc[-1]) / avg_vol_20d, 2) if avg_vol_20d > 0 else 1.0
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
            vol_spike = round(float(today_df["Volume"].iloc[-1]) / avg_5m_vol, 1) if avg_5m_vol > 0 else 1.0
            sym = ticker.replace(".NS", "")            
            adx_14 = round(float(compute_adx(high_d, low_d, close_d, 14).iloc[-1]), 1)
            if pd.isna(adx_14):
                adx_14 = 0.0
            clv = round(
                float(compute_clv(float(today_df["High"].iloc[-1]), float(today_df["Low"].iloc[-1]), ltp)),
                2,
            )

            # Enforce same institutional gate as app.py: reject chop (ADX < 25) and weak closes (|CLV| < 0.40)
            if adx_14 < 25.0 or abs(clv) < 0.40:
                continue

            if is_nr7 and len(today_df) >= 6:
                recent_6 = today_df.iloc[-6:]
                coil_pct = ((float(recent_6["High"].max()) - float(recent_6["Low"].min())) / max(ltp, 1)) * 100
                if coil_pct <= 0.65 and sent_today.get(f"COIL_{sym}") != "SENT":
                    # Single-directional bias based on VWAP & CLV (no two-sided hedging)
                    if clv >= 0.40 and ltp >= vwap:
                        trig = round(max(pdh, orb_high), 2)
                        c_sl = round(min(vwap, orb_low) * 0.997, 2)
                        c_tgt = round(trig + (trig - c_sl) * 3.0, 2)
                        c_qty = max(1, int(max_risk / max(trig - c_sl, 0.5)))
                        coil_msg = (
                            f"💥 *ASYMMETRIC COIL LONG (1:3 R:R): {sym}*\n"
                            f"LTP: ₹{ltp:.2f} | Entry > ₹{trig} | SL: ₹{c_sl} | Target: ₹{c_tgt} | Qty: {c_qty}\n"
                            f"ADX: {adx_14} | CLV: +{clv} | RVOL: {rvol}x"
                        )
                    elif clv <= -0.40 and ltp < vwap:
                        trig = round(min(pdl, orb_low), 2)
                        c_sl = round(max(vwap, orb_high) * 1.003, 2)
                        c_tgt = round(trig - (c_sl - trig) * 3.0, 2)
                        c_qty = max(1, int(max_risk / max(c_sl - trig, 0.5)))
                        coil_msg = (
                            f"💥 *ASYMMETRIC COIL SHORT (1:3 R:R): {sym}*\n"
                            f"LTP: ₹{ltp:.2f} | Entry < ₹{trig} | SL: ₹{c_sl} | Target: ₹{c_tgt} | Qty: {c_qty}\n"
                            f"ADX: {adx_14} | CLV: {clv} | RVOL: {rvol}x"
                        )
                    else:
                        coil_msg = ""

                    if coil_msg:
                        candidates.append({"score": rvol + (adx_14 / 25.0) + 1.5, "sym": sym, "chg": day_chg_pct, "text": coil_msg})
                        sent_today[f"COIL_{sym}"] = "SENT"

            if atr_pct >= 1.2 and rvol >= 1.15:
                tier = None
                msg = ""
                if ltp > pdh and ltp > vwap and ltp > orb_high and rvol >= 1.3 and clv >= 0.40:
                    tier = "L1"
                    sl = round(max(pdh, vwap) * 0.997, 2)
                    t1 = round(ltp + (ltp - sl) * 2.5, 2)
                    qty = max(1, int(max_risk / max(ltp - sl, 0.5)))
                    msg = f"🟢 *A+ INTRADAY LONG (1:2.5 R:R): {sym}*\nLTP: ₹{ltp:.2f} (+{day_chg_pct:.2f}%) | ADX: {adx_14} | CLV: +{clv} | RVOL: {rvol}x\nSL: ₹{sl} | Target: ₹{t1} | MIS Qty: {qty}"
                elif ltp > vwap and ltp > orb_high and day_chg_pct >= 1.0 and clv >= 0.40:
                    tier = "L2"
                    sl = round(vwap * 0.996, 2)
                    t1 = round(ltp + (ltp - sl) * 2.5, 2)
                    qty = max(1, int(max_risk / max(ltp - sl, 0.5)))
                    msg = f"🟢 *TREND PULLBACK LONG (1:2.5 R:R): {sym}*\nLTP: ₹{ltp:.2f} (+{day_chg_pct:.2f}%) | ADX: {adx_14} | CLV: +{clv} | RVOL: {rvol}x\nSL: ₹{sl} | Target: ₹{t1} | MIS Qty: {qty}"
                elif vol_spike >= 2.2 and ltp > vwap and ltp > ema9_5m and day_chg_pct >= 0.7 and clv >= 0.40:
                    tier = "SCALP_L"
                    sl = round(ltp * 0.995, 2)
                    t1 = round(ltp + (ltp - sl) * 2.0, 2)
                    qty = max(1, int(max_risk / max(ltp * 0.005, 0.5)))
                    msg = f"⚡ *SCALP BUY ({vol_spike}x 5m Vol): {sym}*\nLTP: ₹{ltp:.2f} (+{day_chg_pct:.2f}%) | ADX: {adx_14} | CLV: +{clv}\nSL: ₹{sl} | Target: ₹{t1} | MIS Qty: {qty}"
                elif ltp < pdl and ltp < vwap and ltp < orb_low and rvol >= 1.3 and clv <= -0.40:
                    tier = "S1"
                    sl = round(min(pdl, vwap) * 1.003, 2)
                    t1 = round(ltp - (sl - ltp) * 2.5, 2)
                    qty = max(1, int(max_risk / max(sl - ltp, 0.5)))
                    msg = f"🔴 *A+ INTRADAY SHORT (1:2.5 R:R): {sym}*\nLTP: ₹{ltp:.2f} ({day_chg_pct:.2f}%) | ADX: {adx_14} | CLV: {clv} | RVOL: {rvol}x\nSL: ₹{sl} | Target: ₹{t1} | MIS Qty: {qty}"
                elif ltp < vwap and ltp < orb_low and day_chg_pct <= -1.0 and clv <= -0.40:
                    tier = "S2"
                    sl = round(vwap * 1.004, 2)
                    t1 = round(ltp - (sl - ltp) * 2.5, 2)
                    qty = max(1, int(max_risk / max(sl - ltp, 0.5)))
                    msg = f"🔴 *TREND PULLBACK SHORT (1:2.5 R:R): {sym}*\nLTP: ₹{ltp:.2f} ({day_chg_pct:.2f}%) | ADX: {adx_14} | CLV: {clv} | RVOL: {rvol}x\nSL: ₹{sl} | Target: ₹{t1} | MIS Qty: {qty}"
                elif vol_spike >= 2.2 and ltp < vwap and ltp < ema9_5m and day_chg_pct <= -0.7 and clv <= -0.40:
                    tier = "SCALP_S"
                    sl = round(ltp * 1.005, 2)
                    t1 = round(ltp - (sl - ltp) * 2.0, 2)
                    qty = max(1, int(max_risk / max(ltp * 0.005, 0.5)))
                    msg = f"⚡ *SCALP SELL ({vol_spike}x 5m Vol): {sym}*\nLTP: ₹{ltp:.2f} ({day_chg_pct:.2f}%) | ADX: {adx_14} | CLV: {clv}\nSL: ₹{sl} | Target: ₹{t1} | MIS Qty: {qty}"

                if tier and sent_today.get(sym) != tier and sent_today.get(sym) not in ("L1", "S1"):
                    candidates.append({"score": rvol + (adx_14 / 25.0), "sym": sym, "chg": day_chg_pct, "text": msg})
                    sent_today[sym] = tier
                        # --- 3:05 PM - 3:25 PM IST Live BTST / STBT Closing Imbalance Alerts ---
            if is_btst_window:
                d_clv = round(
                    float(
                        compute_clv(
                            float(high_d.iloc[-1]), float(low_d.iloc[-1]), ltp
                        )
                    ),
                    2,
                )
                if (
                    ltp > vwap
                    and ltp > ema_20
                    and adx_14 >= 22.0
                    and d_clv >= 0.60
                    and d_vol_ratio >= 1.25
                    and 1.0 <= day_chg_pct <= 7.0
                    and sent_today.get(f"BTST_{sym}") != "SENT"
                ):
                    btst_sl = round(max(vwap, ltp - 0.75 * atr_14), 2)
                    btst_tgt = round(ltp + (ltp - btst_sl) * 2.5, 2)
                    btst_qty = max(1, int(max_risk / max(ltp - btst_sl, 0.5)))
                    candidates.append({
                        "score": d_vol_ratio + (d_clv * 2.0) + (adx_14 / 25.0),
                        "sym": sym,
                        "chg": day_chg_pct,
                        "text": (
                            f"🌙 *BTST LONG ALERT (3:05–3:25 PM Window): {sym}*\n"
                            f"CMP: ₹{ltp:.2f} (+{day_chg_pct:.2f}%) | Daily CLV: +{d_clv} | Vol: {d_vol_ratio}x | ADX: {adx_14}\n"
                            f"Entry: Before 3:29 PM (CNC/NRML) | SL: ₹{btst_sl} | Next-Morning Target: ₹{btst_tgt} | Qty: {btst_qty}\n"
                            f"Exit Rule: *Book 60–70% between 9:15–10:00 AM tomorrow.*"
                        ),
                    })
                    sent_today[f"BTST_{sym}"] = "SENT"

                elif (
                    ltp < vwap
                    and ltp < ema_20
                    and adx_14 >= 22.0
                    and d_clv <= -0.60
                    and d_vol_ratio >= 1.25
                    and -7.0 <= day_chg_pct <= -1.0
                    and sent_today.get(f"STBT_{sym}") != "SENT"
                ):
                    stbt_sl = round(min(vwap, ltp + 0.75 * atr_14), 2)
                    stbt_tgt = round(ltp - (stbt_sl - ltp) * 2.5, 2)
                    stbt_qty = max(1, int(max_risk / max(stbt_sl - ltp, 0.5)))
                    candidates.append({
                        "score": d_vol_ratio + (abs(d_clv) * 2.0) + (adx_14 / 25.0),
                        "sym": sym,
                        "chg": day_chg_pct,
                        "text": (
                            f"🌙 *STBT SHORT ALERT (3:05–3:25 PM Window): {sym}*\n"
                            f"CMP: ₹{ltp:.2f} ({day_chg_pct:.2f}%) | Daily CLV: {d_clv} | Vol: {d_vol_ratio}x | ADX: {adx_14}\n"
                            f"Entry: Before 3:29 PM (F&O Fut/Opt) | SL: ₹{stbt_sl} | Next-Morning Target: ₹{stbt_tgt} | Qty: {stbt_qty}\n"
                            f"Exit Rule: *Cover 60–70% between 9:15–10:00 AM tomorrow.*"
                        ),
                    })
                    sent_today[f"STBT_{sym}"] = "SENT"

            if is_eod_window and ltp > ema_20 > ema_50 and ltp >= high_10d * 0.995 and d_vol_ratio >= 1.3 and clv >= 0.40:
                if sent_today.get(f"SWING_{sym}") != "DONE":
                    sw_sl = round(ltp - 1.5 * atr_14, 2)
                    sw_t1 = round(ltp + 3.75 * atr_14, 2)
                    sw_qty = max(1, int(max_risk / max(1.5 * atr_14, 1.0)))
                    candidates.append({
                        "score": d_vol_ratio + (adx_14 / 25.0),
                        "sym": sym,
                        "chg": day_chg_pct,
                        "text": f"🌊 *SWING CALL (3–15D, 1:2.5 R:R): {sym}*\nCMP: ₹{ltp:.2f} | ADX: {adx_14} | CLV: +{clv} | Vol: {d_vol_ratio}x\nSL: ₹{sw_sl} | Target: ₹{sw_t1} | CNC Qty: {sw_qty}"
                    })
                    sent_today[f"SWING_{sym}"] = "DONE"

        except Exception:
            continue
    candidates.sort(key=lambda x: x["score"], reverse=True)
    top_cands = candidates[:5]
    if top_cands:
        nse_sess = create_nse_session()
        for c in top_cands:
            oi_tag = fetch_nse_oi_buildup(nse_sess, c["sym"], c["chg"])
            all_messages.append(f"{c['text']}\nDerivatives: *{oi_tag}*")
    save_sent_state(today_str, sent_today)
    dashboard_link = "https://" + "nse-ai-screener-sachin.streamlit.app"
    if all_messages:
        header = f"🏛️ *NSE Institutional Desk & Position Guardian ({now_ist.strftime('%I:%M %p IST')})*\n\n"
        body = "\n\n".join(all_messages)
        footer = f"\n\n🔗 [Open Live Dashboard & Guardian]({dashboard_link})"
        send_telegram(header + body + footer)
    else:
        print(f"Scan complete ({now_ist.strftime('%I:%M %p IST')}) — No new unalerted setups or position exits.")
if __name__ == "__main__":
    run_alert_scan()

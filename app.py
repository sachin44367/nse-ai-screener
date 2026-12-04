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
    is_manual = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    is_eod_window = time(15, 10) <= now_ist.time() <= time(15, 35)

    if now_ist.weekday() >= 5 or not (time(9, 15) <= now_ist.time() <= time(15, 35)):
        if os.environ.get("GITHUB_EVENT_NAME") == "schedule":
            print("Outside NSE market hours. Skipping scan.")
            return

    sent_today = load_sent_state(today_str)
    tickers = get_fno_tickers()

    data_d = yf.download(tickers, period="6mo", interval="1d", group_by="ticker", progress=False, threads=True)
    data_i = yf.download(tickers, period="5d", interval="5m", group_by="ticker", progress=False, threads=True)

    intraday_candidates = []
    swing_candidates = []
    max_risk = capital * (risk_pct / 100)

    for ticker in tickers:
        try:
            df_d = data_d[ticker].dropna(how="all")
            df_i = data_i[ticker].dropna(how="all")
            if len(df_d) < 55 or df_i.empty:
                continue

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
            atr_pct = (atr_14 / pdc) * 100

            ema_20 = float(close_d.ewm(span=20, adjust=False).mean().iloc[-1])
            ema_50 = float(close_d.ewm(span=50, adjust=False).mean().iloc[-1])
            high_10d = float(df_d["High"].iloc[-11:-1].max())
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

            # 1. SCALPING & INTRADAY ALERTS
            if atr_pct >= 1.2 and rvol >= 1.15:
                tier = None
                label = ""
                sl = t1 = 0.0
                qty = 0
                if ltp > pdh and ltp > vwap and ltp > orb_high and rvol >= 1.3:
                    tier, label = "L1", f"🟢 *A+ INTRADAY LONG: {sym}*"
                    sl = round(max(pdh, vwap) * 0.997, 2)
                    t1 = round(ltp + (ltp - sl) * 1.5, 2)
                    qty = int(max_risk / max(ltp - sl, 0.5))
                elif ltp > vwap and ltp > orb_high and day_chg_pct >= 1.0:
                    tier, label = "L2", f"🟢 *TREND LONG: {sym}*"
                    sl = round(vwap * 0.996, 2)
                    t1 = round(ltp + (ltp - sl) * 1.5, 2)
                    qty = int(max_risk / max(ltp - sl, 0.5))
                elif vol_spike >= 2.2 and ltp > vwap and ltp > ema9_5m and day_chg_pct >= 0.7:
                    tier, label = "SCALP_L", f"⚡ *SCALP BUY (5m Spike {vol_spike}x): {sym}*"
                    sl = round(ltp * 0.995, 2)
                    t1 = round(ltp * 1.008, 2)
                    qty = int(max_risk / max(ltp * 0.005, 0.5))
                elif ltp < pdl and ltp < vwap and ltp < orb_low and rvol >= 1.3:
                    tier, label = "S1", f"🔴 *A+ INTRADAY SHORT: {sym}*"
                    sl = round(min(pdl, vwap) * 1.003, 2)
                    t1 = round(ltp - (sl - ltp) * 1.5, 2)
                    qty = int(max_risk / max(sl - ltp, 0.5))
                elif ltp < vwap and ltp < orb_low and day_chg_pct <= -1.0:
                    tier, label = "S2", f"🔴 *TREND SHORT: {sym}*"
                    sl = round(vwap * 1.004, 2)
                    t1 = round(ltp - (sl - ltp) * 1.5, 2)
                    qty = int(max_risk / max(sl - ltp, 0.5))
                elif vol_spike >= 2.2 and ltp < vwap and ltp < ema9_5m and day_chg_pct <= -0.7:
                    tier, label = "SCALP_S", f"⚡ *SCALP SELL (5m Spike {vol_spike}x): {sym}*"
                    sl = round(ltp * 1.005, 2)
                    t1 = round(ltp * 0.992, 2)
                    qty = int(max_risk / max(ltp * 0.005, 0.5))

                if tier and sent_today.get(sym) != tier and sent_today.get(sym) not in ("L1", "S1"):
                    intraday_candidates.append({
                        "sym": sym, "tier": tier, "label": label, "ltp": ltp, "chg": day_chg_pct,
                        "rvol": rvol, "sl": sl, "t1": t1, "qty": qty
                    })

            # 2. SWING / POSITIONAL CALLS (Sent at EOD 3:10-3:35 PM IST or Manual Run)
            if (is_eod_window or is_manual) and ltp > ema_20 > ema_50 and ltp >= high_10d * 0.995 and d_vol_ratio >= 1.3:
                if sent_today.get(f"SWING_{sym}") != "DONE":
                    sw_sl = round(ltp - 1.5 * atr_14, 2)
                    sw_t1 = round(ltp + 3.0 * atr_14, 2)
                    sw_qty = int(max_risk / max(1.5 * atr_14, 1.0))
                    swing_candidates.append((
                        d_vol_ratio,
                        f"🌊 *SWING CALL (3–15D): {sym}*\n"
                        f"CMP: ₹{ltp:.2f} | Vol: {d_vol_ratio}x 20D Avg\n"
                        f"SL: ₹{sw_sl} | Target: ₹{sw_t1} | CNC Qty: {sw_qty}"
                    ))
                    sent_today[f"SWING_{sym}"] = "DONE"
        except Exception:
            continue

    intraday_candidates.sort(key=lambda x: x["rvol"], reverse=True)
    top_intra = intraday_candidates[:5]
    messages = []

    if top_intra:
        nse_sess = create_nse_session()
        for c in top_intra:
            oi_tag = fetch_nse_oi_buildup(nse_sess, c["sym"], c["chg"])
            messages.append(
                f"{c['label']}\n"
                f"LTP: ₹{c['ltp']:.2f} ({c['chg']:+.2f}%) | RVOL: {c['rvol']}x | *{oi_tag}*\n"
                f"SL: ₹{c['sl']} | T1: ₹{c['t1']} | MIS Qty: {c['qty']}"
            )
            sent_today[c["sym"]] = c["tier"]

    if swing_candidates:
        swing_candidates.sort(key=lambda x: x[0], reverse=True)
        for _, sw_msg in swing_candidates[:3]:
            messages.append(sw_msg)

    save_sent_state(today_str, sent_today)
    dashboard_link = "https://" + "nse-ai-screener-sachin.streamlit.app"

    if messages:
        header = f"📊 *NSE Multi-Horizon Desk Alert ({now_ist.strftime('%I:%M %p IST')})*\n\n"
        body = "\n\n".join(messages)
        footer = f"\n\n🔗 [Open Multi-Horizon Dashboard]({dashboard_link})"
        send_telegram(header + body + footer)
    elif is_manual:
        send_telegram(f"✅ *Multi-Horizon Scan Complete ({now_ist.strftime('%I:%M %p IST')})* — No new unalerted calls right now.")


if __name__ == "__main__":
    run_alert_scan()

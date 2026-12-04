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
    "PFC.NS", "RECLTD.NS", "BHEL.NS", "HAL.NS", "ONGC.NS", "COALINDIA.NS"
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


def resolve_chat_id():
    if CHAT_ID:
        return CHAT_ID
    if not BOT_TOKEN:
        return ""
    try:
        requests.get(f"{BASE_TG_URL}/deleteWebhook", timeout=8)
        resp = requests.get(f"{BASE_TG_URL}/getUpdates", timeout=8).json()
        for item in reversed(resp.get("result", [])):
            chat = item.get("message", {}).get("chat", {})
            if "id" in chat:
                detected_id = str(chat["id"])
                print(f"SAVE THIS IN GITHUB SECRETS AS TELEGRAM_CHAT_ID: {detected_id}")
                return detected_id
    except Exception as e:
        print(f"Chat ID lookup error: {e}")
    return ""


def send_telegram(msg, target_chat_id):
    if not BOT_TOKEN or not target_chat_id:
        print("ERROR: Missing BOT_TOKEN or TELEGRAM_CHAT_ID in GitHub Secrets.")
        return
    r = requests.post(
        f"{BASE_TG_URL}/sendMessage",
        json={"chat_id": target_chat_id, "text": msg, "parse_mode": "Markdown"},
        timeout=10
    )
    print("Telegram API status:", r.status_code)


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

    # Skip outside NSE hours (9:15 AM - 3:25 PM IST) unless triggered manually
    if not is_manual:
        if now_ist.weekday() >= 5 or not (time(9, 15) <= now_ist.time() <= time(15, 25)):
            print("Outside NSE market hours. Skipping scheduled scan.")
            return

    target_chat_id = resolve_chat_id()
    sent_today = load_sent_state(today_str)
    tickers = get_fno_tickers()

    data_d = yf.download(tickers, period="20d", interval="1d", group_by="ticker", progress=False, threads=True)
    data_i = yf.download(tickers, period="5d", interval="5m", group_by="ticker", progress=False, threads=True)

    new_alerts = []
    max_risk = capital * (risk_pct / 100)

    for ticker in tickers:
        try:
            df_d = data_d[ticker].dropna(how="all")
            df_i = data_i[ticker].dropna(how="all")
            if len(df_d) < 15 or df_i.empty:
                continue

            pdc = float(df_d["Close"].iloc[-2])
            pdh = float(df_d["High"].iloc[-2])
            pdl = float(df_d["Low"].iloc[-2])

            tr = pd.concat([
                df_d["High"] - df_d["Low"],
                (df_d["High"] - df_d["Close"].shift()).abs(),
                (df_d["Low"] - df_d["Close"].shift()).abs()
            ], axis=1).max(axis=1)
            atr_pct = (float(tr.rolling(14).mean().iloc[-2]) / pdc) * 100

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

            # Lowered ATR floor to 1.2% so steady PSU/Bank trends like BANKBARODA are captured
            if atr_pct < 1.2 or rvol < 1.15:
                continue

            sym = ticker.replace(".NS", "")
            setup_tier = None
            alert_text = ""

            # LONG SETUPS
            if ltp > pdh and ltp > vwap and ltp > orb_high and rvol >= 1.3:
                setup_tier = "L1"
                sl = round(max(pdh, vwap) * 0.997, 2)
                t1 = round(ltp + (ltp - sl) * 1.5, 2)
                qty = int(max_risk / max(ltp - sl, 0.5))
                alert_text = (
                    f"🟢 *A+ LONG (PDH+ORB+VWAP): {sym}*\n"
                    f"LTP: ₹{ltp:.2f} (+{day_chg_pct:.2f}%) | RVOL: {rvol}x | VWAP: ₹{vwap:.2f}\n"
                    f"SL: ₹{sl} | T1: ₹{t1} | MIS Qty: {qty}"
                )
            elif ltp > vwap and ltp > orb_high and day_chg_pct >= 1.0:
                setup_tier = "L2"
                sl = round(vwap * 0.996, 2)
                t1 = round(ltp + (ltp - sl) * 1.5, 2)
                qty = int(max_risk / max(ltp - sl, 0.5))
                alert_text = (
                    f"🟢 *TREND LONG (ORB+VWAP Hold): {sym}*\n"
                    f"LTP: ₹{ltp:.2f} (+{day_chg_pct:.2f}%) | RVOL: {rvol}x | PDH: ₹{pdh:.2f}\n"
                    f"SL: ₹{sl} | T1: ₹{t1} | MIS Qty: {qty}"
                )

            # SHORT SETUPS
            elif ltp < pdl and ltp < vwap and ltp < orb_low and rvol >= 1.3:
                setup_tier = "S1"
                sl = round(min(pdl, vwap) * 1.003, 2)
                t1 = round(ltp - (sl - ltp) * 1.5, 2)
                qty = int(max_risk / max(sl - ltp, 0.5))
                alert_text = (
                    f"🔴 *A+ SHORT (PDL+ORB+VWAP): {sym}*\n"
                    f"LTP: ₹{ltp:.2f} ({day_chg_pct:.2f}%) | RVOL: {rvol}x | VWAP: ₹{vwap:.2f}\n"
                    f"SL: ₹{sl} | T1: ₹{t1} | MIS Qty: {qty}"
                )
            elif ltp < vwap and ltp < orb_low and day_chg_pct <= -1.0:
                setup_tier = "S2"
                sl = round(vwap * 1.004, 2)
                t1 = round(ltp - (sl - ltp) * 1.5, 2)
                qty = int(max_risk / max(sl - ltp, 0.5))
                alert_text = (
                    f"🔴 *TREND SHORT (ORB+VWAP Breakdown): {sym}*\n"
                    f"LTP: ₹{ltp:.2f} ({day_chg_pct:.2f}%) | RVOL: {rvol}x | PDL: ₹{pdl:.2f}\n"
                    f"SL: ₹{sl} | T1: ₹{t1} | MIS Qty: {qty}"
                )

            # Send only if new today or upgraded from Tier 2 to Tier 1
            if setup_tier:
                prev_tier = sent_today.get(sym)
                if prev_tier != setup_tier and not (prev_tier in ("L1", "S1")):
                    new_alerts.append((rvol, alert_text))
                    sent_today[sym] = setup_tier
        except Exception:
            continue

    save_sent_state(today_str, sent_today)
    dashboard_link = "https://" + "nse-ai-screener-sachin.streamlit.app"

    if new_alerts:
        new_alerts.sort(key=lambda x: x[0], reverse=True)
        header = f"📊 *NSE Live Alert ({now_ist.strftime('%I:%M %p IST')})*\n\n"
        body = "\n\n".join([a[1] for a in new_alerts[:7]])
        footer = f"\n\n🔗 [Open Live Dashboard]({dashboard_link})"
        send_telegram(header + body + footer, target_chat_id)
    elif is_manual:
        send_telegram(
            f"✅ *Manual Scan Complete ({now_ist.strftime('%I:%M %p IST')})* — No new unalerted setups right now.",
            target_chat_id
        )


if __name__ == "__main__":
    run_alert_scan()

import os
import re
import io
import pytz
import requests
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime

IST = pytz.timezone("Asia/Kolkata")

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
    "INDUSINDBK.NS", "BEL.NS", "HAL.NS", "TRENT.NS", "DLF.NS", "ETERNAL.NS"
]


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
                print(f"AUTO-DETECTED YOUR TELEGRAM_CHAT_ID: {detected_id}")
                return detected_id
    except Exception as e:
        print(f"Chat ID lookup error: {e}")
    return ""


def send_telegram(msg, target_chat_id):
    if not BOT_TOKEN or not target_chat_id:
        print("Missing BOT_TOKEN or CHAT_ID. Send 'hi' to your bot in Telegram and re-run.")
        return
    r = requests.post(
        f"{BASE_TG_URL}/sendMessage",
        json={"chat_id": target_chat_id, "text": msg, "parse_mode": "Markdown"},
        timeout=10
    )
    print("Telegram API status:", r.status_code, r.text)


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
    return FALLBACK_FNO


def run_alert_scan(capital=100000, risk_pct=1.0):
    target_chat_id = resolve_chat_id()
    now_ist = datetime.now(IST)
    tickers = get_fno_tickers()
    data_d = yf.download(tickers, period="20d", interval="1d", group_by="ticker", progress=False, threads=True)
    data_i = yf.download(tickers, period="5d", interval="5m", group_by="ticker", progress=False, threads=True)

    alerts = []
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

            if rvol >= 1.5 and atr_pct >= 1.8:
                sym = ticker.replace(".NS", "")
                if ltp > pdh and ltp > vwap and ltp > orb_high:
                    sl = round(max(pdh, vwap) * 0.997, 2)
                    t1 = round(ltp + (ltp - sl) * 1.5, 2)
                    qty = int(max_risk / max(ltp - sl, 0.5))
                    alerts.append(
                        f"🟢 *BUY / LONG: {sym}*\n"
                        f"LTP: ₹{ltp:.2f} (+{day_chg_pct:.2f}%) | RVOL: {rvol}x\n"
                        f"SL: ₹{sl} | T1: ₹{t1} | MIS Qty: {qty}"
                    )
                elif ltp < pdl and ltp < vwap and ltp < orb_low:
                    sl = round(min(pdl, vwap) * 1.003, 2)
                    t1 = round(ltp - (sl - ltp) * 1.5, 2)
                    qty = int(max_risk / max(sl - ltp, 0.5))
                    alerts.append(
                        f"🔴 *SELL / SHORT: {sym}*\n"
                        f"LTP: ₹{ltp:.2f} ({day_chg_pct:.2f}%) | RVOL: {rvol}x\n"
                        f"SL: ₹{sl} | T1: ₹{t1} | MIS Qty: {qty}"
                    )
        except Exception:
            continue

    dashboard_link = "https://" + "nse-ai-screener-sachin.streamlit.app"
    if alerts:
        header = f"📊 *NSE A+ Intraday Alert ({now_ist.strftime('%I:%M %p IST')})*\n\n"
        body = "\n\n".join(alerts[:6])
        footer = f"\n\n🔗 [Open Live Dashboard]({dashboard_link})"
        send_telegram(header + body + footer, target_chat_id)
    else:
        send_telegram(
            f"✅ *NSE Alert Bot Connected!* ({now_ist.strftime('%I:%M %p IST')}) — No new A+ ORB+VWAP setups right now.",
            target_chat_id
        )


if __name__ == "__main__":
    run_alert_scan()

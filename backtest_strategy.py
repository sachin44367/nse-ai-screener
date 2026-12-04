import yfinance as yf
import pandas as pd
import numpy as np

TEST_UNIVERSE = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS",
    "SBIN.NS", "BHARTIARTL.NS", "AXISBANK.NS", "LT.NS", "M&M.NS",
    "MARUTI.NS", "SUNPHARMA.NS", "NTPC.NS", "TATASTEEL.NS", "HINDALCO.NS",
    "BAJFINANCE.NS", "ADANIENT.NS", "BEL.NS", "TRENT.NS", "BANKBARODA.NS"
]

def compute_rsi(series, period=14):
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(period).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def run_historical_backtest(
    tickers=TEST_UNIVERSE,
    period="3y",
    med_ema=20,
    slow_ema=50,
    atr_sl_mult=1.5,
    atr_tgt_mult=3.0,
    round_trip_cost_pct=0.15
):
    """
    Backtests the Swing Breakout + EMA Trend + Volume Expansion strategy over 3 years of NSE data.
    Includes realistic Indian STT, brokerage, exchange charges & slippage (0.15% round-trip).
    """
    print(f"Downloading {period} daily OHLCV history for {len(tickers)} NSE stocks...")
    raw_data = yf.download(tickers, period=period, interval="1d", group_by="ticker", progress=False, threads=True)

    trades = []

    for ticker in tickers:
        try:
            df = raw_data[ticker].dropna(how="all").copy()
            if len(df) < 100:
                continue

            close = df["Close"]
            high = df["High"]
            low = df["Low"]
            vol = df["Volume"]

            df["EMA_MED"] = close.ewm(span=med_ema, adjust=False).mean()
            df["EMA_SLOW"] = close.ewm(span=slow_ema, adjust=False).mean()
            df["RSI"] = compute_rsi(close, 14)

            tr = pd.concat([
                high - low,
                (high - close.shift()).abs(),
                (low - close.shift()).abs()
            ], axis=1).max(axis=1)
            df["ATR"] = tr.rolling(14).mean()
            df["HIGH_10D"] = high.rolling(10).max().shift(1)
            df["VOL_AVG_20D"] = vol.rolling(20).mean().shift(1)

            in_trade = False
            entry_price = 0.0
            stop_loss = 0.0
            target_price = 0.0
            entry_date = None

            for i in range(60, len(df)):
                row = df.iloc[i]
                dt = df.index[i].strftime("%Y-%m-%d")

                if in_trade:
                    # Check Stop-Loss first (conservative worst-case intrabar assumption)
                    if float(row["Low"]) <= stop_loss:
                        exit_price = stop_loss
                        gross_pct = ((exit_price - entry_price) / entry_price) * 100
                        net_pct = gross_pct - round_trip_cost_pct
                        trades.append({
                            "Symbol": ticker.replace(".NS", ""),
                            "Entry Date": entry_date,
                            "Exit Date": dt,
                            "Entry": round(entry_price, 2),
                            "Exit": round(exit_price, 2),
                            "Outcome": "STOP_LOSS",
                            "Net Return %": round(net_pct, 2)
                        })
                        in_trade = False
                    # Check Target Hit
                    elif float(row["High"]) >= target_price:
                        exit_price = target_price
                        gross_pct = ((exit_price - entry_price) / entry_price) * 100
                        net_pct = gross_pct - round_trip_cost_pct
                        trades.append({
                            "Symbol": ticker.replace(".NS", ""),
                            "Entry Date": entry_date,
                            "Exit Date": dt,
                            "Entry": round(entry_price, 2),
                            "Exit": round(exit_price, 2),
                            "Outcome": "TARGET_HIT",
                            "Net Return %": round(net_pct, 2)
                        })
                        in_trade = False
                    # Trail Stop-Loss to Breakeven once trade moves +1.5x ATR in favor
                    elif float(row["Close"]) >= entry_price + (atr_sl_mult * float(row["ATR"])):
                        stop_loss = max(stop_loss, entry_price)
                else:
                    # Entry Condition: Trend Alignment + 10D Breakout + RSI Filter + Volume Expansion
                    cond_trend = float(row["Close"]) > float(row["EMA_MED"]) > float(row["EMA_SLOW"])
                    cond_breakout = float(row["Close"]) >= float(row["HIGH_10D"])
                    cond_rsi = 52 <= float(row["RSI"]) <= 74
                    cond_vol = float(row["Volume"]) >= 1.3 * float(row["VOL_AVG_20D"])

                    if cond_trend and cond_breakout and cond_rsi and cond_vol and not pd.isna(row["ATR"]):
                        in_trade = True
                        entry_date = dt
                        entry_price = float(row["Close"])
                        atr_val = float(row["ATR"])
                        stop_loss = entry_price - (atr_sl_mult * atr_val)
                        target_price = entry_price + (atr_tgt_mult * atr_val)
        except Exception:
            continue

    results_df = pd.DataFrame(trades)
    if results_df.empty:
        print("No historical trades triggered with current parameters.")
        return

    total_trades = len(results_df)
    wins = results_df[results_df["Net Return %"] > 0]
    losses = results_df[results_df["Net Return %"] <= 0]
    win_rate = (len(wins) / total_trades) * 100
    avg_win = wins["Net Return %"].mean() if not wins.empty else 0.0
    avg_loss = losses["Net Return %"].mean() if not losses.empty else 0.0
    gross_profit = wins["Net Return %"].sum()
    gross_loss = abs(losses["Net Return %"].sum())
    profit_factor = round(gross_profit / max(gross_loss, 0.01), 2)
    expectancy = round(results_df["Net Return %"].mean(), 2)

    print("\n================ 3-YEAR NSE BACKTEST REPORT ================")
    print(f"Total Closed Trades     : {total_trades}")
    print(f"Win Rate                : {win_rate:.2f}%")
    print(f"Average Winning Trade   : +{avg_win:.2f}% (after costs)")
    print(f"Average Losing Trade    : {avg_loss:.2f}% (after costs)")
    print(f"Profit Factor           : {profit_factor}")
    print(f"Net Expectancy / Trade  : {expectancy:+.2f}%")
    print("============================================================\n")
    print("Sample Recent Backtested Trades:")
    print(results_df.tail(15).to_string(index=False))

if __name__ == "__main__":
    run_historical_backtest()

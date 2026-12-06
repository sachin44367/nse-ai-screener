# 🛠️ NSE Institutional Desk — System Blueprint & Troubleshooting Playbook

## 1. Architecture & Cloud Trigger Map
* **Dashboard (`app.py` on Streamlit Cloud):** Multi-tab NSE F&O & Beyond-F&O screener, anti-overlap Plotly charts, Active & Proposed Position Guardian (`active_positions.json`), and Gemini AI Research Desk (`gemini-3.5-flash-lite`).
* **Telegram Bot (`alert_bot.py` on GitHub Actions):** Runs every 2 minutes (`09:00–15:58 IST`, Mon–Fri) via external webhook POST from `cron-job.org` (`workflow_dispatch`) with zero PC uptime needed.
* **Secrets Location (Never Hardcode):**
  * **Streamlit Cloud (`Settings → Secrets`):** `GEMINI_API_KEY`, `GITHUB_TOKEN` (classic token with `repo` + `workflow` scopes).
  * **GitHub (`Settings → Secrets and variables → Actions`):** `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.

---

## 2. Quick Troubleshooting Cheat Sheet

| Issue / Error | Root Cause | Instant Fix |
| :--- | :--- | :--- |
| **`Failed to resolve 'github.comsachin44367'`** | Missing `api.` and `/repos/` in `url` inside `app.py`. | Ensure `load_github_positions` & `save_github_positions` use `"https://api." + "git" + "hub" + ".com/repos/" + f"{GITHUB_REPO}/contents/{POSITIONS_PATH}"`. |
| **`Gemini Error: 404 NOT_FOUND`** | Deprecated model name (`gemini-2.5-flash`) or `models.list()` fallback loop. | Call `vc.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)` directly with current IST year (`get_ist_now().year`). |
| **`ValueError` on `fig.add_hline` (Daily Chart)** | Index or newly listed stock returned `NaN`/`inf` for 63-day swing levels. | Guard `add_hline` inside `for m in merged:` with `if not np.isfinite(y_val): continue`. |
| **Overlapping Right-Margin Chart Pills** | Multiple price levels within `0.6%`–`1.2%` of each other. | Keep `merged` deduplication + `min_gap = total_y_range * 0.036` vertical repulsion + hover markers (`hovermode="closest"`). |
| **Crowded Daily Candles / ISO Dates** | `strftime` ran after `go.Candlestick` or `xaxis` stayed continuous. | Convert `plot_df.index` via `strftime` **before** `go.Candlestick`, set `bargap=0.55`, and use `type="category"` with monthly `tickvals`. |
| **False `ENTRY TRIGGERED` on `PENDING SHORT`** | Planned entry above LTP triggered `ltp <= entry` immediately. | Store `ref_ltp` when saving; check `ltp >= entry` if `entry >= ref_ltp` (bounce short), else `ltp <= entry` (breakdown short). |
| **`IndentationError` / `NameError` After Edit** | Missing `def` header or 4-space misalignment in GitHub web editor. | Always verify `def ...` starts at column `0` and `if`/`for`/`try` blocks indent cleanly in multiples of `4` spaces. |

---

## 3. Backtest-Validated Strategy & Guardian Rules
1. **Morning High-Beta 15m Intraday (`09:30–12:00 IST`):** `ATR >= 1.8%`, `15m Vol >= 1.8x`, Nifty-aligned, `PDH/PDL + ORB + VWAP + 9 EMA` breakout; SL trails to breakeven at `+1R`, Target `2R` (`1.65` PF).
2. **EOD Long-Term Core Bounce (`15:10–15:35 IST`):** `Nifty > 50 EMA`, `EMA50 > SMA200`, confirmed green reversal bounce off `50 EMA`; Close-only trailing SL `< 100 EMA`, Target `+30%` (`2.17` PF).
3. **EOD Short-Term Positional (`15:10–15:35 IST`):** `Nifty > 50 EMA`, `Close > EMA50 > SMA200`, `Close >= 97% of 52W High`, `Vol >= 1.2x`; Close-only trailing SL `< 50 EMA`, Target `+15%` (`1.83` PF).
4. **Pre-Entry & Active Position Guardian (`09:15–15:35 IST`):** Watches `active_positions.json` every 2 minutes for `0.50%` near-entry alerts, entry triggers, `0.35%` near-SL warnings, VWAP/9EMA breakdowns, `+1.2R` trailing SL updates, and `±0.75 ATR` runner revisions.

---

## 4. Universal LLM Context Prompt (Paste Into Any New Chat)
> *"Act as Head of Quantitative Prop Trading (NSE/BSE) & Staff Python Architect. Maintain `sachin44367/nse-ai-screener` (`app.py` on Streamlit Cloud + `alert_bot.py` triggered every 2 min via `cron-job.org` -> GitHub Actions). Strictly enforce IST (`Asia/Kolkata`), `gemini-3.5-flash-lite`, `ref_ltp`-aware `PENDING LONG/SHORT` + `LONG/SHORT` Position Guardian rules (`active_positions.json`), anti-overlap categorical Plotly charts (`bargap=0.55`), and the 5-year NSE backtested parameters (15m Intraday 1.65 PF, EOD Core Bounce 2.17 PF, EOD 52W High 1.83 PF). Provide self-contained, 4-space indented Python blocks under 130 lines with exact anchor lines."*

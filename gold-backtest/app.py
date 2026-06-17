"""
Gold SMA-crossover backtester (Flask + yfinance).
Mirrors the oil-products backtester: SMA crossover on a single price series,
with stat cards, price+SMA chart, equity curve, and a trade log.

Run locally:
    pip install -r requirements.txt
    python app.py
Then open http://localhost:5000
"""

from flask import Flask, render_template, request, jsonify
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime

app = Flask(__name__)

# ---- Strategy presets (the "tabs" in the UI) -------------------------------
PRESETS = {
    "gold_trend":  {"label": "Gold trend 40/120", "symbol": "GC=F", "fast": 40,  "slow": 120},
    "fast_2050":   {"label": "Fast 20/50",        "symbol": "GC=F", "fast": 20,  "slow": 50},
    "golden_cross":{"label": "Golden cross 50/200","symbol": "GC=F", "fast": 50, "slow": 200},
}

START_CAPITAL = 1_000_000
CONTRACT_MULT = 100          # GC futures = 100 oz; PnL = price move x 100 per unit
DEFAULT_START = "2014-01-01"


def fetch_prices(symbol, start=DEFAULT_START):
    """Download daily OHLC and return a clean close-price Series."""
    df = yf.download(symbol, start=start, progress=False, auto_adjust=True)
    if df is None or df.empty:
        raise RuntimeError(f"No data returned for {symbol}")
    # yfinance can return a MultiIndex on columns for a single ticker
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    close = df["Close"].dropna()
    close.index = pd.to_datetime(close.index)
    return close


def run_backtest(symbol, fast, slow, start=DEFAULT_START):
    """SMA crossover: long when fast SMA > slow SMA, flat otherwise."""
    px = fetch_prices(symbol, start)

    sma_fast = px.rolling(int(fast)).mean()
    sma_slow = px.rolling(int(slow)).mean()

    # signal: 1 = long, 0 = flat. Shift by 1 day to avoid lookahead.
    signal = (sma_fast > sma_slow).astype(int)
    position = signal.shift(1).fillna(0)

    # daily price change in dollars per contract
    daily_ret = px.diff().fillna(0) * CONTRACT_MULT
    strat_pnl = daily_ret * position
    equity = START_CAPITAL + strat_pnl.cumsum()

    # ---- trade log: detect entries/exits from position changes -------------
    trades = []
    pos_changes = position.diff().fillna(position.iloc[0] if len(position) else 0)
    entry_price = None
    entry_equity = None
    for date, chg in pos_changes.items():
        price = float(px.loc[date])
        if chg > 0:  # entered long
            entry_price = price
            entry_equity = float(equity.loc[date])
            trades.append({
                "date": date.strftime("%Y-%m-%d"),
                "side": "BUY",
                "level": round(price, 2),
                "pnl": None,
                "reason": f"SMA {int(fast)}/{int(slow)} bullish",
            })
        elif chg < 0:  # exited long
            pnl = None
            if entry_equity is not None:
                pnl = round(float(equity.loc[date]) - entry_equity, 0)
            trades.append({
                "date": date.strftime("%Y-%m-%d"),
                "side": "SELL",
                "level": round(price, 2),
                "pnl": pnl,
                "reason": f"SMA {int(fast)}/{int(slow)} bearish",
            })
            entry_price = None
            entry_equity = None

    # ---- performance stats -------------------------------------------------
    final_equity = float(equity.iloc[-1])
    total_return = (final_equity / START_CAPITAL - 1) * 100

    daily_eq_ret = equity.pct_change().dropna()
    sharpe = 0.0
    if daily_eq_ret.std() > 0:
        sharpe = float(daily_eq_ret.mean() / daily_eq_ret.std() * np.sqrt(252))

    running_max = equity.cummax()
    drawdown = (equity - running_max) / running_max
    max_dd = float(drawdown.min() * 100)

    closed = [t for t in trades if t["pnl"] is not None]
    wins = [t for t in closed if t["pnl"] > 0]
    win_pct = (len(wins) / len(closed) * 100) if closed else 0.0

    # ---- series for charts (downsample-friendly) ---------------------------
    chart = {
        "dates":    [d.strftime("%Y-%m-%d") for d in px.index],
        "price":    [round(float(v), 2) for v in px.values],
        "smaFast":  [None if pd.isna(v) else round(float(v), 2) for v in sma_fast.values],
        "smaSlow":  [None if pd.isna(v) else round(float(v), 2) for v in sma_slow.values],
        "equity":   [round(float(v), 0) for v in equity.values],
    }

    return {
        "stats": {
            "totalReturn": round(total_return, 2),
            "sharpe": round(sharpe, 2),
            "maxDrawdown": round(max_dd, 2),
            "trades": len(closed),
            "winPct": round(win_pct, 1),
            "finalEquity": round(final_equity, 2),
            "priceRange": f"{round(float(px.min()),0):.0f} to {round(float(px.max()),0):.0f}",
        },
        "chart": chart,
        "trades": trades,
    }


@app.route("/")
def index():
    return render_template("index.html", presets=PRESETS)


@app.route("/backtest")
def backtest():
    preset = request.args.get("preset", "gold_trend")
    fast = request.args.get("fast", type=int)
    slow = request.args.get("slow", type=int)

    cfg = PRESETS.get(preset, PRESETS["gold_trend"])
    symbol = cfg["symbol"]
    if fast is None:
        fast = cfg["fast"]
    if slow is None:
        slow = cfg["slow"]

    if fast >= slow:
        return jsonify({"error": "Fast SMA must be less than Slow SMA."}), 400

    try:
        result = run_backtest(symbol, fast, slow)
        result["meta"] = {"symbol": symbol, "fast": fast, "slow": slow,
                          "label": cfg["label"]}
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)

# Gold Backtester

SMA-crossover backtester for COMEX gold futures (GC=F), built with Flask + yfinance.
Same engine and layout as the oil-products backtester: stat cards, price + SMA chart,
equity curve, and a trade log. Pulls live daily data when you run it.

## Run locally

```bash
pip install -r requirements.txt
python app.py
```

Open http://localhost:5000

## Deploy to Render

1. Push this folder to a GitHub repo.
2. On render.com → New → Web Service → connect the repo.
3. Render auto-detects `render.yaml`. Or set manually:
   - Build: `pip install -r requirements.txt`
   - Start: `gunicorn app:app`
4. Deploy. First load takes a few seconds while it fetches gold data.

## How it works

- Strategy: long when fast SMA > slow SMA, flat otherwise. Signals shifted 1 day (no lookahead).
- PnL: price change × 100 (GC contract = 100 oz) while in position.
- Stats: total return, annualized Sharpe, max drawdown, trades, win %, final equity.

## Adding more assets (oil, silver, etc.)

Edit the `PRESETS` dict in `app.py`. The engine is symbol-agnostic:

```python
PRESETS = {
    "gold_trend":  {"label": "Gold trend 40/120", "symbol": "GC=F", "fast": 40, "slow": 120},
    "oil_trend":   {"label": "WTI trend 40/120",  "symbol": "CL=F", "fast": 40, "slow": 120},
    "silver":      {"label": "Silver 20/50",      "symbol": "SI=F", "fast": 20, "slow": 50},
}
```

Each preset becomes a tab in the UI. `GC=F` gold, `CL=F` WTI crude, `SI=F` silver,
`BZ=F` Brent. To show both gold and oil with a dropdown, the presets already
support different symbols — just add the oil ones above.

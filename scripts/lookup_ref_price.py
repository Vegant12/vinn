# scripts/lookup_ref_price.py -- throwaway, Phase 1 only. Do NOT add yfinance to project deps.
import yfinance as yf
import pandas as pd

TARGETS = {"BBCA": "2025-12-19", "BBRI": "2026-06-10", "CBDK": "2026-03-02"}

for ticker, day in TARGETS.items():
    d = pd.Timestamp(day)
    df = yf.Ticker(f"{ticker}.JK").history(
        start=(d - pd.Timedelta(days=6)).date().isoformat(),
        end=(d + pd.Timedelta(days=6)).date().isoformat(),
        auto_adjust=False,
    )
    assert not df.empty, f"{ticker}: empty frame -- yfinance fails silently, never trust this"
    rows = df[df.index.date == d.date()]          # exact date match; index is tz-aware 00:00+07:00
    assert len(rows) == 1, f"{ticker}: {day} is not a trading day, or duplicate bars"
    print(ticker, day, "close=", float(rows["Close"].iloc[0]))
    print(ticker, "actions since first_covered:")
    print(yf.Ticker(f"{ticker}.JK").actions.loc[day:])

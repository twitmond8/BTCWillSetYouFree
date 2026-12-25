import pandas as pd
import yfinance as yf

WEEKLY_INVESTMENT = 100.0
YEARS_LIST = list(range(1, 11))

# 1. Download 10+ years of daily BTC-USD data (UTC)
df = yf.download(
    "BTC-USD",
    start="2016-01-01",  # Extra buffer so the 10-year window has full coverage
    interval="1d",
    auto_adjust=True,
    multi_level_index=False,
    progress=False,
)

df = df.dropna(subset=["Close"]).copy()
df.index = pd.to_datetime(df.index)
df.to_csv("btc_10y_daily.csv")

latest_date = df.index.max()
latest_price = float(df["Close"].iloc[-1])

results = []

for years in YEARS_LIST:
    start_date = latest_date - pd.DateOffset(years=years)
    window = df.loc[df.index >= start_date, "Close"]

    # Pick weekly buy dates stepping back every 7 days from the latest date
    buy_dates = pd.date_range(end=latest_date, start=start_date, freq="7D")
    # Match each target buy date to the nearest available trading/data date
    aligned_idx = df.index.get_indexer(buy_dates, method="nearest")
    buy_prices = df["Close"].iloc[aligned_idx]

    num_buys = len(buy_prices)
    total_invested = num_buys * WEEKLY_INVESTMENT
    btc_accumulated = (WEEKLY_INVESTMENT / buy_prices).sum()
    portfolio_value = btc_accumulated * latest_price
    profit_loss = portfolio_value - total_invested
    roi_pct = (profit_loss / total_invested) * 100 if total_invested else 0.0

    results.append(
        {
            "Years": years,
            "Start_Date": window.index.min().strftime("%Y-%m-%d"),
            "Weeks": num_buys,
            "Invested_USD": round(total_invested, 2),
            "Portfolio_Value_USD": round(float(portfolio_value), 2),
            "BTC_Accumulated": round(float(btc_accumulated), 6),
            #"Profit_Loss_USD": round(float(profit_loss), 2),
            #"ROI_Pct": round(float(roi_pct), 2),
        }
    )

summary_df = pd.DataFrame(results)
summary_df.to_csv("btc_dca_1_to_10_years.csv", index=False)

print(f"Latest BTC-USD close ({latest_date.strftime('%Y-%m-%d')}): ${latest_price:,.2f}\n")
print(summary_df.to_string(index=False))
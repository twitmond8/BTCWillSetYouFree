import os
import re
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

BASE_DIR = Path(__file__).resolve().parent
DAILY_CSV = BASE_DIR / "btc_10y_daily.csv"
DCA_CSV = BASE_DIR / "btc_dca_1_to_10_years.csv"

DEFAULT_START_DATE = "2026-12-29"  # Day 1
EASTERN_TZ = ZoneInfo("America/New_York")

TOKEN_URL = "https://api.x.com/2/oauth2/token"
TWEETS_URL = "https://api.x.com/2/tweets"

URL_PATTERN = re.compile(r"(https?://|www\.)", re.IGNORECASE)


def _parse_bool_env(name: str, default: bool = True) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def _tracking_day(daily_df: pd.DataFrame | None = None) -> int:
    start_raw = os.getenv("TRACKING_START_DATE", DEFAULT_START_DATE).strip()
    if start_raw:
        start_day = datetime.strptime(start_raw, "%Y-%m-%d").date()
        today_et = datetime.now(EASTERN_TZ).date()
        return (today_et - start_day).days + 1

    if daily_df is None or daily_df.empty:
        return 1

    date_col = "Date" if "Date" in daily_df.columns else daily_df.columns[0]
    latest_day = datetime.strptime(str(daily_df[date_col].iloc[-1])[:10], "%Y-%m-%d").date()
    return max(1, (date.today() - latest_day).days + 1)


def format_tweet(daily_csv: Path = DAILY_CSV, dca_csv: Path = DCA_CSV) -> str:
    daily_df = pd.read_csv(daily_csv) if daily_csv.exists() else None
    dca_df = pd.read_csv(dca_csv)

    if "Years" in dca_df.columns:
        dca_df = dca_df.set_index("Years")

    day_num = _tracking_day(daily_df)
    lines = [
        f"Day {day_num} of tracking a $100 weekly DCA into Bitcoin:",
        "",
        "Invested | Portfolio Value",
    ]

    for years in range(1, 11):
        row = dca_df.loc[years]
        invested_k = float(row["Invested_USD"]) / 1000
        value_k = float(row["Portfolio_Value_USD"]) / 1000
        lines.append(f"{years}Y ${invested_k:.1f}k | ${value_k:.1f}k")

    tweet = "\n".join(lines)

    if URL_PATTERN.search(tweet):
        raise ValueError("Refusing to post: tweet contains a URL.")

    return tweet


def refresh_access_token(
    client_id: str, client_secret: str, refresh_token: str
) -> tuple[str, str]:
    resp = requests.post(
        TOKEN_URL,
        data={
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": client_id,
        },
        auth=(client_id, client_secret),
        timeout=30,
    )
    if not resp.ok:
        print(f"Token refresh failed ({resp.status_code}): {resp.text}")
        resp.raise_for_status()

    payload = resp.json()
    access_token = payload.get("access_token")
    new_refresh_token = payload.get("refresh_token") or refresh_token
    if not access_token:
        raise RuntimeError("Token refresh succeeded without returning an access_token.")

    return access_token, new_refresh_token


def post_tweet(access_token: str, text: str) -> str:
    if URL_PATTERN.search(text):
        raise ValueError("Refusing to post: tweet contains a URL.")

    resp = requests.post(
        TWEETS_URL,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        },
        json={"text": text},
        timeout=30,
    )
    if not resp.ok:
        print(f"Post failed ({resp.status_code}): {resp.text}")
        resp.raise_for_status()

    data = resp.json().get("data", {})
    return str(data.get("id", ""))


def main() -> None:
    tweet = format_tweet()
    dry_run = _parse_bool_env("DRY_RUN", default=True)

    print("Target account: @BtcWillSetUFree")
    print(f"Length: {len(tweet)} chars")
    print("--- Tweet Preview ---")
    print(tweet)
    print("---------------------")

    if dry_run:
        print("DRY_RUN is enabled; skipping OAuth refresh and X API post.")
        return

    client_id = _require_env("X_CLIENT_ID")
    client_secret = _require_env("X_CLIENT_SECRET")
    refresh_token = _require_env("X_REFRESH_TOKEN")

    access_token, new_refresh_token = refresh_access_token(
        client_id=client_id,
        client_secret=client_secret,
        refresh_token=refresh_token,
    )

    token_file = os.getenv("NEW_REFRESH_TOKEN_FILE", "").strip()
    if token_file and new_refresh_token:
        Path(token_file).write_text(new_refresh_token, encoding="utf-8")

    tweet_id = post_tweet(access_token=access_token, text=tweet)
    print(f"Posted tweet ID: {tweet_id}")


if __name__ == "__main__":
    main()
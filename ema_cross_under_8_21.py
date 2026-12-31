import json
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import yfinance as yf

SCANNER_NAME = "EMA Cross Under 8_21"
DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK", "")
IST = ZoneInfo("Asia/Kolkata")
STATE_FILE = "alerted.json"

WATCHLIST = [
    "HYUNDAI", "FORCEMOT", "ATHERENERG", "ASHOKLEY", "BAJAJ-AUTO",
    "BHARATFORG", "BOSCHLTD", "EICHERMOT", "HEROMOTOCO", "M&M",
    "MARUTI", "TIINDIA", "MOTHERSON", "SONACOMS", "TVSMOTOR",
    "TMPV", "UNOMINDA", "RADICO", "DABUR", "PATANJALI",
    "VBL", "GODREJCP", "UNITDSPR", "ITC", "HINDUNILVR",
    "BRITANNIA", "NESTLEIND", "COLPAL", "TATACONSUM", "MARICO",
    "TATAELXSI", "SAGILITY", "KPITTECH", "INFY", "OFSS",
    "PERSISTENT", "WIPRO", "HCLTECH", "TECHM", "TCS",
    "MPHASIS", "LTM", "COFORGE", "NATIONALUM", "HINDZINC",
    "APLAPOLLO", "NMDC", "HINDALCO", "VEDL", "ADANIENT",
    "SAIL", "JSWSTEEL", "TATASTEEL", "JINDALSTEL", "CIPLA",
    "DRREDDY", "LAURUSLABS", "TORNTPHARM", "MANKIND", "GLENMARK",
    "AUROPHARMA", "LUPIN", "ALKEM", "BIOCON", "ZYDUSLIFE",
    "SUNPHARMA", "DIVISLAB", "CUB", "UJJIVANSFB", "KARURVYSYA",
    "AUBANK", "IDFCFIRSTB", "AXISBANK", "INDUSINDBK", "KOTAKBANK",
    "FEDERALBNK", "HDFCBANK", "ICICIBANK", "YESBANK", "BANDHANBNK",
    "RBLBANK", "CANBK", "MAHABANK", "INDIANB", "BANKBARODA",
    "BANKINDIA", "UNIONBANK", "PNB", "SBIN", "SHRIRAMFIN",
    "NAM-INDIA", "SBICARD", "PNBHOUSING", "PAYTM", "MOTILALOFS",
    "MFSL", "MCX", "MANAPPURAM", "LICHSGFIN", "KFINTECH",
    "JIOFIN", "HDFCAMC", "CDSL", "CAMS", "BSE",
    "BAJAJFINSV", "ANGELONE", "ANANDRATHI", "ABCAPITAL", "360ONE",
    "BAJFINANCE", "CHOLAFIN", "MUTHOOTFIN", "LTF", "PHOENIXLTD",
    "LODHA", "OBEROIRLTY", "PRESTIGE", "DLF", "GODREJPROP",
    "ACUTAAS", "FORTIS", "APOLLOHOSP", "MAXHEALTH", "HAVELLS",
    "DIXON", "TITAN", "KALYANKJIL", "CROMPTON", "BLUESTARCO",
    "PGEL", "VOLTAS", "AMBER", "COALINDIA", "OIL",
    "PETRONET", "GAIL", "ONGC", "RELIANCE", "IOC",
    "BPCL", "HINDPETRO", "ICICIGI", "SBILIFE", "POLICYBZR",
    "LICI", "ICICILIFE", "HDFCLIFE", "RECLTD", "PFC",
    "IRFC", "VMM", "TRENT", "SWIGGY", "DMART",
    "NYKAA", "NAUKRI", "JUBLFOOD", "INDHOTEL", "ETERNAL",
    "PAGEIND", "ASIANPAINT", "WAAREEENER", "SYRMA", "SUZLON",
    "SUPREMEIND", "SIEMENS", "PREMIERENE", "POWERINDIA", "POLYCAB",
    "KEI", "KAYNES", "GVT&D", "ENRIN", "CUMMINSIND",
    "CGPOWER", "BHEL", "ASTRAL", "APARINDS", "ABB",
    "MAZDOCK", "HAL", "DATAPATTNS", "COCHINSHIP", "BEL",
    "BDL", "UPL", "SRF", "SOLARINDS", "PIIND",
    "PIDILITIND", "NAVINFLUOR", "COROMANDEL", "ULTRACEMCO", "SHREECEM",
    "GRASIM", "AMBUJACEM", "RVNL", "NBCC", "LT",
    "INDIGO", "GMRAIRPORT", "DELHIVERY", "CONCOR", "ADANIPORTS",
    "INDUSTOWER", "IDEA", "BHARTIARTL", "TATAPOWER", "POWERGRID",
    "NTPC", "NHPC", "JSWENERGY", "ADANIPOWER", "ADANIGREEN",
    "ADANIENSOL",
]

def load_state():
    if not os.path.exists(STATE_FILE):
        return {}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as state_file:
            loaded = json.load(state_file)
        return loaded if isinstance(loaded, dict) else {}
    except (OSError, json.JSONDecodeError) as error:
        print(f"State file could not be read; starting with empty state: {error}")
        return {}


def get_live_price(symbol):
    """Use the latest one-minute Yahoo candle close as the current LTP."""
    history = yf.Ticker(f"{symbol}.NS").history(period="1d", interval="1m")
    if history.empty:
        return None
    close = pd.to_numeric(history["Close"], errors="coerce").dropna()
    return float(close.iloc[-1]) if not close.empty else None


def get_batch_live_prices():
    """Fetch latest one-minute closes for the watchlist in one Yahoo request."""
    tickers = [f"{symbol}.NS" for symbol in WATCHLIST]
    try:
        data = yf.download(
            tickers=tickers, period="1d", interval="1m",
            group_by="ticker", threads=True, progress=False,
        )
    except Exception as error:
        print(f"Batch live-price download failed: {error}")
        return {}
    prices = {}
    if data is None or data.empty or not isinstance(data.columns, pd.MultiIndex):
        return prices
    for symbol, ticker in zip(WATCHLIST, tickers):
        try:
            if ticker not in data.columns.get_level_values(0):
                continue
            close = pd.to_numeric(data[ticker]["Close"], errors="coerce").dropna()
            if not close.empty:
                prices[symbol] = float(close.iloc[-1])
        except (KeyError, TypeError, ValueError, IndexError):
            continue
    return prices


def get_daily_ema_values(symbol, live_price):
    """Return developing-day price and EMA values calculated from hlc3."""
    history = yf.Ticker(f"{symbol}.NS").history(period="1y", interval="1d", auto_adjust=False)
    if history is None or history.empty or len(history) < 100:
        raise ValueError(f"insufficient daily history: {0 if history is None else len(history)} rows")

    history = history.sort_index()
    for column in ("High", "Low", "Close"):
        if column not in history.columns:
            raise ValueError(f"daily data missing {column}")

    today = datetime.now(IST).date()
    last_session_date = history.index[-1].date()
    if last_session_date != today:
        raise ValueError(f"no developing daily candle for IST date {today}; latest bar is {last_session_date}")

    high = float(history["High"].iloc[-1])
    low = float(history["Low"].iloc[-1])
    if not all(pd.notna(value) for value in (high, low, live_price)):
        raise ValueError("invalid developing daily OHLC/LTP")

    # Keep all completed daily bars; replace today's Close with the latest LTP.
    hlc3 = (pd.to_numeric(history["High"], errors="coerce")
            + pd.to_numeric(history["Low"], errors="coerce")
            + pd.to_numeric(history["Close"], errors="coerce")) / 3.0
    hlc3.iloc[-1] = (high + low + float(live_price)) / 3.0

    ema8 = hlc3.ewm(span=8, adjust=False).mean()
    ema21 = hlc3.ewm(span=21, adjust=False).mean()

    # The preceding row is the previous completed daily candle.
    previous_side = "above" if float(ema8.iloc[-2]) >= float(ema21.iloc[-2]) else "below"
    current_side = "above" if float(ema8.iloc[-1]) >= float(ema21.iloc[-1]) else "below"
    return {
        "price": float(live_price),
        "previous_side": previous_side,
        "side": current_side,
        "ema8": float(ema8.iloc[-1]),
        "ema21": float(ema21.iloc[-1]),
    }


def send_alert(symbol, price, ema8, ema21, now):
    message = (
        f"{SCANNER_NAME}\n"
        f"{symbol} | 1D | EMA8 crossed below EMA21 (hlc3)\n"
        f"Price: {price:.2f} | EMA8: {ema8:.2f} | EMA21: {ema21:.2f}\n"
        f"Time: {now.strftime('%Y-%m-%d %H:%M')} IST"
    )
    print(f"ALERT: {symbol} EMA8 crossed below EMA21")
    if not DISCORD_WEBHOOK:
        print("DISCORD_WEBHOOK is not configured; alert was not delivered")
        return False
    response = requests.post(DISCORD_WEBHOOK, json={"username": SCANNER_NAME, "content": message}, timeout=15)
    response.raise_for_status()
    return True


def main():
    now = datetime.now(IST)
    today = now.strftime("%Y-%m-%d")
    state = load_state()
    batch_prices = get_batch_live_prices()
    state_changed = False
    alerts_sent = 0
    scanned = 0

    for symbol in WATCHLIST:
        try:
            live_price = batch_prices.get(symbol)
            if live_price is None:
                live_price = get_live_price(symbol)
            if live_price is None:
                raise ValueError("no live LTP available")
            values = get_daily_ema_values(symbol, live_price)
            current = {
                "side": values["side"],
                "last_alert_date": None,
                "ema8": values["ema8"],
                "ema21": values["ema21"],
            }
            previous = state.get(symbol)

            # New/missing symbols are seeded silently; legacy state is never reused.
            if not isinstance(previous, dict) or not all(
                key in previous for key in ("side", "last_alert_date", "ema8", "ema21")
            ):
                state[symbol] = current
                state_changed = True
                scanned += 1
                print(f"{symbol}: seeded silently ({values['side']})")
                continue

            last_alert_date = previous.get("last_alert_date")
            should_alert = (
                previous.get("side") == "above"
                and values["side"] == "below"
                and last_alert_date != today
            )

            if should_alert:
                if send_alert(symbol, values["price"], values["ema8"], values["ema21"], now):
                    current["last_alert_date"] = today
                    alerts_sent += 1
                else:
                    # Do not consume the daily alert slot when delivery failed.
                    current["last_alert_date"] = last_alert_date
            else:
                current["last_alert_date"] = last_alert_date

            if any(previous.get(key) != current[key] for key in current):
                state[symbol] = current
                state_changed = True
            scanned += 1
        except Exception as error:
            print(f"Error scanning {symbol}: {error}")
            continue

        time.sleep(0.15)

    if state_changed:
        with open(STATE_FILE, "w", encoding="utf-8") as state_file:
            json.dump(state, state_file, indent=2, sort_keys=True)
            state_file.write("\n")
        print("State changed; alerted.json updated")
    else:
        print("State unchanged; alerted.json not rewritten")

    print(f"{SCANNER_NAME} complete: scanned={scanned}, alerts_sent={alerts_sent}, state_changed={state_changed}")


if __name__ == "__main__":
    main()

import json
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
import yfinance as yf
import pandas as pd

DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK", "")
IST = ZoneInfo("Asia/Kolkata")
now = datetime.now(IST)
QUARTER_KEY = f"{now.year}-Q{(now.month - 1) // 3 + 1}"

# F&O stocks, sector-wise final list, December 2026. 216 stocks, no indices.
WATCHLIST = [
    "HYUNDAI", "FORCEMOT", "ATHERENERG", "ASHOKLEY", "BAJAJ-AUTO",
    "BHARATFORG", "BOSCHLTD", "EICHERMOT", "HEROMOTOCO", "M&M",
    "MARUTI", "TIINDIA", "MOTHERSON", "SONACOMS", "TVSMOTOR",
    "TMPV", "UNOMINDA", "RADICO", "DABUR", "PATANJALI",
    "VBL", "GODREJCP", "UNITDSPR", "ITC", "HINDUNILVR",
    "BRITANNIA", "NESTLEIND", "COLPAL", "TATACONSUM", "MARICO",
    "TATAELXSI", "SAGILITY", "KPITTECH", "INFY", "OFSS",
    "PERSISTENT", "WIPRO", "HCLTECH", "TECHM", "TCS",
    "MPHASIS", "LTIM", "COFORGE", "NATIONALUM", "HINDZINC",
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

STATE_FILE = "alerted.json"
CPR_GROUP = {"TC", "BC", "CP"}
ALL_LEVELS = ["BC", "CP", "TC", "PrevHigh", "PrevLow", "R125", "S125", "H3", "L3"]

def calculate_levels(prev_high, prev_low, prev_close):
    pivot = (prev_high + prev_low + prev_close) / 3
    bc = (prev_high + prev_low) / 2
    tc = (2 * pivot) - bc
    price_range = prev_high - prev_low
    return {
        "BC": bc,
        "CP": pivot,
        "TC": tc,
        "PrevHigh": prev_high,
        "PrevLow": prev_low,
        "R125": prev_high + price_range * 0.25,
        "S125": prev_low - price_range * 0.25,
        "H3": prev_close + price_range * 1.1 / 4,
        "L3": prev_close - price_range * 1.1 / 4,
    }

def get_quarterly_levels(symbol):
    # Fetch monthly history and select the three completed months in the
    # previous calendar quarter; do not use interval="3mo".
    history = yf.Ticker(f"{symbol}.NS").history(period="12mo", interval="1mo")
    if history.empty:
        return None
    now = datetime.now(IST)
    active_quarter = (now.month - 1) // 3 + 1
    if active_quarter == 1:
        previous_year, previous_quarter = now.year - 1, 4
    else:
        previous_year, previous_quarter = now.year, active_quarter - 1
    selected_periods = {
        (previous_quarter - 1) * 3 + 1,
        (previous_quarter - 1) * 3 + 2,
        (previous_quarter - 1) * 3 + 3,
    }
    selected = history[
        (history.index.year == previous_year)
        & (history.index.month.isin(selected_periods))
    ].sort_index()
    if len(selected) != 3:
        print(
            f"Quarterly history incomplete for {symbol}: "
            f"expected {previous_year}-Q{previous_quarter}, got {len(selected)} rows"
        )
        return None
    prev_quarter_high = float(selected["High"].max())
    prev_quarter_low = float(selected["Low"].min())
    prev_quarter_close = float(selected["Close"].iloc[-1])
    return calculate_levels(prev_quarter_high, prev_quarter_low, prev_quarter_close)

def get_live_price(symbol):
    history = yf.Ticker(f"{symbol}.NS").history(period="1d", interval="1m")
    if history.empty:
        return None
    return float(history["Close"].iloc[-1])

def send_alert(symbol, level, direction):
    title = f"{symbol} has tested quarterly {level}."
    embed = {
        "title": title,
        "color": 0x2ECC71 if direction == "UP" else 0xE74C3C,
    }
    payload = {"username": "MSP Trend Following Scan", "embeds": [embed]}
    print(title)

    if DISCORD_WEBHOOK:
        response = requests.post(DISCORD_WEBHOOK, json=payload, timeout=15)
        response.raise_for_status()

def load_state():
    if not os.path.exists(STATE_FILE):
        return {}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as state_file:
            return json.load(state_file)
    except (OSError, json.JSONDecodeError):
        return {}

def get_batch_live_prices():
    """Fetch one-minute live prices for the full watchlist in one request."""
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
    if data is None or data.empty:
        return prices
    for symbol, ticker in zip(WATCHLIST, tickers):
        try:
            if not isinstance(data.columns, pd.MultiIndex):
                continue
            if ticker not in data.columns.get_level_values(0):
                continue
            close = data[ticker]["Close"].dropna()
            if not close.empty:
                prices[symbol] = float(close.iloc[-1])
        except (KeyError, TypeError, ValueError, IndexError):
            continue
    return prices


def main():
    state = load_state()
    batch_prices = get_batch_live_prices()
    for symbol in WATCHLIST:
        try:
            symbol_state = state.get(symbol, {})
            levels = symbol_state.get("levels")
            if not levels or symbol_state.get("levels_quarter_key") != QUARTER_KEY:
                levels = get_quarterly_levels(symbol)
                time.sleep(0.3)
                if not levels:
                    print(f"No quarterly data for {symbol}")
                    continue
                symbol_state["levels"] = levels
                symbol_state["levels_quarter_key"] = QUARTER_KEY

            live_price = batch_prices.get(symbol)
            if live_price is None:
                live_price = get_live_price(symbol)
                time.sleep(0.3)
            if live_price is None:
                print(f"No live price for {symbol}")
                continue

            stored_quarter_key = symbol_state.get("quarter_key")
            if (
                stored_quarter_key != QUARTER_KEY
                or symbol_state.get("quarter_high") is None
                or symbol_state.get("quarter_low") is None
            ):
                quarter_high = live_price
                quarter_low = live_price
            else:
                quarter_high = float(symbol_state["quarter_high"])
                quarter_low = float(symbol_state["quarter_low"])

            cpr_hit = next(
                (
                    level for level in CPR_GROUP
                    if symbol_state.get(level, {}).get("last_alert_quarter") == QUARTER_KEY
                ),
                None,
            )
            for level in ALL_LEVELS:
                level_price = levels[level]
                level_state = symbol_state.get(level, {})
                previous_side = level_state.get("side")
                last_alert_quarter = level_state.get("last_alert_quarter")
                current_side = "above" if live_price >= level_price else "below"
                if previous_side is None:
                    symbol_state[level] = {
                        "side": current_side,
                        "last_alert_quarter": last_alert_quarter,
                    }
                    continue
                if current_side != previous_side:
                    if level == "PrevLow" and quarter_high >= min(
                        levels["TC"], levels["BC"], levels["CP"]
                    ):
                        print(f"{symbol} PrevLow: muted; quarter high already touched CPR in {QUARTER_KEY}")
                    elif level == "PrevHigh" and quarter_low <= max(
                        levels["TC"], levels["BC"], levels["CP"]
                    ):
                        print(f"{symbol} PrevHigh: muted; quarter low already touched CPR in {QUARTER_KEY}")
                    elif last_alert_quarter == QUARTER_KEY:
                        print(f"{symbol} {level}: already alerted in {QUARTER_KEY}")
                    elif level in CPR_GROUP and cpr_hit is not None:
                        print(f"{symbol} {level}: muted; CPR {cpr_hit} already alerted in {QUARTER_KEY}")
                    else:
                        direction = "UP" if current_side == "above" else "DOWN"
                        send_alert(symbol, level, direction)
                        last_alert_quarter = QUARTER_KEY
                        if level in CPR_GROUP:
                            cpr_hit = level
                symbol_state[level] = {
                    "side": current_side,
                    "last_alert_quarter": last_alert_quarter,
                }

            quarter_high = max(quarter_high, live_price)
            quarter_low = min(quarter_low, live_price)
            new_symbol_state = {
                level: symbol_state[level]
                for level in ALL_LEVELS if level in symbol_state
            }
            new_symbol_state["levels"] = levels
            new_symbol_state["levels_quarter_key"] = QUARTER_KEY
            new_symbol_state["quarter_high"] = quarter_high
            new_symbol_state["quarter_low"] = quarter_low
            new_symbol_state["quarter_key"] = QUARTER_KEY
            state[symbol] = new_symbol_state
        except Exception as error:
            print(f"Error scanning {symbol}: {error}")

    with open(STATE_FILE, "w", encoding="utf-8") as state_file:
        json.dump(state, state_file, indent=2, sort_keys=True)
    print(f"Trend Following Scan complete: {QUARTER_KEY} IST")

if __name__ == "__main__":
    main()

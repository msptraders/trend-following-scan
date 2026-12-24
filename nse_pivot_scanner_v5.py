import json
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
import yfinance as yf

DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK", "")
IST = ZoneInfo("Asia/Kolkata")
MONTH_KEY = datetime.now(IST).strftime("%Y-%m")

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

def get_monthly_levels(symbol):
    history = yf.Ticker(f"{symbol}.NS").history(period="5mo", interval="1mo")
    if len(history) < 2:
        return None

    last_bar = history.index[-1]
    now = datetime.now(IST)
    if last_bar.year == now.year and last_bar.month == now.month:
        previous_month = history.iloc[-2]
    else:
        previous_month = history.iloc[-1]

    return calculate_levels(
        float(previous_month["High"]),
        float(previous_month["Low"]),
        float(previous_month["Close"]),
    )

def get_live_price(symbol):
    history = yf.Ticker(f"{symbol}.NS").history(period="1d", interval="1m")
    if history.empty:
        return None
    return float(history["Close"].iloc[-1])

def send_alert(symbol, level, direction):
    title = f"{symbol} has tested monthly {level}."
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

def main():
    state = load_state()

    for symbol in WATCHLIST:
        try:
            levels = get_monthly_levels(symbol)
            if not levels:
                print(f"No monthly data for {symbol}")
                continue

            live_price = get_live_price(symbol)
            if live_price is None:
                print(f"No live price for {symbol}")
                continue

            symbol_state = state.get(symbol, {})

            # Track the developing monthly high/low. Reset when the calendar
            # month changes or when older state has no stored extrema.
            stored_month_key = symbol_state.get("month_key")
            if (
                stored_month_key != MONTH_KEY
                or symbol_state.get("month_high") is None
                or symbol_state.get("month_low") is None
            ):
                month_high = live_price
                month_low = live_price
            else:
                # Use the prior stored extrema for this run's mute checks.
                # The current live price is incorporated after all checks.
                month_high = float(symbol_state["month_high"])
                month_low = float(symbol_state["month_low"])

            # If any CPR level has alerted this month, all other CPR levels
            # remain muted for this stock until the next calendar month.
            cpr_hit = next(
                (
                    level for level in CPR_GROUP
                    if symbol_state.get(level, {}).get("last_alert_month") == MONTH_KEY
                ),
                None,
            )

            for level in ALL_LEVELS:
                level_price = levels[level]
                level_state = symbol_state.get(level, {})
                previous_side = level_state.get("side")
                last_alert_month = level_state.get("last_alert_month")
                current_side = "above" if live_price >= level_price else "below"

                # First observation establishes a baseline; it does not alert.
                if previous_side is None:
                    symbol_state[level] = {
                        "side": current_side,
                        "last_alert_month": last_alert_month,
                    }
                    continue

                if current_side != previous_side:
                    if level == "PrevLow" and month_high >= min(
                        levels["TC"], levels["BC"], levels["CP"]
                    ):
                        print(f"{symbol} PrevLow: muted; month high already touched CPR in {MONTH_KEY}")
                    elif level == "PrevHigh" and month_low <= max(
                        levels["TC"], levels["BC"], levels["CP"]
                    ):
                        print(f"{symbol} PrevHigh: muted; month low already touched CPR in {MONTH_KEY}")
                    elif last_alert_month == MONTH_KEY:
                        print(f"{symbol} {level}: already alerted in {MONTH_KEY}")
                    elif level in CPR_GROUP and cpr_hit is not None:
                        print(f"{symbol} {level}: muted; CPR {cpr_hit} already alerted in {MONTH_KEY}")
                    else:
                        direction = "UP" if current_side == "above" else "DOWN"
                        send_alert(symbol, level, direction)
                        last_alert_month = MONTH_KEY
                        if level in CPR_GROUP:
                            cpr_hit = level

                symbol_state[level] = {
                    "side": current_side,
                    "last_alert_month": last_alert_month,
                }

            # Update developing monthly extrema only after all level checks.
            month_high = max(month_high, live_price)
            month_low = min(month_low, live_price)

            new_symbol_state = {
                level: symbol_state[level]
                for level in ALL_LEVELS
                if level in symbol_state
            }
            new_symbol_state["month_high"] = month_high
            new_symbol_state["month_low"] = month_low
            new_symbol_state["month_key"] = MONTH_KEY
            state[symbol] = new_symbol_state
            time.sleep(0.3)

        except Exception as error:
            print(f"Error scanning {symbol}: {error}")

    with open(STATE_FILE, "w", encoding="utf-8") as state_file:
        json.dump(state, state_file, indent=2, sort_keys=True)

    print(f"Trend Following Scan complete: {MONTH_KEY} IST")

if __name__ == "__main__":
    main()

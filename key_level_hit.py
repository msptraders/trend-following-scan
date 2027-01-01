import json
import os
import time
from datetime import datetime, date
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import yfinance as yf

SCANNER_NAME = "Key Level Hit"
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

LEVEL_GROUPS = ("PrevHigh", "PrevLow", "CPR", "R125", "S125", "H3", "H4", "L3", "L4")


def quarter_info(today):
    quarter = (today.month - 1) // 3 + 1
    current_start = date(today.year, (quarter - 1) * 3 + 1, 1)
    if quarter == 1:
        previous_start = date(today.year - 1, 10, 1)
    else:
        previous_start = date(today.year, (quarter - 2) * 3 + 1, 1)
    return f"{today.year}-Q{quarter}", current_start, previous_start


def load_state():
    if not os.path.exists(STATE_FILE):
        return {}, True
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
        if not isinstance(loaded, dict):
            return {}, True
        # Any legacy record (or missing quarterly state) triggers a silent migration baseline.
        if not loaded or any(
            not isinstance(value, dict) or "quarter" not in value or "alerted_groups" not in value
            for value in loaded.values()
        ):
            return {}, True
        return loaded, False
    except (OSError, json.JSONDecodeError) as error:
        print(f"State file could not be read; starting with baseline: {error}")
        return {}, True


def valid_symbol_state(record):
    if not isinstance(record, dict):
        return False
    quarter = record.get("quarter")
    groups = record.get("alerted_groups")
    if not isinstance(quarter, str) or len(quarter) != 7:
        return False
    if quarter[4:] not in ("-Q1", "-Q2", "-Q3", "-Q4") or not quarter[:4].isdigit():
        return False
    if not isinstance(groups, dict) or not set(groups).issubset(set(LEVEL_GROUPS)):
        return False
    for group, item in groups.items():
        if not isinstance(item, dict):
            return False
        if not isinstance(item.get("level_value"), (int, float)):
            return False
        if not isinstance(item.get("alert_date"), str):
            return False
        if group == "CPR" and item.get("level_name") not in ("BC", "CP", "TC"):
            return False
    return True


def get_live_price(symbol):
    """Fallback to the latest one-minute Yahoo close when batch data omits a ticker."""
    history = yf.Ticker(f"{symbol}.NS").history(period="1d", interval="1m")
    if history is None or history.empty:
        return None
    close = pd.to_numeric(history["Close"], errors="coerce").dropna()
    return float(close.iloc[-1]) if not close.empty else None


def get_batch_live_prices():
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


def get_quarterly_levels(symbol, live_price, today, current_start, previous_start, baseline_run=False):
    history = yf.Ticker(f"{symbol}.NS").history(
        period="1y", interval="1d", auto_adjust=False
    )
    if history is None or history.empty or len(history) < 100:
        count = 0 if history is None else len(history)
        raise ValueError(f"insufficient 1y daily history ({count} rows)")
    history = history.sort_index()
    required = {"High", "Low", "Close"}
    if not required.issubset(history.columns):
        raise ValueError("daily history missing High/Low/Close columns")

    # Use only completed bars strictly before the current quarter.
    dates = pd.Index([stamp.date() for stamp in history.index])
    previous = history.loc[(dates >= previous_start) & (dates < current_start)]
    if previous.empty:
        raise ValueError(f"no daily bars found for previous quarter starting {previous_start}")

    prev_high = float(pd.to_numeric(previous["High"], errors="coerce").max())
    prev_low = float(pd.to_numeric(previous["Low"], errors="coerce").min())
    prev_close_series = pd.to_numeric(previous["Close"], errors="coerce").dropna()
    if prev_close_series.empty or not all(pd.notna(v) for v in (prev_high, prev_low)):
        raise ValueError("invalid previous-quarter OHLC")
    if live_price is None and not baseline_run:
        raise ValueError("no live LTP available")
    prev_close = float(prev_close_series.iloc[-1])

    today_rows = history.loc[dates == today]
    if today_rows.empty and not baseline_run:
        raise ValueError(f"no developing daily candle for IST date {today}")
    if today_rows.empty:
        day_high = day_low = None
    else:
        highs = pd.to_numeric(today_rows["High"], errors="coerce").dropna()
        lows = pd.to_numeric(today_rows["Low"], errors="coerce").dropna()
        if highs.empty or lows.empty:
            raise ValueError("developing daily candle has invalid High/Low")
        day_high, day_low = float(highs.iloc[-1]), float(lows.iloc[-1])

    span = prev_high - prev_low
    cp = (prev_high + prev_low + prev_close) / 3.0
    bc = (prev_high + prev_low) / 2.0
    tc = cp - bc + cp
    levels = {
        "PrevHigh": prev_high,
        "PrevLow": prev_low,
        "BC": bc,
        "CP": cp,
        "TC": tc,
        "R125": prev_high + span * 0.25,
        "S125": prev_low - span * 0.25,
        "H3": prev_close + span * 1.1 / 4.0,
        "H4": prev_close + span * 1.1 / 2.0,
        "L3": prev_close - span * 1.1 / 4.0,
        "L4": prev_close - span * 1.1 / 2.0,
    }
    # Historical quarter-to-date daily ranges are used only to seed baseline state.
    quarter_to_date = history.loc[(dates >= current_start) & (dates <= today)].copy()
    baseline_groups = {}
    cpr_names = ("BC", "CP", "TC")
    for stamp, row in quarter_to_date.iterrows():
        row_high = pd.to_numeric(pd.Series([row["High"]]), errors="coerce").iloc[0]
        row_low = pd.to_numeric(pd.Series([row["Low"]]), errors="coerce").iloc[0]
        if pd.isna(row_high) or pd.isna(row_low):
            continue
        touch_date = stamp.date().isoformat()
        if "CPR" not in baseline_groups:
            for cpr_name in cpr_names:
                cpr_value = levels[cpr_name]
                if float(row_low) <= cpr_value <= float(row_high):
                    baseline_groups["CPR"] = {
                        "level_name": cpr_name,
                        "level_value": round(cpr_value, 2),
                        "alert_date": touch_date,
                        "baseline": True,
                    }
                    break
        for group in ("PrevHigh", "PrevLow", "R125", "S125", "H3", "H4", "L3", "L4"):
            if group in baseline_groups:
                continue
            level_value = levels[group]
            if float(row_low) <= level_value <= float(row_high):
                baseline_groups[group] = {
                    "level_value": round(level_value, 2),
                    "alert_date": touch_date,
                    "baseline": True,
                }

    return {
        "levels": levels,
        "day_high": day_high,
        "day_low": day_low,
        "price": float(live_price) if live_price is not None else None,
        "baseline_alerted_groups": baseline_groups,
    }


def send_alert_batches(hits):
    if not hits:
        return 0, True
    if not DISCORD_WEBHOOK:
        print("DELIVERY FAILED: DISCORD_WEBHOOK is not configured")
        return 0, False

    display_order = ("CPR", "PrevHigh", "PrevLow", "R125", "S125", "H3", "H4", "L3", "L4")
    group_order = {group: index for index, group in enumerate(display_order)}
    ordered_hits = sorted(
        hits,
        key=lambda hit: (group_order[hit["group"]], hit["symbol"]),
    )
    delivered = 0
    for batch_start in range(0, len(ordered_hits), 10):
        batch = ordered_hits[batch_start:batch_start + 10]
        embeds = []
        for hit in batch:
            level_name = (
                f"CPR {hit['level_name']}" if hit["group"] == "CPR"
                else hit["group"]
            )
            embeds.append({
                "description": (
                    f"**{hit['symbol']}** has tested quarterly **{level_name}**."
                ),
                "color": 15158332,
            })
        try:
            response = requests.post(
                DISCORD_WEBHOOK,
                json={"username": SCANNER_NAME, "embeds": embeds},
                timeout=15,
            )
            response.raise_for_status()
            delivered += len(batch)
            for hit in batch:
                print(
                    f"ALERT SENT: {hit['symbol']} {hit['level_name'] if hit['group'] == 'CPR' else hit['group']}"
                )
        except requests.RequestException as error:
            print(
                f"DELIVERY FAILED: embed batch {batch_start // 10 + 1}: {error}"
            )
            return delivered, False
    return delivered, True


def main():
    now = datetime.now(IST)
    today = now.date()
    quarter_key, current_start, previous_start = quarter_info(today)
    state, baseline_run = load_state()
    batch_prices = get_batch_live_prices()
    state_changed = False
    alerts_sent = 0
    scanned = 0
    pending_hits = []

    if baseline_run:
        print("BASELINE MODE: legacy/missing state detected; no alerts will be sent")

    for symbol in WATCHLIST:
        try:
            live_price = batch_prices.get(symbol)
            if live_price is None and not baseline_run:
                live_price = get_live_price(symbol)
            values = get_quarterly_levels(
                symbol, live_price, today, current_start, previous_start, baseline_run
            )
            scanned += 1

            previous = state.get(symbol)
            # Baseline only for first migration/missing/invalid per-symbol state.
            # A valid state from an earlier quarter follows the normal reset path below.
            symbol_needs_baseline = baseline_run or not valid_symbol_state(previous)
            if symbol_needs_baseline:
                seeded_groups = values["baseline_alerted_groups"]
                state[symbol] = {
                    "quarter": quarter_key,
                    "alerted_groups": seeded_groups,
                }
                state_changed = True
                if seeded_groups:
                    summary = []
                    for group in LEVEL_GROUPS:
                        if group in seeded_groups:
                            item = seeded_groups[group]
                            summary.append(
                                f"CPR({item['level_name']})" if group == "CPR" else group
                            )
                    print(
                        f"{symbol}: baseline seeded, already hit this quarter: "
                        + ", ".join(summary)
                    )
                else:
                    print(f"{symbol}: baseline seeded, no level hit this quarter yet")
                continue

            if previous.get("quarter") != quarter_key:
                previous = {"quarter": quarter_key, "alerted_groups": {}}
                state[symbol] = previous
                state_changed = True
                print(f"{symbol}: new quarter reset to {quarter_key}")

            alerted = previous.setdefault("alerted_groups", {})
            levels = values["levels"]
            day_low, day_high = values["day_low"], values["day_high"]

            # CPR is one shared group; choose only the touched CPR member closest to LTP.
            cpr_hits = [
                (name, levels[name]) for name in ("BC", "CP", "TC")
                if day_low <= levels[name] <= day_high
            ]
            if cpr_hits and "CPR" not in alerted and not baseline_run:
                level_name, level_value = min(
                    cpr_hits, key=lambda item: abs(item[1] - values["price"])
                )
                pending_hits.append({
                    "symbol": symbol,
                    "group": "CPR",
                    "level_name": level_name,
                    "level_value": round(level_value, 2),
                    "price": values["price"],
                })
                print(
                    f"HIT: {symbol} CPR {level_name} "
                    f"level_value={level_value:.2f} price={values['price']:.2f}"
                )

            for group in ("PrevHigh", "PrevLow", "R125", "S125", "H3", "H4", "L3", "L4"):
                level_value = levels[group]
                if group in alerted or not (day_low <= level_value <= day_high):
                    continue
                pending_hits.append({
                    "symbol": symbol,
                    "group": group,
                    "level_name": group,
                    "level_value": round(level_value, 2),
                    "price": values["price"],
                })
                print(
                    f"HIT: {symbol} {group} "
                    f"level_value={level_value:.2f} price={values['price']:.2f}"
                )

        except Exception as error:
            print(f"ERROR {symbol}: {error}")
        time.sleep(0.15)

    delivered_hits, delivery_complete = send_alert_batches(pending_hits)
    alerts_sent = delivered_hits
    if delivery_complete and pending_hits:
        for hit in pending_hits:
            alerted_groups = state[hit["symbol"]]["alerted_groups"]
            if hit["group"] == "CPR":
                alerted_groups["CPR"] = {
                    "level_name": hit["level_name"],
                    "level_value": hit["level_value"],
                    "alert_date": today.isoformat(),
                }
            else:
                alerted_groups[hit["group"]] = {
                    "level_value": hit["level_value"],
                    "alert_date": today.isoformat(),
                }
        state_changed = True

    if state_changed:
        with open(STATE_FILE, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=2, sort_keys=True)
            handle.write("\n")
        print("STATE: alerted.json updated")
    else:
        print("STATE: unchanged")

    print(
        f"{SCANNER_NAME} complete: scanned={scanned}, "
        f"alerts_sent={alerts_sent}, state_changed={state_changed}"
    )


if __name__ == "__main__":
    main()

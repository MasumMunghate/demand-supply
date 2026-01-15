# import MetaTrader5 as mt5
# import pandas as pd
# import numpy as np
# import time
# from datetime import datetime, timedelta
# import smtplib  # For email alerts (optional)
# from email.mime.text import MIMEText
# # For sound alert: Uncomment and install pygame if needed: pip install pygame
# # import pygame
# # pygame.mixer.init()

# # Your 10 pairs (MT5 symbol format)
# pairs = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD",
#          "NZDUSD", "EURGBP", "EURJPY", "GBPJPY", "XAUUSD"]  # Gold as bonus; adjust as needed

# # Config
# HTF = "4"          # 4H for zones (location)
# LTFs = ["2", "1"]  # 2H and 1H for execution/confirmation
# BARS = 500  # Historical bars to load
# LOOP_INTERVAL = 300  # Seconds between checks (5 min)
# ZONE_WIDTH_PCT = 0.002  # Zone width as % of price (adjust for pair volatility)
# MIN_MOVE_PCT = 0.005  # Min strong move to qualify as RBR/DBD
# PROXIMITY_PCT = 0.003   # ~30 pips on EURUSD ~ alert when within 0.3%

# MAX_BASE_CANDLES = 3
# MIN_LEG_IN_CANDLES = 1
# MIN_LEG_OUT_CANDLES = 2  # At least 2 explosive in leg out

# # Email config (optional; fill in for email alerts)
# EMAIL_FROM = "your.email@gmail.com"
# EMAIL_TO = "alerts.to@gmail.com"
# EMAIL_PASS = "your_app_password"  # Use app password for Gmail

# # Dict to store zones per pair: {pair: [{'low': float, 'high': float, 'type': 'demand/supply', 'pattern': str, 'tested': bool, 'formed_at': timestamp}]}
# zones = {pair: [] for pair in pairs}

# # Map timeframe strings to MT5 constants
# timeframe_map = {
#     "1": mt5.TIMEFRAME_H1,
#     "2": mt5.TIMEFRAME_H2,
#     "4": mt5.TIMEFRAME_H4,
#     # Add more if needed, e.g., "day": mt5.TIMEFRAME_D1
# }

# def get_ohlc(pair, timeframe, bars=BARS):
#     """Fetch OHLC from MetaTrader5"""
#     if not mt5.symbol_select(pair, True):
#         print(f"Failed to select symbol {pair}")
#         return None

#     tf = timeframe_map.get(timeframe)
#     if tf is None:
#         print(f"Invalid timeframe: {timeframe}")
#         return None

#     rates = mt5.copy_rates_from_pos(pair, tf, 0, bars)
#     if rates is None or len(rates) == 0:
#         print(f"Error fetching data for {pair}: {mt5.last_error()}")
#         return None

#     df = pd.DataFrame(rates)
#     df['time'] = pd.to_datetime(df['time'], unit='s')
#     df = df[['time', 'open', 'high', 'low', 'close', 'tick_volume']].rename(columns={'tick_volume': 'volume'})
#     df.set_index('time', inplace=True)
#     return df

# def detect_sd_zones(df):
#     """Detect DBR, RBR (demand) and RBD, DBD (supply) zones.
#     Enforce leg_in < leg_out magnitude, and leg_out has >=2 explosive candles.
#     """
#     new_zones = []
#     n = len(df)

#     for base_end in range(MAX_BASE_CANDLES + MIN_LEG_IN_CANDLES, n - MIN_LEG_OUT_CANDLES):
#         for base_length in range(1, MAX_BASE_CANDLES + 1):
#             base_start = base_end - base_length + 1
#             if base_start < 0:
#                 continue

#             # Base must be tight
#             base_high = df['high'].iloc[base_start:base_end+1].max()
#             base_low = df['low'].iloc[base_start:base_end+1].min()
#             base_range = base_high - base_low
#             avg_price = df['close'].iloc[base_end]
#             if base_range > ZONE_WIDTH_PCT * avg_price:
#                 continue

#             # Leg in: try 1-2 candles before base
#             found_leg_in = False
#             for leg_in_length in range(MIN_LEG_IN_CANDLES, 3):
#                 leg_in_end = base_start - 1
#                 leg_in_start = leg_in_end - leg_in_length + 1
#                 if leg_in_start < 0:
#                     break

#                 leg_in_move = abs(df['close'].iloc[leg_in_end] - df['close'].iloc[leg_in_start])
#                 leg_in_dir = 'up' if df['close'].iloc[leg_in_end] > df['close'].iloc[leg_in_start] else 'down'

#                 # Leg out: next MIN_LEG_OUT_CANDLES candles after base
#                 leg_out_start = base_end + 1
#                 leg_out_end = base_end + MIN_LEG_OUT_CANDLES
#                 leg_out_moves = [df['close'].iloc[j] - df['close'].iloc[j-1] for j in range(leg_out_start, leg_out_end+1)]
#                 leg_out_total = abs(df['close'].iloc[leg_out_end] - df['close'].iloc[base_end])
#                 leg_out_dir = 'up' if leg_out_total > 0 else 'down'  # Overall direction

#                 # Count explosive: abs(move) > MIN_MOVE_PCT, and in direction of leg_out
#                 explosive_count = sum(
#                     (move > MIN_MOVE_PCT * avg_price if leg_out_dir == 'up' else move < -MIN_MOVE_PCT * avg_price)
#                     for move in leg_out_moves
#                 )

#                 if explosive_count >= MIN_LEG_OUT_CANDLES and leg_out_total > leg_in_move:
#                     found_leg_in = True
#                     break  # Good leg in for this base

#             if not found_leg_in:
#                 continue

#             # Determine pattern based on directions
#             pattern = None
#             zone_type = None
#             if leg_out_dir == 'up':
#                 zone_type = 'demand'
#                 if leg_in_dir == 'down':
#                     pattern = 'DBR'
#                 elif leg_in_dir == 'up':
#                     pattern = 'RBR'
#             elif leg_out_dir == 'down':
#                 zone_type = 'supply'
#                 if leg_in_dir == 'up':
#                     pattern = 'RBD'
#                 elif leg_in_dir == 'down':
#                     pattern = 'DBD'

#             if pattern:
#                 new_zones.append({
#                     'low': base_low,
#                     'high': base_high,
#                     'type': zone_type,
#                     'pattern': pattern,
#                     'tested': False,
#                     'formed_at': df.index[base_end]
#                 })
#                 break  # Avoid overlapping bases

#     return new_zones

# def check_zone_touch(df, existing_zones):
#     """Check if latest candle touches a fresh zone"""
#     latest = df.iloc[-1]
#     touches = []
#     for zone in existing_zones:
#         if not zone['tested'] and ((latest['low'] <= zone['high'] and latest['high'] >= zone['low'])):
#             zone['tested'] = True  # Mark as tested
#             touches.append(zone)
#     return touches

# def send_alert(message, use_email=False, use_sound=False):
#     print(f"ALERT [{datetime.now()}]: {message}")

#     if use_sound:
#         # pygame.mixer.Sound("alert.wav").play()  # Add your sound file
#         pass

#     if use_email:
#         msg = MIMEText(message)
#         msg['Subject'] = "S/D Zone Alert"
#         msg['From'] = EMAIL_FROM
#         msg['To'] = EMAIL_TO
#         with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
#             server.login(EMAIL_FROM, EMAIL_PASS)
#             server.sendmail(EMAIL_FROM, EMAIL_TO, msg.as_string())

# # Initialize MT5
# MT5_PATH = r"C:\Program Files\MetaTrader 5\terminal64.exe"
# if not mt5.initialize(path=MT5_PATH):
#     print("❌ MT5 initialization failed")
#     print("Error code:", mt5.last_error())
#     mt5.shutdown()
#     quit()

# # Main loop
# print("Starting S/D Scanner...")
# while True:
#     for pair in pairs:
#         # 1. Get HTF data & detect/update zones (only once per loop or less frequent)
#         df_htf = get_ohlc(pair, HTF, bars=600)  # more bars for safety
#         if df_htf is None: continue

#         new_detected = detect_sd_zones(df_htf)  # your existing function (DBR/RBR etc.)
#         for nz in new_detected:
#             if not any(z['low'] == nz['low'] and z['high'] == nz['high'] for z in zones[pair]):
#                 zones[pair].append(nz)
#                 current_htf_price = df_htf['close'].iloc[-1]
#                 send_alert(f"{pair} [{HTF}H]: New {nz['type'].upper()} Zone ({nz['pattern']}) Formed @ {nz['low']:.5f}-{nz['high']:.5f} | Current Price: {current_htf_price:.5f}")

#         current_htf_price = df_htf['close'].iloc[-1]

#         # 2. Check each LTF for execution signals
#         for ltf in LTFs:
#             df_ltf = get_ohlc(pair, ltf, bars=200)  # fewer bars needed for recent action
#             if df_ltf is None: continue

#             latest_ltf = df_ltf.iloc[-1]
#             curr_price = latest_ltf['close']
#             curr_low   = latest_ltf['low']
#             curr_high  = latest_ltf['high']

#             # Find nearest fresh HTF zones
#             fresh_demand = [z for z in zones[pair] if z['type']=='demand' and not z['tested']]
#             fresh_supply = [z for z in zones[pair] if z['type']=='supply' and not z['tested']]

#             # A. Proximity / Approaching alert
#             for zone in fresh_demand + fresh_supply:
#                 zone_mid = (zone['low'] + zone['high']) / 2
#                 dist_pct = abs(curr_price - zone_mid) / curr_price

#                 if dist_pct <= PROXIMITY_PCT:
#                     direction = "Buy" if zone['type']=='demand' else "Sell"
#                     send_alert(
#                         f"{pair} [{ltf}H Execution]: Approaching fresh {zone['type'].upper()} ({zone['pattern']}) "
#                         f"on {HTF}H @ {zone['low']:.5f}-{zone['high']:.5f} | Current: {curr_price:.5f} "
#                         f"({direction} bias)"
#                     )

#             # B. Touch / Mitigation alert (same as before, but now on LTF candle)
#             touches = check_zone_touch(df_ltf, zones[pair])  # reuse your function
#             for touch in touches:
#                 send_alert(
#                     f"{pair} [{ltf}H]: Candle TOUCHED Fresh {touch['type'].upper()} Zone ({touch['pattern']}) "
#                     f"from {HTF}H @ {touch['low']:.5f}-{touch['high']:.5f} | Candle: {curr_low:.5f}-{curr_high:.5f}"
#                 )
#                 # Optional: mark as tested only after LTF confirmation
#                 # touch['tested'] = True

#     time.sleep(LOOP_INTERVAL)

# # Shutdown MT5 (though loop is infinite, this won't be reached)
# mt5.shutdown()
import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import time
from datetime import datetime, timedelta
import smtplib  # For email alerts (optional)
from email.mime.text import MIMEText
# For sound alert: Uncomment and install pygame if needed: pip install pygame
# import pygame
# pygame.mixer.init()

# Your 10 pairs (MT5 symbol format)
pairs = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD",
         "NZDUSD", "EURGBP", "EURJPY", "GBPJPY", "XAUUSD"]  # Gold as bonus; adjust as needed

# Config
HTF = "4"          # 4H for zones (location)
LTFs = ["2", "1"]  # 2H and 1H for execution/confirmation
BARS = 500  # Historical bars to load
LOOP_INTERVAL = 300  # Seconds between checks (5 min)
ZONE_WIDTH_PCT = 0.002  # Zone width as % of price (adjust for pair volatility)
MIN_MOVE_PCT = 0.005  # Min strong move to qualify as RBR/DBD
PROXIMITY_PCT = 0.003   # ~30 pips on EURUSD ~ alert when within 0.3%

MAX_BASE_CANDLES = 3
MIN_LEG_IN_CANDLES = 1
MIN_LEG_OUT_CANDLES = 2  # At least 2 explosive in leg out

# Email config (optional; fill in for email alerts)
EMAIL_FROM = "your.email@gmail.com"
EMAIL_TO = "alerts.to@gmail.com"
EMAIL_PASS = "your_app_password"  # Use app password for Gmail

# Dict to store zones per pair: {pair: [{'low': float, 'high': float, 'type': 'demand/supply', 'pattern': str, 'tested': bool, 'formed_at': timestamp}]}
zones = {pair: [] for pair in pairs}

# Map timeframe strings to MT5 constants
timeframe_map = {
    "1": mt5.TIMEFRAME_H1,
    "2": mt5.TIMEFRAME_H2,
    "4": mt5.TIMEFRAME_H4,
    # Add more if needed, e.g., "day": mt5.TIMEFRAME_D1
}

# NEW: Function to find correct symbol name
def find_symbol_name(base_symbol):
    """Find the actual symbol name in MT5 (handles broker suffixes like .raw, .pro, etc.)"""
    # First try the exact symbol
    if mt5.symbol_select(base_symbol, True):
        return base_symbol

    # Get all available symbols
    all_symbols = mt5.symbols_get()
    if all_symbols is None:
        return None

    # Common suffixes used by brokers
    suffixes = ["", ".raw", ".pro", ".m", ".c", ".ec", ".a", ".b", "m", "pro"]

    # Try with common suffixes
    for suffix in suffixes:
        test_symbol = base_symbol + suffix
        if mt5.symbol_select(test_symbol, True):
            return test_symbol

    # Search for symbol containing the base name
    for symbol in all_symbols:
        symbol_name = symbol.name
        if base_symbol.lower() in symbol_name.lower():
            if mt5.symbol_select(symbol_name, True):
                print(f"✓ Found {base_symbol} as '{symbol_name}'")
                return symbol_name

    return None

# NEW: Create a mapping of user symbols to actual MT5 symbols
symbol_mapping = {}

def get_ohlc(pair, timeframe, bars=BARS):
    """Fetch OHLC from MetaTrader5"""
    # Get the actual MT5 symbol name
    actual_symbol = symbol_mapping.get(pair)
    if actual_symbol is None:
        print(f"Symbol {pair} not available in your broker")
        return None

    tf = timeframe_map.get(timeframe)
    if tf is None:
        print(f"Invalid timeframe: {timeframe}")
        return None

    try:
        rates = mt5.copy_rates_from_pos(actual_symbol, tf, 0, bars)
        if rates is None or len(rates) == 0:
            error = mt5.last_error()
            print(f"⚠ Error fetching {pair} [{timeframe}H]: {error}")
            return None

        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df[['time', 'open', 'high', 'low', 'close', 'tick_volume']].rename(columns={'tick_volume': 'volume'})
        df.set_index('time', inplace=True)
        return df
    except Exception as e:
        print(f"⚠ Exception fetching {pair} [{timeframe}H]: {e}")
        return None

def detect_sd_zones(df):
    """Detect DBR, RBR (demand) and RBD, DBD (supply) zones.
    Enforce leg_in < leg_out magnitude, and leg_out has >=2 explosive candles.
    """
    new_zones = []
    n = len(df)

    for base_end in range(MAX_BASE_CANDLES + MIN_LEG_IN_CANDLES, n - MIN_LEG_OUT_CANDLES):
        for base_length in range(1, MAX_BASE_CANDLES + 1):
            base_start = base_end - base_length + 1
            if base_start < 0:
                continue

            # Base must be tight
            base_high = df['high'].iloc[base_start:base_end+1].max()
            base_low = df['low'].iloc[base_start:base_end+1].min()
            base_range = base_high - base_low
            avg_price = df['close'].iloc[base_end]
            if base_range > ZONE_WIDTH_PCT * avg_price:
                continue

            # Leg in: try 1-2 candles before base
            found_leg_in = False
            for leg_in_length in range(MIN_LEG_IN_CANDLES, 3):
                leg_in_end = base_start - 1
                leg_in_start = leg_in_end - leg_in_length + 1
                if leg_in_start < 0:
                    break

                leg_in_move = abs(df['close'].iloc[leg_in_end] - df['close'].iloc[leg_in_start])
                leg_in_dir = 'up' if df['close'].iloc[leg_in_end] > df['close'].iloc[leg_in_start] else 'down'

                # Leg out: next MIN_LEG_OUT_CANDLES candles after base
                leg_out_start = base_end + 1
                leg_out_end = base_end + MIN_LEG_OUT_CANDLES
                leg_out_moves = [df['close'].iloc[j] - df['close'].iloc[j-1] for j in range(leg_out_start, leg_out_end+1)]
                leg_out_total = abs(df['close'].iloc[leg_out_end] - df['close'].iloc[base_end])
                leg_out_dir = 'up' if leg_out_total > 0 else 'down'  # Overall direction

                # Count explosive: abs(move) > MIN_MOVE_PCT, and in direction of leg_out
                explosive_count = sum(
                    (move > MIN_MOVE_PCT * avg_price if leg_out_dir == 'up' else move < -MIN_MOVE_PCT * avg_price)
                    for move in leg_out_moves
                )

                if explosive_count >= MIN_LEG_OUT_CANDLES and leg_out_total > leg_in_move:
                    found_leg_in = True
                    break  # Good leg in for this base

            if not found_leg_in:
                continue

            # Determine pattern based on directions
            pattern = None
            zone_type = None
            if leg_out_dir == 'up':
                zone_type = 'demand'
                if leg_in_dir == 'down':
                    pattern = 'DBR'
                elif leg_in_dir == 'up':
                    pattern = 'RBR'
            elif leg_out_dir == 'down':
                zone_type = 'supply'
                if leg_in_dir == 'up':
                    pattern = 'RBD'
                elif leg_in_dir == 'down':
                    pattern = 'DBD'

            if pattern:
                new_zones.append({
                    'low': base_low,
                    'high': base_high,
                    'type': zone_type,
                    'pattern': pattern,
                    'tested': False,
                    'formed_at': df.index[base_end]
                })
                break  # Avoid overlapping bases

    return new_zones

def check_zone_touch(df, existing_zones):
    """Check if latest candle touches a fresh zone"""
    latest = df.iloc[-1]
    touches = []
    for zone in existing_zones:
        if not zone['tested'] and ((latest['low'] <= zone['high'] and latest['high'] >= zone['low'])):
            zone['tested'] = True  # Mark as tested
            touches.append(zone)
    return touches

def send_alert(message, use_email=False, use_sound=False):
    print(f"ALERT [{datetime.now()}]: {message}")

    if use_sound:
        # pygame.mixer.Sound("alert.wav").play()  # Add your sound file
        pass

    if use_email:
        msg = MIMEText(message)
        msg['Subject'] = "S/D Zone Alert"
        msg['From'] = EMAIL_FROM
        msg['To'] = EMAIL_TO
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
            server.login(EMAIL_FROM, EMAIL_PASS)
            server.sendmail(EMAIL_FROM, EMAIL_TO, msg.as_string())

# Initialize MT5
MT5_PATH = r"C:\Program Files\MetaTrader 5\terminal64.exe"
if not mt5.initialize(path=MT5_PATH):
    print("❌ MT5 initialization failed")
    print("Error code:", mt5.last_error())
    mt5.shutdown()
    quit()

# NEW: Build symbol mapping before main loop
print("🔍 Finding symbols in your broker...")
for pair in pairs:
    actual_symbol = find_symbol_name(pair)
    if actual_symbol:
        symbol_mapping[pair] = actual_symbol
        print(f"✓ {pair} -> {actual_symbol}")
    else:
        print(f"✗ {pair} not found in broker")

# Update pairs list to only include found symbols
pairs = [p for p in pairs if p in symbol_mapping]
print(f"\n✓ Successfully mapped {len(pairs)} symbols")
print("=" * 50)

if len(pairs) == 0:
    print("❌ No symbols found! Please check your broker's symbol names.")
    mt5.shutdown()
    quit()

# Main loop
print("Starting S/D Scanner...")
loop_count = 0
while True:
    loop_count += 1
    print(f"\n{'='*50}")
    print(f"🔄 Scan #{loop_count} - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*50}")

    for pair in pairs:
        print(f"📊 Scanning {pair}...", end=" ")

        # 1. Get HTF data & detect/update zones (only once per loop or less frequent)
        df_htf = get_ohlc(pair, HTF, bars=300)  # Reduced from 600 to 300 bars
        if df_htf is None:
            print("❌ Failed to get HTF data")
            continue

        print(f"✓ HTF data loaded ({len(df_htf)} bars)", end=" ")

        new_detected = detect_sd_zones(df_htf)  # your existing function (DBR/RBR etc.)
        for nz in new_detected:
            if not any(z['low'] == nz['low'] and z['high'] == nz['high'] for z in zones[pair]):
                zones[pair].append(nz)
                current_htf_price = df_htf['close'].iloc[-1]
                send_alert(f"{pair} [{HTF}H]: New {nz['type'].upper()} Zone ({nz['pattern']}) Formed @ {nz['low']:.5f}-{nz['high']:.5f} | Current Price: {current_htf_price:.5f}")

        current_htf_price = df_htf['close'].iloc[-1]
        print(f"| Price: {current_htf_price:.5f} | Zones: {len([z for z in zones[pair] if not z['tested']])} fresh")

        # 2. Check each LTF for execution signals
        for ltf in LTFs:
            df_ltf = get_ohlc(pair, ltf, bars=100)  # Reduced from 200 to 100 bars
            if df_ltf is None: continue

            latest_ltf = df_ltf.iloc[-1]
            curr_price = latest_ltf['close']
            curr_low   = latest_ltf['low']
            curr_high  = latest_ltf['high']

            # Find nearest fresh HTF zones
            fresh_demand = [z for z in zones[pair] if z['type']=='demand' and not z['tested']]
            fresh_supply = [z for z in zones[pair] if z['type']=='supply' and not z['tested']]

            # A. Proximity / Approaching alert
            for zone in fresh_demand + fresh_supply:
                zone_mid = (zone['low'] + zone['high']) / 2
                dist_pct = abs(curr_price - zone_mid) / curr_price

                if dist_pct <= PROXIMITY_PCT:
                    direction = "Buy" if zone['type']=='demand' else "Sell"
                    send_alert(
                        f"{pair} [{ltf}H Execution]: Approaching fresh {zone['type'].upper()} ({zone['pattern']}) "
                        f"on {HTF}H @ {zone['low']:.5f}-{zone['high']:.5f} | Current: {curr_price:.5f} "
                        f"({direction} bias)"
                    )

            # B. Touch / Mitigation alert (same as before, but now on LTF candle)
            touches = check_zone_touch(df_ltf, zones[pair])  # reuse your function
            for touch in touches:
                send_alert(
                    f"{pair} [{ltf}H]: Candle TOUCHED Fresh {touch['type'].upper()} Zone ({touch['pattern']}) "
                    f"from {HTF}H @ {touch['low']:.5f}-{touch['high']:.5f} | Candle: {curr_low:.5f}-{curr_high:.5f}"
                )
                # Optional: mark as tested only after LTF confirmation
                # touch['tested'] = True

    print(f"\n⏸ Waiting {LOOP_INTERVAL} seconds until next scan...")
    time.sleep(LOOP_INTERVAL)

# Shutdown MT5 (though loop is infinite, this won't be reached)
mt5.shutdown()
import yaml
import requests
import time
import os
from pymongo import MongoClient, UpdateOne
from datetime import datetime

# 1. Load Cookie and Config
with open('config.yml') as f:
    cfg = yaml.safe_load(f)['mongo']

with open('cookie.txt') as f:
    cookie_str = f.read().strip()

# Connect to both databases
client = MongoClient(f"mongodb://{cfg['user']}:{cfg['pass']}@{cfg['host']}:{cfg['port']}/")
dbs = [client['trading'], client['trading_prod']]

# 2. Empty candles_1d and create compound index in both databases
for db in dbs:
    print(f"Emptying candles_1d collection in database '{db.name}'...")
    db['candles_1d'].drop()
    db['candles_1d'].create_index([('symbol', 1), ('time', 1)], unique=True)
    print(f"Index created on candles_1d in '{db.name}'!")

# Headers for Sheltrade
headers = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://sheltrade.sheltechbrokerage.com/home",
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Connection": "keep-alive",
    "Cookie": cookie_str
}

# The target symbols to pull cleanly since 2007
symbols_to_seed = {'ACHIASF', 'SQURPHARMA', 'GP'}
years = 20
to_ts = int(time.time())
from_ts = to_ts - (years * 365 * 24 * 3600)  # ~2006 to cover all of 2007 onwards

print(f"\nSeeding range: from {from_ts} ({datetime.fromtimestamp(from_ts).strftime('%Y-%m-%d')}) to {to_ts}")

# 3. Load symbols and board suffixes from Sheltrade instruments list
print("Loading mapped instruments list from Sheltrade API...")
insts_url = "https://sheltrade.sheltechbrokerage.com/shared/getchartsymbollist/?limit=5000"

def construct_filter_name(sec_code, board):
    if not board or board == "PUBLIC":
        return f"{sec_code}.XDSE"
    elif board == "BLOCK":
        return f"{sec_code}.BL.XDSE"
    else:
        return f"{sec_code}.{board}.XDSE"

all_dse_instruments = []
try:
    resp = requests.get(insts_url, headers=headers, timeout=15)
    resp.raise_for_status()
    items = resp.json()
    for item in items:
        symbol = item.get("symbol")
        board = item.get("board", "PUBLIC")
        itype = item.get("type", "EQ")
        if symbol:
            sec_code = symbol
            if board and symbol.endswith(f".{board}"):
                sec_code = symbol[:-len(board)-1]
            
            filter_name = construct_filter_name(sec_code, board)
            
            all_dse_instruments.append({
                "sec_code": sec_code,
                "fsym": symbol,
                "tsym": board,
                "type": itype,
                "filter_name": filter_name
            })
    print(f"Loaded {len(all_dse_instruments)} total mapped instruments from Sheltrade API.")
except Exception as e:
    print("❌ Failed to load instrument list from Sheltrade:", e)

# Filter for our target symbols
targets = []
for inst in all_dse_instruments:
    if inst["sec_code"].upper() in symbols_to_seed:
        targets.append(inst)

# If any target wasn't found in API, supply default fallback patterns
found_codes = {t["sec_code"].upper() for t in targets}
for s in symbols_to_seed:
    if s not in found_codes:
        targets.append({
            "sec_code": s,
            "fsym": f"{s}.PUBLIC",
            "tsym": "PUBLIC",
            "type": "EQ",
            "filter_name": f"{s}.XDSE"
        })

print(f"Found {len(targets)} mapped targets:")
for t in targets:
    print(f"  - {t['sec_code']} | Suffix: {t['fsym']} | Board: {t['tsym']} | Type: {t['type']} | Filter: {t['filter_name']}")

# 4. Fetch daily candles and write to BOTH databases
for inst in targets:
    sec_code = inst['sec_code']
    fsym = inst['fsym']
    board = inst['tsym']
    itype = inst['type']
    filter_name = inst['filter_name']
    
    print(f"\nFetching {sec_code} (fsym={fsym}, tsym={board}) since 2007...")
    url = f"https://sheltrade.sheltechbrokerage.com/shared/getchartdata/?e=DSE&fsym={fsym}&tsym={board}&type={itype}&fromTS={from_ts}&toTs={to_ts}&limit=30000&resolution=1D"
    
    try:
        r = requests.get(url, headers=headers, timeout=20)
        r.raise_for_status()
        data = r.json()
        
        # Check for error or empty data
        if not isinstance(data, list) or len(data) == 0:
            print(f"  ⚠️ No candles returned for {fsym}")
            continue
            
        ops = []
        for bar in data:
            bar_ts = int(float(bar['time']))
            open_p = float(bar['open'])
            high_p = float(bar['high'])
            low_p = float(bar['low'])
            close_p = float(bar['close'])
            vol = int(bar['volume'])
            
            # 1. Base symbol document (Only for PUBLIC board to prevent BLOCK/ODDLOT overwriting)
            if board == "PUBLIC":
                doc_base = {
                    'symbol': sec_code,
                    'time': bar_ts,
                    'open': open_p,
                    'high': high_p,
                    'low': low_p,
                    'close': close_p,
                    'volume': vol,
                    'trades': 1
                }
                ops.append(UpdateOne({'symbol': sec_code, 'time': bar_ts}, {'$set': doc_base}, upsert=True))
            
            # 2. Filter name document (TradingView compatible)
            doc_filter = {
                'symbol': filter_name,
                'time': bar_ts,
                'open': open_p,
                'high': high_p,
                'low': low_p,
                'close': close_p,
                'volume': vol,
                'trades': 1
            }
            ops.append(UpdateOne({'symbol': filter_name, 'time': bar_ts}, {'$set': doc_filter}, upsert=True))
            
            # 3. Full symbol with board document (e.g. SQURPHARMA.PUBLIC)
            doc_full = {
                'symbol': fsym,
                'time': bar_ts,
                'open': open_p,
                'high': high_p,
                'low': low_p,
                'close': close_p,
                'volume': vol,
                'trades': 1
            }
            ops.append(UpdateOne({'symbol': fsym, 'time': bar_ts}, {'$set': doc_full}, upsert=True))
            
        if ops:
            # Write to BOTH databases
            for db in dbs:
                db['candles_1d'].bulk_write(ops, ordered=False)
            print(f"  Successfully seeded {len(ops) // 2} daily candles since 2007 into both trading and trading_prod databases!")
        else:
            print("  ⚠️ Empty operations list")
            
    except Exception as e:
        print(f"  ❌ Error fetching {fsym}:", e)
        
print("\n=== Final Verification of Segregation ===")
for db in dbs:
    print(f"Database: {db.name}")
    print(f"  candles_1m count: {db['candles_1m'].count_documents({})}")
    print(f"  candles_1d count: {db['candles_1d'].count_documents({})}")

import yaml
import requests
import time
from pymongo import MongoClient, UpdateOne
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

# 1. Load Cookie and Config
with open('config.yml') as f:
    cfg = yaml.safe_load(f)['mongo']

with open('cookie.txt') as f:
    cookie_str = f.read().strip()

# Connect to both databases
client = MongoClient(f"mongodb://{cfg['user']}:{cfg['pass']}@{cfg['host']}:{cfg['port']}/")
dbs = [client['trading'], client['trading_prod']]

# 2. Empty candles_1m and create compound index in both databases
for db in dbs:
    print(f"Emptying candles_1m collection in database '{db.name}'...")
    db['candles_1m'].drop()
    db['candles_1m'].create_index([('symbol', 1), ('time', 1)], unique=True)
    print(f"Index created on candles_1m in '{db.name}'!")

# Headers for Sheltrade
headers = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36",
    "Referer": "https://sheltrade.sheltechbrokerage.com/home",
    "Accept": "*/*",
    "Cookie": cookie_str
}

years = 20
to_ts = int(time.time())
from_ts = to_ts - (years * 365 * 24 * 3600)

print(f"\nSeeding 1M range: from {from_ts} ({datetime.fromtimestamp(from_ts).strftime('%Y-%m-%d')}) to {to_ts}")

# 3. Load mapped instruments list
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
    print("❌ Failed to load instrument list:", e)

# 4. Fetch 1m candles in parallel
def fetch_and_write(inst):
    sec_code = inst['sec_code']
    fsym = inst['fsym']
    board = inst['tsym']
    itype = inst['type']
    filter_name = inst['filter_name']
    
    # We use a huge limit to try and get all 20 years if API allows
    url = f"https://sheltrade.sheltechbrokerage.com/shared/getchartdata/?e=DSE&fsym={fsym}&tsym={board}&type={itype}&fromTS={from_ts}&toTs={to_ts}&limit=1000000&resolution=1"
    
    try:
        r = requests.get(url, headers=headers, timeout=60)
        if r.status_code != 200:
            return 0
        data = r.json()
        
        if not isinstance(data, list) or len(data) == 0:
            return 0
            
        ops = []
        for bar in data:
            if 'time' not in bar:
                continue
            bar_ts = int(float(bar['time']))
            open_p = float(bar['open'])
            high_p = float(bar['high'])
            low_p = float(bar['low'])
            close_p = float(bar['close'])
            vol = int(bar['volume'])
            
            # 1. Base symbol document
            if board == "PUBLIC":
                doc_base = {
                    'symbol': sec_code,
                    'time': bar_ts,
                    'open': open_p, 'high': high_p, 'low': low_p, 'close': close_p, 'volume': vol, 'trades': 1
                }
                ops.append(UpdateOne({'symbol': sec_code, 'time': bar_ts}, {'$set': doc_base}, upsert=True))
            
            # 2. Filter name document (TradingView compatible)
            doc_filter = {
                'symbol': filter_name,
                'time': bar_ts,
                'open': open_p, 'high': high_p, 'low': low_p, 'close': close_p, 'volume': vol, 'trades': 1
            }
            ops.append(UpdateOne({'symbol': filter_name, 'time': bar_ts}, {'$set': doc_filter}, upsert=True))
            
            # 3. Full symbol with board document (e.g. GP.PUBLIC)
            doc_full = {
                'symbol': fsym,
                'time': bar_ts,
                'open': open_p, 'high': high_p, 'low': low_p, 'close': close_p, 'volume': vol, 'trades': 1
            }
            ops.append(UpdateOne({'symbol': fsym, 'time': bar_ts}, {'$set': doc_full}, upsert=True))
            
        if ops:
            # Chunking bulk write to prevent OutOfMemory/BSON limit errors
            chunk_size = 50000
            for i in range(0, len(ops), chunk_size):
                chunk = ops[i:i + chunk_size]
                for db in dbs:
                    db['candles_1m'].bulk_write(chunk, ordered=False)
            
            # Return actual candles count (ops length / avg number of docs per candle)
            doc_multiplier = 3 if board == "PUBLIC" else 2
            return len(ops) // doc_multiplier
            
    except Exception as e:
        pass
    return 0

print(f"\nStarting parallel seed of {len(all_dse_instruments)} DSE instruments for 1-MINUTE data using 15 workers...")
print(f"⚠️ This may take 10-20 minutes depending on network speed and data volume.")
total_imported = 0
success_count = 0

# Using less workers because 1M data is very large, to avoid crashing MongoDB / memory exhaustion
with ThreadPoolExecutor(max_workers=15) as executor:
    futures = {executor.submit(fetch_and_write, inst): inst for inst in all_dse_instruments}
    
    count = 0
    for future in as_completed(futures):
        count += 1
        res = future.result()
        if res > 0:
            success_count += 1
            total_imported += res
        
        # Print progress frequently since it takes longer
        if count % 20 == 0:
            print(f"Progress: {count}/{len(all_dse_instruments)} instruments processed...")

print(f"\n🎉 1-MINUTE Seeding Completed! Mapped {success_count}/{len(all_dse_instruments)} instruments successfully.")
print(f"Total distinct 1M candle records imported: {total_imported}")

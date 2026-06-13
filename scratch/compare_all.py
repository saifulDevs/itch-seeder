import yaml
import requests
import time
from pymongo import MongoClient
from datetime import datetime

with open('config.yml') as f:
    cfg = yaml.safe_load(f)['mongo']

with open('cookie.txt') as f:
    cookie_str = f.read().strip()

client = MongoClient(f"mongodb://{cfg['user']}:{cfg['pass']}@{cfg['host']}:{cfg['port']}/")
db = client['trading_prod']

headers = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64)",
    "Cookie": cookie_str
}

def check_symbol(symbol_str, collection_name, resolution, board="PUBLIC"):
    fsym = f"{symbol_str}.{board}"
    itype = "EQ"
    
    to_ts = int(time.time())
    from_ts = to_ts - (30 * 24 * 3600) if resolution == '1' else to_ts - (365 * 24 * 3600)
    
    limit = 5000
    url = f"https://sheltrade.sheltechbrokerage.com/shared/getchartdata/?e=DSE&fsym={fsym}&tsym={board}&type={itype}&fromTS={from_ts}&toTs={to_ts}&limit={limit}&resolution={resolution}"
    
    r = requests.get(url, headers=headers)
    if r.status_code != 200:
        return f"Failed to fetch {fsym} from API"
        
    api_data = r.json()
    if not isinstance(api_data, list):
        return f"Empty API response for {fsym}"
        
    api_candles = {}
    for bar in api_data:
        if isinstance(bar, dict) and 'time' in bar:
            api_candles[int(float(bar['time']))] = bar

    # In DB, we now query the precise fsym (e.g. GP.PUBLIC) to ensure 100% board accuracy
    db_candles = list(db[collection_name].find({'symbol': fsym}).sort('time', -1).limit(len(api_candles)))
    db_candles_dict = {int(c['time']): c for c in db_candles}

    mismatches = 0
    matches = 0
    missing = 0
    for ts in api_candles.keys():
        api_c = api_candles[ts]
        db_c = db_candles_dict.get(ts)
        
        if not db_c:
            missing += 1
            continue
            
        match = True
        for field in ['open', 'high', 'low', 'close', 'volume']:
            if float(api_c[field]) != float(db_c[field]):
                match = False
                
        if match:
            matches += 1
        else:
            mismatches += 1

    return f"[{collection_name} | {fsym}] API: {len(api_candles)} | DB: {len(db_candles_dict)} | Matches: {matches} | Mismatches: {mismatches} | Missing in DB: {missing}"

symbols_to_check = ["SQURPHARMA", "GP", "BATBC", "RENATA"]
boards_to_check = ["PUBLIC", "BLOCK"]

print("=== Checking 1D Data ===")
for s in symbols_to_check:
    for b in boards_to_check:
        print(check_symbol(s, 'candles_1d', '1D', board=b))

print("\n=== Checking 1M Data ===")
for s in symbols_to_check:
    for b in boards_to_check:
        print(check_symbol(s, 'candles_1m', '1', board=b))

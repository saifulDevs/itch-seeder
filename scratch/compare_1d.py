import yaml
import requests
import time
import os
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
    "Referer": "https://sheltrade.sheltechbrokerage.com/home",
    "Cookie": cookie_str
}

symbol = "SQURPHARMA"
fsym = f"{symbol}.PUBLIC"
board = "PUBLIC"
itype = "EQ"
filter_name = f"{symbol}.XDSE"

to_ts = int(time.time())
from_ts = to_ts - (60 * 24 * 3600)  # last 60 days

url = f"https://sheltrade.sheltechbrokerage.com/shared/getchartdata/?e=DSE&fsym={fsym}&tsym={board}&type={itype}&fromTS={from_ts}&toTs={to_ts}&limit=3000&resolution=1D"
print(f"Fetching from API: {url}")
r = requests.get(url, headers=headers)
api_data = r.json()

api_candles = {}
for bar in api_data:
    if isinstance(bar, dict) and 'time' in bar:
        api_candles[int(float(bar['time']))] = bar

print(f"API fetched {len(api_candles)} candles.")

db_candles = list(db['candles_1d'].find({'symbol': symbol}).sort('time', -1).limit(len(api_candles)))
db_candles_dict = {int(c['time']): c for c in db_candles}

print(f"DB fetched {len(db_candles_dict)} candles for {symbol}.")

# Compare
mismatches = 0
matches = 0
for ts in sorted(api_candles.keys(), reverse=True):
    api_c = api_candles[ts]
    db_c = db_candles_dict.get(ts)
    if not db_c:
        print(f"MISSING IN DB: {datetime.fromtimestamp(ts)} - {api_c}")
        mismatches += 1
        continue
    
    # check OHLCV
    match = True
    for field in ['open', 'high', 'low', 'close', 'volume']:
        api_val = float(api_c[field])
        db_val = float(db_c[field])
        if api_val != db_val:
            print(f"MISMATCH at {datetime.fromtimestamp(ts)}: field {field} API={api_val} DB={db_val}")
            match = False
    
    if match:
        matches += 1
    else:
        mismatches += 1

print(f"\nResults for {symbol}: {matches} matches, {mismatches} mismatches.")

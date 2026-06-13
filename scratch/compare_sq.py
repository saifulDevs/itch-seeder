import yaml
import requests
from pymongo import MongoClient
from datetime import datetime

# 1. Connect to MongoDB
with open('config.yml') as f:
    cfg = yaml.safe_load(f)['mongo']
client = MongoClient(f"mongodb://{cfg['user']}:{cfg['pass']}@{cfg['host']}:{cfg['port']}/")
db = client[cfg['db']]
market_col = db['market']
candles_col = db['candles_1m']

# 2. Get local SQURPHARMA candles
local_candles = list(candles_col.find({"symbol": "SQURPHARMA"}).sort("time", -1))
print(f"Local MongoDB SQURPHARMA Candles Count: {len(local_candles)}")
if local_candles:
    latest_local = local_candles[0]
    oldest_local = local_candles[-1]
    print(f"Local Latest Date: {datetime.fromtimestamp(latest_local['time']).strftime('%Y-%m-%d')} | O:{latest_local['open']} H:{latest_local['high']} L:{latest_local['low']} C:{latest_local['close']} V:{latest_local['volume']}")
    print(f"Local Oldest Date: {datetime.fromtimestamp(oldest_local['time']).strftime('%Y-%m-%d')} | O:{oldest_local['open']} H:{oldest_local['high']} L:{oldest_local['low']} C:{oldest_local['close']} V:{oldest_local['volume']}")

# 3. Fetch from Live Sheltrade API
with open('cookie.txt') as f:
    cookie = f.read().strip()

# SQURPHARMA.PUBLIC
url = "https://sheltrade.sheltechbrokerage.com/shared/getchartdata/"
params = {
    "e": "DSE",
    "fsym": "SQURPHARMA.PUBLIC",
    "tsym": "PUBLIC",
    "type": "EQ",
    "fromTS": 1104537600, # 2005-01-01
    "toTs": 1779235200,   # 2026-05-19
    "limit": 5000,
    "resolution": "1D"
}
headers = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://sheltrade.sheltechbrokerage.com/home",
    "Cookie": cookie
}

res = requests.get(url, params=params, headers=headers, timeout=15)
if res.status_code == 200:
    api_candles = res.json()
    print(f"\nLive Sheltrade API SQURPHARMA Candles Count: {len(api_candles)}")
    if api_candles:
        print("Live Candle Sample keys:", api_candles[0].keys())
        print("Live Candle Sample:", api_candles[0])
        latest_api = api_candles[-1]
        oldest_api = api_candles[0]
        
        # Vol key fallback
        vol_key = "volume" if "volume" in latest_api else "vol"
        print(f"Live Latest Date: {datetime.fromtimestamp(latest_api['time']).strftime('%Y-%m-%d')} | O:{latest_api['open']} H:{latest_api['high']} L:{latest_api['low']} C:{latest_api['close']} V:{latest_api[vol_key]}")
        print(f"Live Oldest Date: {datetime.fromtimestamp(oldest_api['time']).strftime('%Y-%m-%d')} | O:{oldest_api['open']} H:{oldest_api['high']} L:{oldest_api['low']} C:{oldest_api['close']} V:{oldest_api[vol_key]}")
        
        # 4. Compare oldest 20 candles side-by-side (2007 data)
        print("\n--- Side-by-Side Comparison of Oldest 20 Days (2007) ---")
        local_by_time = {int(c['time']): c for c in local_candles}
        api_oldest_20 = api_candles[:20]
        for c in api_oldest_20:
            t = int(c['time'])
            dt_str = datetime.fromtimestamp(t).strftime('%Y-%m-%d')
            loc = local_by_time.get(t)
            if loc:
                print(f"Date: {dt_str}")
                print(f"  Live : O:{c['open']} H:{c['high']} L:{c['low']} C:{c['close']} V:{c[vol_key]}")
                print(f"  Local: O:{loc['open']} H:{loc['high']} L:{loc['low']} C:{loc['close']} V:{loc['volume']}")
                matches = (abs(c['open'] - loc['open']) < 0.01 and 
                           abs(c['high'] - loc['high']) < 0.01 and 
                           abs(c['low'] - loc['low']) < 0.01 and 
                           abs(c['close'] - loc['close']) < 0.01 and 
                           c[vol_key] == loc['volume'])
                print(f"  Status: {'✅ PERFECT MATCH' if matches else '❌ DISCREPANCY FOUND'}")
            else:
                print(f"Date: {dt_str} | Live: Found | Local: ❌ MISSING IN LOCAL DATABASE")
else:
    print(f"\nFailed to fetch from Sheltrade API: {res.status_code}")

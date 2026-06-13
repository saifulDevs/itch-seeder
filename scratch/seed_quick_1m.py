import yaml
import requests
import time
from pymongo import MongoClient, UpdateOne
from datetime import datetime

with open('config.yml') as f:
    cfg = yaml.safe_load(f)['mongo']
with open('cookie.txt') as f:
    cookie_str = f.read().strip()

client = MongoClient(f"mongodb://{cfg['user']}:{cfg['pass']}@{cfg['host']}:{cfg['port']}/")
db = client['trading_prod']

headers = {
    "User-Agent": "Mozilla/5.0",
    "Cookie": cookie_str
}

symbols_to_seed = {'SQURPHARMA', 'GP', 'BATBC', 'RENATA'}
to_ts = int(time.time())
from_ts = to_ts - (30 * 24 * 3600)  # last 30 days for 1m test

insts_url = "https://sheltrade.sheltechbrokerage.com/shared/getchartsymbollist/?limit=5000"
resp = requests.get(insts_url, headers=headers).json()
targets = []
for item in resp:
    if item.get("symbol"):
        board = item.get("board", "PUBLIC")
        sec_code = item["symbol"]
        if board and sec_code.endswith(f".{board}"):
            sec_code = sec_code[:-len(board)-1]
        
        if sec_code.upper() in symbols_to_seed:
            targets.append({
                "sec_code": sec_code,
                "fsym": item["symbol"],
                "tsym": board,
                "type": item.get("type", "EQ"),
                "filter_name": f"{sec_code}.{board}.XDSE" if board != "PUBLIC" else f"{sec_code}.XDSE"
            })

for inst in targets:
    sec_code = inst['sec_code']
    fsym = inst['fsym']
    board = inst['tsym']
    
    url = f"https://sheltrade.sheltechbrokerage.com/shared/getchartdata/?e=DSE&fsym={fsym}&tsym={board}&type={inst['type']}&fromTS={from_ts}&toTs={to_ts}&limit=100000&resolution=1"
    r = requests.get(url, headers=headers)
    if r.status_code != 200: continue
    data = r.json()
    if not isinstance(data, list): continue
    
    ops = []
    for bar in data:
        if 'time' not in bar: continue
        bar_ts = int(float(bar['time']))
        o, h, l, c, v = float(bar['open']), float(bar['high']), float(bar['low']), float(bar['close']), int(bar['volume'])
        
        if board == "PUBLIC":
            ops.append(UpdateOne({'symbol': sec_code, 'time': bar_ts}, {'$set': {'symbol': sec_code, 'time': bar_ts, 'open': o, 'high': h, 'low': l, 'close': c, 'volume': v, 'trades': 1}}, upsert=True))
        ops.append(UpdateOne({'symbol': inst['filter_name'], 'time': bar_ts}, {'$set': {'symbol': inst['filter_name'], 'time': bar_ts, 'open': o, 'high': h, 'low': l, 'close': c, 'volume': v, 'trades': 1}}, upsert=True))
        ops.append(UpdateOne({'symbol': fsym, 'time': bar_ts}, {'$set': {'symbol': fsym, 'time': bar_ts, 'open': o, 'high': h, 'low': l, 'close': c, 'volume': v, 'trades': 1}}, upsert=True))
        
    if ops:
        db['candles_1m'].bulk_write(ops, ordered=False)
        print(f"Seeded {len(ops)//(3 if board=='PUBLIC' else 2)} 1m candles for {fsym}")

import yaml
from pymongo import MongoClient
from datetime import datetime

with open('config.yml') as f:
    cfg = yaml.safe_load(f)['mongo']

client = MongoClient(f"mongodb://{cfg['user']}:{cfg['pass']}@{cfg['host']}:{cfg['port']}/")
db = client[cfg['db']]
col = db['candles_1m']

print("Verifying if candles_1m contains intraday candles (multiple per day)...")
pipeline = [
    {"$project": {
        "symbol": 1,
        "date_str": {"$dateToString": {"format": "%Y-%m-%d", "date": {"$toDate": {"$multiply": ["$time", 1000]}}}}
    }},
    {"$group": {
        "_id": {"symbol": "$symbol", "date": "$date_str"},
        "count": {"$sum": 1}
    }},
    {"$match": {"count": {"$gt": 1}}},
    {"$limit": 15}
]

results = list(col.aggregate(pipeline))
if results:
    print("Found intraday candles in candles_1m! Samples:")
    for r in results:
        print(f"Symbol: {r['_id']['symbol']} | Date: {r['_id']['date']} | Count of minute candles: {r['count']}")
else:
    print("No intraday candles found in candles_1m. Every record is a single daily candle!")

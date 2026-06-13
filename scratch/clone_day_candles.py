import yaml
from pymongo import MongoClient

with open('config.yml') as f:
    cfg = yaml.safe_load(f)['mongo']

client = MongoClient(f"mongodb://{cfg['user']}:{cfg['pass']}@{cfg['host']}:{cfg['port']}/")
db = client[cfg['db']]

print("1. Cloning candles_1m to candles_1d using $out aggregation stage...")
try:
    db['candles_1m'].aggregate([{"$out": "candles_1d"}])
    print("Cloning complete!")
except Exception as e:
    print("❌ Aggregate copy failed:", e)

print("2. Creating unique index on candles_1d (symbol, time)...")
try:
    db['candles_1d'].create_index([('symbol', 1), ('time', 1)], unique=True)
    print("Index created successfully on candles_1d!")
except Exception as e:
    print("❌ Index creation failed:", e)

print("3. Verifying document counts:")
m_count = db['candles_1m'].count_documents({})
d_count = db['candles_1d'].count_documents({})
print(f"Total documents in candles_1m: {m_count}")
print(f"Total documents in candles_1d: {d_count}")

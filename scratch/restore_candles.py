import yaml
from pymongo import MongoClient

with open('config.yml') as f:
    cfg = yaml.safe_load(f)['mongo']

client = MongoClient(f"mongodb://{cfg['user']}:{cfg['pass']}@{cfg['host']}:{cfg['port']}/")
db = client[cfg['db']]

print("1. Restoring candles_1m from candles_1d...")
try:
    db['candles_1d'].aggregate([{"$out": "candles_1m"}])
    print("Restore clone complete!")
except Exception as e:
    print("❌ Restore failed:", e)

print("2. Recreating unique index on candles_1m (symbol, time)...")
try:
    db['candles_1m'].create_index([('symbol', 1), ('time', 1)], unique=True)
    print("Index created successfully on candles_1m!")
except Exception as e:
    print("❌ Index creation failed on candles_1m:", e)

print("3. Dropping candles_1d...")
db['candles_1d'].drop()
print("candles_1d collection dropped and ready for a fresh pull!")

print("4. Verification:")
print(f"Total documents in candles_1m: {db['candles_1m'].count_documents({})}")
print(f"Total documents in candles_1d: {db['candles_1d'].count_documents({})}")

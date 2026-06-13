import yaml
from pymongo import MongoClient

with open('config.yml') as f:
    cfg = yaml.safe_load(f)['mongo']

client = MongoClient(f"mongodb://{cfg['user']}:{cfg['pass']}@{cfg['host']}:{cfg['port']}/")

for db_name in ['trading', 'trading_prod']:
    db = client[db_name]
    print(f"=== Cleaning up database: {db_name} ===")
    
    # 1. Drop candles_1m
    print("  Dropping candles_1m collection...")
    db['candles_1m'].drop()
    print("  candles_1m dropped successfully!")
    
    # 2. Recreate unique index on candles_1m
    print("  Recreating unique index on candles_1m (symbol, time)...")
    db['candles_1m'].create_index([('symbol', 1), ('time', 1)], unique=True)
    print("  Index created successfully on candles_1m!")

print("=== Verification of Segregation ===")
for db_name in ['trading', 'trading_prod']:
    db = client[db_name]
    print(f"DB: {db_name}")
    print(f"  Total documents in candles_1m: {db['candles_1m'].count_documents({})}")
    print(f"  Total documents in candles_1d: {db['candles_1d'].count_documents({})}")

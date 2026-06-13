import yaml
from pymongo import MongoClient

with open('config.yml') as f:
    cfg = yaml.safe_load(f)['mongo']

client = MongoClient(f"mongodb://{cfg['user']}:{cfg['pass']}@{cfg['host']}:{cfg['port']}/")
db = client[cfg['db']]
col = db['market']

print("Searching for SQURPHARMA...")
docs = list(col.find({"sec_code": {"$regex": "SQURPHARMA", "$options": "i"}}))
for d in docs:
    print(d['sec_code'], d['company_name'], d['orderbook'])

print("\nSearching for SQUARE...")
docs = list(col.find({"sec_code": {"$regex": "SQUARE", "$options": "i"}}))
for d in docs:
    print(d['sec_code'], d['company_name'], d['orderbook'])

print("\nSearching for SQUR...")
docs = list(col.find({"sec_code": {"$regex": "SQUR", "$options": "i"}}))
for d in docs:
    print(d['sec_code'], d['company_name'], d['orderbook'])

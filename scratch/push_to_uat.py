import yaml
import time
from pymongo import MongoClient
from pymongo.errors import BulkWriteError

def copy_in_chunks(src_coll, dest_coll, chunk_size=50000):
    total_docs = src_coll.count_documents({})
    print(f"Total documents to copy: {total_docs}")
    
    if total_docs == 0:
        print("Nothing to copy.")
        return

    cursor = src_coll.find({}, no_cursor_timeout=True)
    
    batch = []
    processed = 0
    start_time = time.time()
    
    try:
        for doc in cursor:
            batch.append(doc)
            
            if len(batch) >= chunk_size:
                try:
                    dest_coll.insert_many(batch, ordered=False)
                except BulkWriteError as bwe:
                    # ignore duplicate key errors
                    pass
                
                processed += len(batch)
                batch = []
                
                elapsed = time.time() - start_time
                rate = processed / elapsed if elapsed > 0 else 0
                print(f"Copied {processed}/{total_docs} ({(processed/total_docs)*100:.2f}%) - {rate:.2f} docs/sec")
                
                # Small sleep to let the UAT server/network breathe
                time.sleep(0.5)
                
        # Insert any remaining documents
        if batch:
            try:
                dest_coll.insert_many(batch, ordered=False)
            except BulkWriteError as bwe:
                pass
            processed += len(batch)
            print(f"Copied {processed}/{total_docs} (100%)")
            
    finally:
        cursor.close()

if __name__ == "__main__":
    # Local DB credentials
    with open('config.yml') as f:
        cfg = yaml.safe_load(f)['mongo']
    client_local = MongoClient(f"mongodb://{cfg['user']}:{cfg['pass']}@{cfg['host']}:{cfg['port']}/")
    db_local = client_local['trading']
    
    # UAT DB credentials
    uat_host = "10.238.41.91:27017"
    uat_user = "itch"
    uat_pass = "itch%2327723" # URL encoded # is %23
    client_uat = MongoClient(f"mongodb://{uat_user}:{uat_pass}@{uat_host}/")
    db_uat = client_uat['marketdb']
    
    collections_to_copy = ['market', 'news', 'candles_1d', 'candles_1m']
    
    for coll_name in collections_to_copy:
        print(f"\n{'='*50}")
        print(f"Starting to copy collection: {coll_name}")
        print(f"{'='*50}")
        
        print(f"Dropping previous collection data in UAT {coll_name}...")
        db_uat[coll_name].drop()
        
        # Ensure indexes are created in destination
        print("Copying indexes to UAT...")
        for index in db_local[coll_name].list_indexes():
            if index['name'] != '_id_':
                keys = list(index['key'].items())
                kwargs = {k: v for k, v in index.items() if k not in ['v', 'key', 'name', 'ns']}
                db_uat[coll_name].create_index(keys, name=index['name'], **kwargs)
                
        copy_in_chunks(db_local[coll_name], db_uat[coll_name], chunk_size=50000)
        
    print("\nAll collections pushed to UAT successfully!")

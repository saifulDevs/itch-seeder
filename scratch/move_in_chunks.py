import yaml
import time
from pymongo import MongoClient, InsertOne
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
            # We can optionally remove _id to let mongo generate a new one, 
            # or keep it if we want exact same _id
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
                
                # Small sleep to let the PC breathe
                time.sleep(0.1)
                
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
    with open('config.yml') as f:
        cfg = yaml.safe_load(f)['mongo']

    client = MongoClient(f"mongodb://{cfg['user']}:{cfg['pass']}@{cfg['host']}:{cfg['port']}/")
    
    db_src = client['trading_prod']
    db_dest = client['trading']
    
    collections_to_copy = ['market', 'news', 'candles_1d', 'candles_1m']
    
    for coll_name in collections_to_copy:
        print(f"\n{'='*50}")
        print(f"Starting to copy collection: {coll_name}")
        print(f"{'='*50}")
        
        print("Dropping previous collection data...")
        db_dest[coll_name].drop()
        
        # Ensure indexes are created in destination if necessary
        # Here we just copy the indexes from source
        print("Copying indexes...")
        for index in db_src[coll_name].list_indexes():
            if index['name'] != '_id_':
                keys = list(index['key'].items())
                kwargs = {k: v for k, v in index.items() if k not in ['v', 'key', 'name', 'ns']}
                db_dest[coll_name].create_index(keys, name=index['name'], **kwargs)
                
        copy_in_chunks(db_src[coll_name], db_dest[coll_name], chunk_size=50000)
        
    print("\nAll collections copied successfully!")

#!/usr/bin/env python3
import os
import sys
import json
import time
import argparse
from datetime import datetime
import requests
from pymongo import MongoClient, UpdateOne
from config import MONGO_CONFIG

# Active fallback symbols in case the local 'market' collection is empty
FALLBACK_SYMBOLS = [
    "ABBANK", "GP", "BATASHOE", "BEXIMCO", "SQURPHARMA", 
    "LHBL", "BRACBANK", "UPGDCL", "RENATA", "ISLAMIBANK",
    "BSRMLTD", "CITYBANK", "EBL", "IBNSINA", "JAMUNAOIL",
    "LAFSURCEML", "MEGHNAPET", "MPETROLEUM", "OLYMPIC", "TITASGAS"
]

def get_mongo_client():
    user = MONGO_CONFIG.get("user")
    pw = MONGO_CONFIG.get("pass")
    host = MONGO_CONFIG.get("host", "localhost")
    port = MONGO_CONFIG.get("port", 27017)
    
    if user and pw:
        uri = f"mongodb://{user}:{pw}@{host}:{port}/"
    else:
        uri = f"mongodb://{host}:{port}/"
        
    return MongoClient(uri)

def get_suffix(board):
    board = board.upper()
    if board == "BLOCK": return "BL"
    elif board == "BUYIN": return "BI"
    elif board == "BUYDBT": return "BD"
    elif board == "SPUBLIC": return "SC"
    elif board == "SDEBT": return "SC"
    elif board == "SBLOCK": return "SBL"
    elif board == "SBUYIN": return "SBI"
    elif board == "ATBPUB": return "AT"
    elif board == "ATBDEBT": return "AT"
    elif board == "ATBBLOCK": return "ATBL"
    elif board == "ATBBUYIN": return "ATBI"
    elif board == "ALTDBT": return "ALTDBT"
    else: return ""

def construct_filter_name(sec_code, board):
    suffix = get_suffix(board)
    if suffix:
        return f"{sec_code}.{suffix}.XDSE"
    return f"{sec_code}.XDSE"

def seed_candles(symbols_filter=None, limit=100000, years=20, cookie=None, all_dse=False):
    print("=" * 60)
    print("🚀 STARTING HISTORICAL CANDLE SEEDER")
    print("=" * 60)
    
    # Read cookie.txt if not explicitly passed
    if not cookie:
        seeder_dir = os.path.dirname(os.path.abspath(__file__))
        cookie_path = os.path.join(seeder_dir, "cookie.txt")
        if os.path.exists(cookie_path):
            try:
                with open(cookie_path, "r") as f:
                    cookie = f.read().strip()
                print(f"[Config] Loaded API Cookie from {cookie_path}.")
            except Exception as e:
                print(f"[Config] Error reading {cookie_path}: {e}")

    client = get_mongo_client()
    db = client[MONGO_CONFIG["db"]]
    market_col = db["market"]
    candles_col = db["candles_1d"]
    
    # 1. Load complete DSE symbol list from Sheltrade API to map targets correctly
    all_dse_instruments = []
    print("[Candles] Fetching DSE symbol list from Sheltrade API...")
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://sheltrade.sheltechbrokerage.com/home",
        "Accept": "*/*",
        "Accept-Language": "en-US,en;q=0.9",
        "Connection": "keep-alive"
    }
    if cookie:
        headers["Cookie"] = cookie

    try:
        res = requests.get(
            "https://sheltrade.sheltechbrokerage.com/shared/getchartsymbollist/?limit=5000",
            headers=headers,
            timeout=15
        )
        if res.status_code == 200:
            for item in res.json():
                symbol = item.get("symbol")
                board = item.get("board", "PUBLIC")
                itype = item.get("type", "EQ")
                if symbol:
                    sec_code = symbol
                    if board and symbol.endswith(f".{board}"):
                        sec_code = symbol[:-len(board)-1]
                    
                    filter_name = construct_filter_name(sec_code, board)
                    
                    all_dse_instruments.append({
                        "sec_code": sec_code,
                        "fsym": symbol,
                        "tsym": board,
                        "type": itype,
                        "filter_name": filter_name
                    })
            print(f"[Candles] Successfully loaded {len(all_dse_instruments)} mapped instruments from Sheltrade API.")
        else:
            print(f"[⚠️ WARNING] Failed to load symbol list from Sheltrade (Status {res.status_code}). Will guess strategies.")
    except Exception as e:
        print(f"[⚠️ WARNING] Error connecting to Sheltrade symbol list API: {e}. Will guess strategies.")

    # 2. Determine target symbols to seed
    target_instruments = []
    if symbols_filter:
        requested_symbols = {s.strip().upper() for s in symbols_filter.split(",")}
        print(f"[Candles] Using user-specified symbols: {requested_symbols}")
        matched_from_api = set()
        for inst in all_dse_instruments:
            if inst["sec_code"].upper() in requested_symbols:
                target_instruments.append(inst)
                matched_from_api.add(inst["sec_code"].upper())
        for s in requested_symbols:
            if s not in matched_from_api:
                target_instruments.append({
                    "sec_code": s,
                    "fsym": f"{s}.PUBLIC",
                    "tsym": "PUBLIC",
                    "type": "EQ",
                    "filter_name": f"{s}.XDSE"
                })
    elif all_dse:
        print("[Candles] `--all-dse` flag active. Seeding all DSE instruments dynamically fetched from Sheltrade.")
        target_instruments = all_dse_instruments
    else:
        # Use database market collection distinct symbols
        raw_symbols = market_col.distinct("sec_code")
        symbols = {s.upper() for s in raw_symbols if s}
        if not symbols:
            print(f"[⚠️ WARNING] The 'market' collection in DB '{MONGO_CONFIG['db']}' is empty!")
            print(f"[⚠️ WARNING] Falling back to standard active DSE list: {FALLBACK_SYMBOLS}")
            symbols = {s.upper() for s in FALLBACK_SYMBOLS}
        
        print(f"[Candles] Retrieved {len(symbols)} unique symbols from 'market' collection.")
        matched_from_api = set()
        for inst in all_dse_instruments:
            if inst["sec_code"].upper() in symbols:
                target_instruments.append(inst)
                matched_from_api.add(inst["sec_code"].upper())
        for s in symbols:
            if s not in matched_from_api:
                target_instruments.append({
                    "sec_code": s,
                    "fsym": f"{s}.PUBLIC",
                    "tsym": "PUBLIC",
                    "type": "EQ",
                    "filter_name": f"{s}.XDSE"
                })

    # 3. Calculate time range
    to_ts = int(time.time())
    from_ts = to_ts - (years * 365 * 24 * 3600)
    print(f"[Candles] Seeding range: {years} years (from {from_ts} to {to_ts})")
    
    candles_col.create_index([("symbol", 1), ("time", 1)], unique=True)
    print("[Candles] Ensured unique index on (symbol, time) in candles_1d collection.")
    
    success_count = 0
    total_inserted = 0
    
    # 4. Fetch & Seed loop
    for idx, inst in enumerate(target_instruments, 1):
        print(f"[{idx}/{len(target_instruments)}] Fetching: {inst['sec_code']} ({inst['fsym']} -> board {inst['tsym']} / type {inst['type']})...", end="", flush=True)
        
        params = {
            "e": "DSE",
            "fsym": inst["fsym"],
            "tsym": inst["tsym"],
            "type": inst["type"],
            "fromTS": from_ts,
            "toTs": to_ts,
            "limit": limit,
            "resolution": "1D"
        }
        
        data = None
        try:
            res = requests.get(
                "https://sheltrade.sheltechbrokerage.com/shared/getchartdata/",
                params=params,
                headers=headers,
                timeout=15
            )
            if res.status_code == 200:
                res_data = res.json()
                if isinstance(res_data, list) and len(res_data) > 0:
                    data = res_data
        except Exception as e:
            print(f" ❌ Connection error: {e}")
            continue
            
        if not data:
            print(" ❌ Failed (no data returned from API)")
            continue
            
        # Transform & prepare bulk upsert operations for BOTH base symbol and filter name
        ops = []
        for item in data:
            try:
                t_val = int(float(item["time"]))
                open_val = float(item["open"])
                high_val = float(item["high"])
                low_val = float(item["low"])
                close_val = float(item["close"])
                volume_val = int(float(item["volume"]))
                
                # Basic candle validation rules
                if high_val < max(open_val, close_val) or low_val > min(open_val, close_val):
                    continue
                
                # Update base symbol document (for C++ real-time writer compatibility)
                ops.append(UpdateOne(
                    {"symbol": inst["sec_code"], "time": t_val},
                    {"$set": {
                        "symbol": inst["sec_code"],
                        "time": t_val,
                        "open": open_val,
                        "high": high_val,
                        "low": low_val,
                        "close": close_val,
                        "volume": volume_val,
                        "trades": 1
                    }},
                    upsert=True
                ))
                
                # Update filter name document (for TradingView chart history query compatibility)
                ops.append(UpdateOne(
                    {"symbol": inst["filter_name"], "time": t_val},
                    {"$set": {
                        "symbol": inst["filter_name"],
                        "time": t_val,
                        "open": open_val,
                        "high": high_val,
                        "low": low_val,
                        "close": close_val,
                        "volume": volume_val,
                        "trades": 1
                    }},
                    upsert=True
                ))
            except Exception:
                continue
                
        if ops:
            result = candles_col.bulk_write(ops, ordered=False)
            upserted_or_matched = result.upserted_count + result.modified_count + result.matched_count
            print(f"  {len(ops) // 2} bars imported successfully under '{inst['sec_code']}' and '{inst['filter_name']}' ({upserted_or_matched} operations processed)")
            success_count += 1
            total_inserted += len(ops) // 2
        else:
            print(" ⚠️ Empty response payload content")
            
    print(f"\n🎉 Completed Candles Seeding! Successfully imported data for {success_count}/{len(target_instruments)} instruments. Total distinct candle records: {total_inserted}")

def seed_market(cookie=None):
    print("=" * 60)
    print("🚀 STARTING MARKET INSTRUMENTS SEEDER")
    print("=" * 60)

    client = get_mongo_client()
    db = client[MONGO_CONFIG["db"]]
    market_col = db["market"]

    # 1. Fetch live DSE symbol list from Sheltrade API
    all_dse_instruments = []
    print("[Market] Fetching live DSE symbol list from Sheltrade API...")
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://sheltrade.sheltechbrokerage.com/home",
        "Accept": "*/*",
        "Accept-Language": "en-US,en;q=0.9",
        "Connection": "keep-alive"
    }
    if cookie:
        headers["Cookie"] = cookie

    try:
        res = requests.get(
            "https://sheltrade.sheltechbrokerage.com/shared/getchartsymbollist/?limit=5000",
            headers=headers,
            timeout=15
        )
        if res.status_code == 200:
            all_dse_instruments = res.json()
            print(f"[Market] Successfully loaded {len(all_dse_instruments)} instruments from Sheltrade API.")
        else:
            print(f"[❌ ERROR] Failed to load symbols from Sheltrade (Status {res.status_code})")
            sys.exit(1)
    except Exception as e:
        print(f"[❌ ERROR] Error connecting to Sheltrade: {e}")
        sys.exit(1)

    # 2. Map existing (filter_name) -> orderbook ID from DB to preserve them
    existing_mappings = {}
    try:
        for doc in market_col.find({}, {"filter_name": 1, "orderbook": 1, "company_name": 1, "sector": 1, "id": 1}):
            fname = doc.get("filter_name")
            ob = doc.get("orderbook")
            if fname and ob:
                existing_mappings[fname.upper()] = {
                    "orderbook": ob,
                    "company_name": doc.get("company_name", ""),
                    "sector": doc.get("sector", ""),
                    "id": doc.get("id", 0)
                }
    except Exception as e:
        print(f"[⚠️ WARNING] Failed to read existing mappings from DB: {e}")

    # Determine latest date partition in DB
    latest_date = datetime.now().strftime("%Y-%m-%d")
    try:
        dates = market_col.distinct("date")
        if dates:
            latest_date = sorted(dates)[-1]
    except Exception:
        pass
    print(f"[Market] Target date partition for seeding: {latest_date}")

    # Get max orderbook and company ID to safely assign new ones
    max_ob = 0
    max_company_id = 0
    for m in existing_mappings.values():
        max_ob = max(max_ob, m["orderbook"])
        max_company_id = max(max_company_id, m["id"])
    if max_ob < 3000:
        max_ob = 3000
    if max_company_id < 2000:
        max_company_id = 2000
        
    next_orderbook_id = max_ob + 1
    next_company_id = max_company_id + 1

    ops = []
    new_instruments_count = 0
    
    # 3. Create bulk operations to upsert each instrument
    for item in all_dse_instruments:
        symbol = item.get("symbol")
        board = item.get("board", "PUBLIC")
        itype = item.get("type", "EQ")
        full_name = item.get("full_name", item.get("description", ""))
        sector = item.get("sector", "")
        
        if not symbol:
            continue
            
        sec_code = symbol
        if board and symbol.endswith(f".{board}"):
            sec_code = symbol[:-len(board)-1]
            
        filter_name = construct_filter_name(sec_code, board)
        filter_upper = filter_name.upper()
        
        # Reuse existing orderbook and company id if we already have a record
        if filter_upper in existing_mappings:
            ob_id = existing_mappings[filter_upper]["orderbook"]
            comp_id = existing_mappings[filter_upper]["id"]
            if not full_name:
                full_name = existing_mappings[filter_upper]["company_name"]
            if not sector:
                sector = existing_mappings[filter_upper]["sector"]
        else:
            ob_id = next_orderbook_id
            comp_id = next_company_id
            next_orderbook_id += 1
            next_company_id += 1
            new_instruments_count += 1
            
        # Build standard market document matching C++ requirements
        doc_set = {
            "date": latest_date,
            "orderbook": ob_id,
            "sec_code": sec_code,
            "filter_name": filter_name,
            "group": board,
            "id": comp_id,
            "company_name": full_name,
            "sector": sector,
            "isin": item.get("ticker", f"BD{ob_id:010d}"),
            "instr": itype,
            "trading_state": "P" if itype == "EQ" else "",
            "open": 0.0,
            "day_high": 0.0,
            "day_low": 0.0,
            "last_price": 0.0,
            "volume": 0,
            "value": 0.0,
            "trades": 0
        }
        
        # Upsert by date, orderbook, and sec_code
        ops.append(UpdateOne(
            {"date": latest_date, "orderbook": ob_id, "sec_code": sec_code},
            {"$set": doc_set},
            upsert=True
        ))

    print(f"[Market] Ready to seed {len(ops)} instruments ({new_instruments_count} new entries, {len(ops) - new_instruments_count} updated).")
    
    if ops:
        result = market_col.bulk_write(ops, ordered=False)
        print(f"🎉 Completed Market Seeding! Seeded/Updated {result.upserted_count + result.modified_count + result.matched_count} instruments in collection 'market'.")
    else:
        print("⚠️ No instruments to write.")

def seed_news_api(cookie=None, symbols_filter=None):
    print("=" * 60)
    print("🚀 STARTING LIVE DSE NEWS API SEEDER")
    print("=" * 60)

    # 1. Load Cookie
    if not cookie:
        seeder_dir = os.path.dirname(os.path.abspath(__file__))
        cookie_path = os.path.join(seeder_dir, "cookie.txt")
        if os.path.exists(cookie_path):
            try:
                with open(cookie_path, "r") as f:
                    cookie = f.read().strip()
                print(f"[Config] Loaded API Cookie from {cookie_path}.")
            except Exception as e:
                print(f"[Config] Error reading {cookie_path}: {e}")

    if not cookie:
        print_cookie_guide()
        sys.exit(1)

    client = get_mongo_client()
    db = client[MONGO_CONFIG["db"]]
    market_col = db["market"]
    news_col = db["news"]

    # Ensure news collection indexes
    news_col.create_index([("date", 1), ("orderbook", 1), ("news_id", 1)], unique=True)
    news_col.create_index([("orderbook", 1)])

    # 2. Get target symbols from market collection
    target_symbols = []
    if symbols_filter:
        target_symbols = [s.strip().upper() for s in symbols_filter.split(",") if s.strip()]
        print(f"[News] Filtering by user symbols: {target_symbols}")
    else:
        # Load all distinct symbols present in market collection
        try:
            target_symbols = sorted([s for s in market_col.distinct("sec_code") if s])
            print(f"[News] Loaded {len(target_symbols)} distinct symbols from database catalog.")
        except Exception as e:
            print(f"[❌ ERROR] Failed to load symbols from market collection: {e}")
            sys.exit(1)

    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://sheltrade.sheltechbrokerage.com/home",
        "Cookie": cookie
    }

    success_count = 0
    total_news_seeded = 0

    # 3. Fetch News Loop
    for idx, ticker in enumerate(target_symbols, 1):
        print(f"[{idx}/{len(target_symbols)}] Fetching news for: {ticker}...", end="", flush=True)
        
        # Look up orderbook ID for PUBLIC board
        orderbook_id = None
        market_doc = market_col.find_one({"sec_code": ticker, "group": "PUBLIC"})
        if market_doc:
            orderbook_id = market_doc.get("orderbook")
        if not orderbook_id:
            # Fallback to any board
            market_doc = market_col.find_one({"sec_code": ticker})
            if market_doc:
                orderbook_id = market_doc.get("orderbook")
        
        if not orderbook_id:
            print(" ❌ Skipped (No orderbook mapping in database)")
            continue

        url = "https://sheltrade.sheltechbrokerage.com/shared/news/"
        params = {
            "ticker": ticker,
            "exchange": "DSE"
        }
        
        try:
            res = requests.get(url, params=params, headers=headers, timeout=15)
            if res.status_code == 200:
                if "text/html" in res.headers.get("Content-Type", "") or res.text.strip().startswith("<!DOCTYPE"):
                    print(" ❌ Session Expired (API returned HTML log-in page)")
                    print_cookie_guide()
                    sys.exit(1)
                
                res_data = res.json()
                news_list = res_data.get("news", [])
                
                if not news_list:
                    print(" (0 items)")
                    continue
                
                ops = []
                for item in news_list:
                    try:
                        nid = int(item.get("id", item.get("nid", item.get("news_id"))))
                        title = str(item.get("news_title", item.get("tl", item.get("title", ""))))
                        ref = str(item.get("news_ref", item.get("rf", item.get("reference", ""))))
                        text = str(item.get("news_text", item.get("nt", item.get("news_text", ""))))
                        firm = str(item.get("exchange", item.get("fid", item.get("firm_id", "DSE"))))
                        
                        date_str = item.get("news_date")
                        if date_str:
                            dt_obj = datetime.strptime(date_str, "%d/%m/%Y")
                            formatted_date = dt_obj.strftime("%Y-%m-%d")
                            formatted_time = "09:00:00.000000"
                        else:
                            pub_at = item.get("published_at")
                            if not pub_at:
                                continue
                            clean_date_str = pub_at.split(".")[0].replace("Z", "")
                            dt_obj = datetime.strptime(clean_date_str, "%Y-%m-%dT%H:%M:%S")
                            formatted_date = dt_obj.strftime("%Y-%m-%d")
                            formatted_time = dt_obj.strftime("%H:%M:%S.000000")
                        
                        ops.append(UpdateOne(
                            {
                                "date": formatted_date,
                                "orderbook": orderbook_id,
                                "news_id": nid
                            },
                            {
                                "$set": {
                                    "date": formatted_date,
                                    "time": formatted_time,
                                    "orderbook": orderbook_id,
                                    "news_id": nid,
                                    "firm_id": firm,
                                    "title": title,
                                    "reference": ref,
                                    "news_text": text
                                }
                            },
                            upsert=True
                        ))
                    except Exception as inner_e:
                        continue
                
                if ops:
                    result = news_col.bulk_write(ops, ordered=False)
                    imported = result.upserted_count + result.modified_count + result.matched_count
                    print(f" ✅ {imported} news items imported successfully.")
                    total_news_seeded += len(ops)
                    success_count += 1
                else:
                    print(" (0 valid items)")
            else:
                print(f" ❌ Failed (API returned HTTP {res.status_code})")
        except Exception as e:
            print(f" ❌ Connection error: {e}")
            continue

    print(f"\n🎉 Completed Live News Seeding! Successfully imported data for {success_count}/{len(target_symbols)} instruments. Total news records seeded: {total_news_seeded}")

def print_cookie_guide():
    print("\n" + "!" * 80)
    print("🇧🇩 COOKIE REQUIRED FOR DYNAMIC NEWS SEEDING")
    print("!" * 80)
    print("Sheltrade API news endpoint-টি সুরক্ষিত এবং এটি ব্যবহারের জন্য একটি সেশন কুকি প্রয়োজন।")
    print("কুকি সেট করতে নিচের যেকোনো একটি পদ্ধতি অনুসরণ করুন:")
    print("\nMETHOD 1 (সুপার ইজি):")
    print("  ১. আপনার ব্রাউজারে Sheltrade-এ লগইন থাকা অবস্থায় F12 চেপে Developer Tools ওপেন করুন।")
    print("  ২. 'Network' ট্যাবে যান এবং যেকোনো রিকোয়েস্ট (যেমন: getchartsymbollist)-এ ক্লিক করুন।")
    print("  ৩. 'Headers' ট্যাবের অধীনে 'Request Headers' সেকশন থেকে 'Cookie' ভ্যালু সম্পূর্ণ কপি করুন।")
    print("  ৪. itch-seeder ফোল্ডারে 'cookie.txt' নামে একটি নতুন ফাইল তৈরি করে কপি করা কুকিটি সেখানে পেস্ট করুন।")
    print("\nMETHOD 2:")
    print("  কমান্ড লাইনে সরাসরি পাস করুন: python3 seeder.py --news-api --cookie \"YOUR_COOKIE_STRING\"")
    print("!" * 80 + "\n")

def seed_news(json_path):
    print("=" * 60)
    print("🚀 STARTING HISTORICAL NEWS SEEDER")
    print("=" * 60)
    
    if not os.path.exists(json_path):
        print(f"❌ ERROR: File not found at {json_path}!")
        sys.exit(1)
        
    print(f"[News] Loading news data from: {json_path}...")
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            news_items = json.load(f)
    except Exception as e:
        print(f"❌ ERROR: Failed to parse JSON news file: {e}")
        sys.exit(1)
        
    print(f"[News] Parsed {len(news_items)} historical news items from JSON.")
    
    client = get_mongo_client()
    db = client[MONGO_CONFIG["db"]]
    news_col = db["news"]
    
    # Ensure correct indexes
    news_col.create_index([("date", 1), ("orderbook", 1), ("news_id", 1)], unique=True)
    news_col.create_index([("orderbook", 1)])
    print("[News] Ensured correct indexes on news collection.")
    
    ops = []
    skipped = 0
    print("[News] Transforming news items to production schema...")
    
    for idx, item in enumerate(news_items, 1):
        try:
            # Extract published_at Date
            pub_at = item.get("published_at", {})
            if isinstance(pub_at, dict) and "$date" in pub_at:
                date_str = pub_at["$date"]
            else:
                date_str = str(pub_at)
                
            # Parse Date to datetime object: "2025-09-10T02:25:01.000Z"
            # Strip potential milliseconds and Z for robust parsing
            clean_date_str = date_str.split(".")[0].replace("Z", "")
            dt_obj = datetime.strptime(clean_date_str, "%Y-%m-%dT%H:%M:%S")
            
            # Target formatted date & time strings
            formatted_date = dt_obj.strftime("%Y-%m-%d")
            formatted_time = dt_obj.strftime("%H:%M:%S.000000") # Match ITCH hh:mm:ss.mmmuuu precision
            
            # Map standard fields
            ops.append(UpdateOne(
                {
                    "date": formatted_date,
                    "orderbook": int(item["ob"]),
                    "news_id": int(item["nid"])
                },
                {
                    "$set": {
                        "date": formatted_date,
                        "time": formatted_time,
                        "orderbook": int(item["ob"]),
                        "news_id": int(item["nid"]),
                        "firm_id": str(item["fid"]),
                        "title": str(item["tl"]),
                        "reference": str(item.get("rf", "")),
                        "news_text": str(item.get("nt", ""))
                    }
                },
                upsert=True
            ))
        except Exception:
            skipped += 1
            continue
            
    print(f"[News] Ready to bulk write {len(ops)} news operations (skipped {skipped} corrupt entries).")
    
    if ops:
        # Write in batches to avoid BSON payload limit size issues
        batch_size = 10000
        total_upserted = 0
        for i in range(0, len(ops), batch_size):
            batch = ops[i:i+batch_size]
            result = news_col.bulk_write(batch, ordered=False)
            total_upserted += len(batch)
            print(f"  Processed news batch {i // batch_size + 1}: {total_upserted}/{len(ops)} items seeded.")
            
        print(f"\n🎉 Completed News Seeding! Successfully imported {total_upserted} news items into the news collection.")
    else:
        print("⚠️ No valid news items to import.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ITCH Production Historical Data Seeder")
    parser.add_argument("--candles", action="store_true", help="Seed 20 years of daily candlestick data from Sheltrade")
    parser.add_argument("--news", action="store_true", help="Seed historical news from local JSON file")
    parser.add_argument("--news-api", action="store_true", help="Seed live news dynamically from Sheltrade API")
    parser.add_argument("--all", action="store_true", help="Seed both candles and news data")
    parser.add_argument("--seed-market", action="store_true", help="Seed all 1,423 DSE instruments into the database 'market' collection")
    parser.add_argument("--all-dse", action="store_true", help="Seed 20 years of daily candlestick data for ALL 1,423 DSE instruments")
    parser.add_argument("--symbols", type=str, default=None, help="Comma-separated list of symbols to seed candles for")
    parser.add_argument("--years", type=int, default=20, help="Number of years of historical candles to fetch (default: 20)")
    parser.add_argument("--news-file", type=str, default="/home/saiful/Desktop/saiful/trading.historical_news_data.json", help="Path to historical news JSON file")
    parser.add_argument("--cookie", type=str, default=None, help="Optional Cookie string for Sheltrade API authentication")
    
    args = parser.parse_args()
    
    if not (args.candles or args.news or args.news_api or args.all or args.all_dse or args.seed_market):
        parser.print_help()
        sys.exit(0)
        
    if args.seed_market:
        seed_market(cookie=args.cookie)
        
    if args.candles or args.all or args.all_dse:
        seed_candles(symbols_filter=args.symbols, years=args.years, cookie=args.cookie, all_dse=args.all_dse)
        
    if args.news_api:
        seed_news_api(cookie=args.cookie, symbols_filter=args.symbols)
        
    if args.news or args.all:
        seed_news(args.news_file)

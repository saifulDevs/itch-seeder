# ⚡ ITCH Historical Data Seeder

This is a separate, production-ready utility tool designed to fetch, transform, and seed large-scale historical data (candles and news) into the MongoDB collections used by your C++ ITCH backend and TradingView integration.

---

## ✨ Features

- **🚀 20-Year Candle Seeder (`--candles`)**: Queries the local or production MongoDB database to fetch all registered market symbols, downloads daily historical candles from Sheltrade's public API spanning up to 20 years, and batch-upserts them directly into the `candles_1m` collection.
- **📰 Historical News Seeder (`--news`)**: Reads the `trading.historical_news_data.json` backup file, automatically translates the ISO datetime field into `date` and `time` formats compatible with the C++ server's news feeds, and imports them into the `news` collection.
- **🔌 Zero Config Setup**: Automatically scans and loads host, port, database, and credential parameters directly from your main `itch/config.yml` configuration file.
- **⚡ Bulk Operations**: Employs MongoDB `bulk_write` operations for high performance.

---

## 🛠️ Quick Installation

1. Navigate to the seeder directory:
   ```bash
   cd /home/saiful/Desktop/saiful/itch-seeder
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

---

## 🏃 How to Run

### 1. Run Everything (Candles + News)
To seed 20 years of daily candles for all instruments and import the entire historical news collection:
```bash
python seeder.py --all
```

### 2. Run Candle Seeder Only
Fetch and import 20 years of historical daily candles for all symbols listed in your `market` collection:
```bash
python seeder.py --candles
```

#### Custom Options for Candles:
- **Seed specific symbols only**:
  ```bash
  python seeder.py --candles --symbols ABBANK,GP,BEXIMCO
  ```
- **Limit the years of history** (e.g., fetch only the last 5 years):
  ```bash
  python seeder.py --candles --years 5
  ```

### 3. Run News Seeder Only
Import the historical news from the JSON file:
```bash
python seeder.py --news
```

#### Custom Options for News:
- **Provide a custom path to the news JSON backup**:
  ```bash
  python seeder.py --news --news-file /absolute/path/to/file.json
  ```

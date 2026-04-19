# 台股監控系統

## 部署步驟

### 1. 安裝依賴
```bash
pip install -r requirements.txt
```

### 2. 設定環境變數
複製 `.env.example` 為 `.env`，填入你的設定：
```bash
cp .env.example .env
```

編輯 `.env`：
```env
# 永豐 API（Shioaji）
SINOPAC_API_KEY=your_api_key
SINOPAC_SECRET_KEY=your_secret_key

# Telegram 通知
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_CHAT_ID=your_chat_id
```

### 3. 初始化資料庫
```bash
python init_db.py
```

### 4. 啟動程式
```bash
python app.py
```

開啟瀏覽器：http://localhost:5001

## 功能

- **監控清單**：新增/刪除股票，設定價格監控條件
- **技術分析**：MA5/MA20、BestFourPoint、趨勢分析
- **營收查詢**：從 MOPS 自動抓取月營收資料
- **Telegram 通知**：價格/成交量/營收異常時發送通知

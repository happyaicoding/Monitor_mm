# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

台股監控系統 - 監控股票價格、成交量、營收資料，並透過 Telegram 發送通知。

## 啟動命令

```bash
cd /c/Users/admin/Monitor_mm
python app.py
```

Flask 運行於 `http://localhost:5001`，Shioaji 使用模擬模式。

## 環境設定

敏感設定放在 `.env` 檔案：
- `SINOPAC_API_KEY` / `SINOPAC_SECRET_KEY` - 永豐 API 憑證
- `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` - Telegram 通知

## 架構

### 核心服務（全域實例）

| 模組 | 變數 | 用途 |
|------|------|------|
| `monitor.py` | `monitor` | 股價/成交量監控、排程執行 |
| `notifier.py` | `notifier` | Telegram 通知發送 |
| `revenue.py` | `revenue_service` | MOPS 營收資料取得 |
| `shioaji_service.py` | `shioaji_service` | 永豐 Shioaji API 整合 |

### 資料層

- **SQLite** (`stock_monitor.db`) + SQLAlchemy ORM
- **DAO 模式**: `StockWatchDAO`, `RevenueDataDAO`, `NotificationLogDAO`
- WAL 模式配置於 `database.py:get_engine()`

### 排程任務（APScheduler）

| Job ID | 執行時間 | 功能 |
|--------|----------|------|
| `price_volume_monitor` | 每 3 分鐘 (9-13 點) | 檢查價格/成交量條件 |
| `after_hours_analysis` | 平日 13:35 | 盤後技術分析 (MA5/MA20/BestFourPoint) |
| `revenue_check_*` | 每月 1-10 日 14/16/18/20/22 點 | 檢查 MOPS 營收 |

### API 路由 (`app.py`)

- `GET/POST /api/watchlist` - 監控清單 CRUD
- `GET /api/price/<stock_code>` - 即時股價 (twstock)
- `GET /api/analyze/<stock_code>` - 技術分析
- `POST /api/analyze/all` - 批量分析 + Telegram 報送
- `GET /api/revenue/<stock_code>` - 營收歷史
- `GET /api/status` - 系統狀態

### 通知觸發條件

- **價格**: 現價大於/小於監控價位（每日一次）
- **成交量**: 為昨日 2-5 倍（每日一次）
- **營收**: 數值變化時通知

## 依賴

`requirements.txt` 主要套件：
- `flask` - Web 框架
- `sqlalchemy` - ORM
- `shioaji` - 永豐 API
- `twstock` - 股價資料
- `apscheduler` - 排程
- `requests` - HTTP
- `beautifulsoup4` - 網頁解析

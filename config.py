# config.py - 應用程式設定
import os

class Config:
    """應用程式設定"""
    # Flask 設定
    SECRET_KEY = os.environ.get('SECRET_KEY', 'stock-monitor-secret-key-2024')

    # 資料庫設定
    DATABASE_PATH = os.path.join(os.path.dirname(__file__), 'stock_monitor.db')

    # 永豐 API 設定 (從環境變數讀取)
    SINOPAC_API_KEY = os.environ.get('SINOPAC_API_KEY', '')
    SINOPAC_SECRET_KEY = os.environ.get('SINOPAC_SECRET_KEY', '')

    # Telegram 設定 (從環境變數讀取)
    TELEGRAM_BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN', '')
    TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID', '')

    # 監控設定
    CHECK_INTERVAL_SECONDS = 180  # 每3分鐘檢查一次
    MONITORING_START_HOUR = 9
    MONITORING_END_HOUR = 13
    MONITORING_END_MINUTE = 30

    # 成交量監控倍數範圍
    VOLUME_MULTIPLIER_MIN = 2
    VOLUME_MULTIPLIER_MAX = 5

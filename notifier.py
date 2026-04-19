# notifier.py - Telegram 通知服務
import os
import logging
from datetime import datetime, date
import requests
from config import Config

logger = logging.getLogger(__name__)


class TelegramNotifier:
    """Telegram 通知服務"""

    def __init__(self, bot_token=None, chat_id=None):
        self.bot_token = bot_token or Config.TELEGRAM_BOT_TOKEN
        self.chat_id = chat_id or Config.TELEGRAM_CHAT_ID
        self.api_url = f"https://api.telegram.org/bot{self.bot_token}" if self.bot_token else None

    @property
    def is_configured(self):
        """檢查是否已設定 Telegram"""
        return bool(self.bot_token and self.chat_id)

    def send_message(self, message, parse_mode='Markdown'):
        """
        發送 Telegram 訊息
        回傳: (success: bool, message_id: str or error: str)
        """
        if not self.is_configured:
            logger.warning("Telegram 未設定，跳過通知")
            return False, "Telegram 未設定"

        try:
            url = f"{self.api_url}/sendMessage"
            payload = {
                'chat_id': self.chat_id,
                'text': message,
                'parse_mode': parse_mode
            }

            response = requests.post(url, json=payload, timeout=10)
            result = response.json()

            if result.get('ok'):
                msg_id = result.get('result', {}).get('message_id')
                logger.info(f"Telegram 通知發送成功: {msg_id}")
                return True, msg_id
            else:
                error_msg = result.get('description', '未知錯誤')
                logger.error(f"Telegram 發送失敗: {error_msg}")
                return False, error_msg

        except requests.exceptions.Timeout:
            logger.error("Telegram 發送超時")
            return False, "發送超時"
        except requests.exceptions.RequestException as e:
            logger.error(f"Telegram 發送失敗: {e}")
            return False, str(e)
        except Exception as e:
            logger.error(f"Telegram 發送異常: {e}")
            return False, str(e)

    def send_price_alert(self, stock_code, stock_name, condition, watch_price, current_price):
        """
        發送價格監控通知
        格式: 股票代碼+股票名稱+觸發時間+大於或小於+監控價位
        """
        trigger_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        message = f"🚨 *價格監控通知*\n\n"
        message += f"📌 *股票:* {stock_code} {stock_name or ''}\n"
        message += f"⏰ *觸發時間:* {trigger_time}\n"
        message += f"📊 *條件:* {condition} {watch_price}\n"
        message += f"💰 *現價:* {current_price}\n"

        return self.send_message(message)

    def send_volume_alert(self, stock_code, stock_name, current_volume, yesterday_volume, multiplier):
        """
        發送成交量監控通知
        格式: 股票代碼+股票名稱+觸發時間+即時成交量是昨日成交量的幾倍
        """
        trigger_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        message = f"📈 *成交量監控通知*\n\n"
        message += f"📌 *股票:* {stock_code} {stock_name or ''}\n"
        message += f"⏰ *觸發時間:* {trigger_time}\n"
        message += f"📊 *成交量:* 今日 {current_volume:,} / 昨日 {yesterday_volume:,}\n"
        message += f"⚡ *倍數:* 昨日的 {multiplier:.1f} 倍\n"

        return self.send_message(message)

    def send_monitoring_start(self, status="成功"):
        """系統啟動時的通知"""
        message = f"✅ *系統啟動通知*\n\n"
        message += f"📅 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        message += f"🔗 永豐API: {status}\n"
        message += f"📍 監控程式已啟動"

        return self.send_message(message)

    def send_monitoring_stop(self):
        """監控停止通知 (13:31)"""
        message = f"🔴 *監控程式已停止*\n\n"
        message += f"📅 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        message += f"祝您今日賺錢！"

        return self.send_message(message)

    def send_revenue_update(self, stock_code, stock_name, year_month, revenue):
        """發送營收更新通知"""
        message = f"💵 *營收更新通知*\n\n"
        message += f"📌 *股票:* {stock_code} {stock_name or ''}\n"
        message += f"📅 *年月:* {year_month}\n"
        message += f"💰 *營收:* {revenue:,.0f}\n"

        return self.send_message(message)

    def send_analysis_report(self, stock_code, analysis_data):
        """發送分析報告通知"""
        message = f"📊 *分析報告*\n\n"
        message += f"📌 *股票:* {stock_code}\n"
        message += f"📍 *5日趨勢:* {analysis_data.get('ma5_trend', 'N/A')}\n"
        message += f"📍 *20日趨勢:* {analysis_data.get('ma20_trend', 'N/A')}\n"
        message += f"📊 *買賣點:* {analysis_data.get('best_four_point', 'N/A')}\n"
        message += f"📈 *當日趨勢:* {analysis_data.get('today_trend', 'N/A')}\n"

        return self.send_message(message)

    def send_error_alert(self, error_type, error_message):
        """發送錯誤警報"""
        message = f"⚠️ *錯誤警報*\n\n"
        message += f"📌 *類型:* {error_type}\n"
        message += f"📝 *訊息:* {error_message}\n"
        message += f"⏰ *時間:* {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"

        return self.send_message(message)


# 全域通知服務實例
notifier = TelegramNotifier()

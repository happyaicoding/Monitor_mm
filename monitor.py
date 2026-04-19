# monitor.py - 股價監控服務 (F-002, F-003)
import logging
from datetime import datetime, date, time
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
import twstock
import time as time_module

from config import Config
from database import get_session, StockWatchDAO, NotificationLogDAO
from notifier import notifier

logger = logging.getLogger(__name__)


class StockMonitor:
    """股價監控服務"""

    def __init__(self):
        self.scheduler = BackgroundScheduler()
        self.is_running = False
        self._init_jobs()

    def _init_jobs(self):
        """初始化排程工作"""

        # F-002: 價格與成交量監控 (每3分鐘)
        self.scheduler.add_job(
            self.check_price_and_volume,
            CronTrigger(minute='*/3', hour='9-13', day_of_week='mon-fri'),
            id='price_volume_monitor',
            name='價格與成交量監控',
            replace_existing=True
        )

        # F-002: 監控停止通知 (13:31)
        self.scheduler.add_job(
            self.stop_monitoring,
            CronTrigger(minute=31, hour=13, day_of_week='mon-fri'),
            id='monitoring_stop',
            name='監控停止',
            replace_existing=True
        )

        # F-003: 盤後分析 (平日 13:35)
        self.scheduler.add_job(
            self.run_analysis,
            CronTrigger(minute=35, hour=13, day_of_week='mon-fri'),
            id='after_hours_analysis',
            name='盤後分析',
            replace_existing=True
        )

        # F-005: 營收監控 (每月1-10日 14:00, 16:00, 18:00, 20:00, 22:00)
        for hour in [14, 16, 18, 20, 22]:
            self.scheduler.add_job(
                self.check_revenue,
                CronTrigger(hour=hour, minute=0, day='1-10'),
                id=f'revenue_check_{hour}',
                name=f'營收檢查 {hour}:00',
                replace_existing=True
            )

    def is_trading_hours(self):
        """檢查是否在交易時間 (週一至週五 09:00-13:30)"""
        now = datetime.now()
        weekday = now.weekday()  # 0=週一, 6=週日
        current_time = now.time()

        if weekday > 4:  # 週末
            return False

        trading_start = time(9, 0)
        trading_end = time(13, 30)

        return trading_start <= current_time <= trading_end

    def check_price_and_volume(self):
        """檢查所有監控股票的價格與成交量"""
        if not self.is_trading_hours():
            logger.info("非交易時間，跳過監控")
            return

        logger.info("執行價格與成交量監控...")
        session = get_session()

        try:
            dao = StockWatchDAO(session)
            stocks = dao.get_all()

            if not stocks:
                logger.info("監控清單為空")
                return

            for stock in stocks:
                try:
                    self._check_single_stock(stock, dao, session)
                    time_module.sleep(1)  # 避免 API 請求過快
                except Exception as e:
                    logger.error(f"檢查股票 {stock.stock_code} 時發生錯誤: {e}")
                    continue

        except Exception as e:
            logger.error(f"監控執行失敗: {e}")
            notifier.send_error_alert("監控錯誤", str(e))
        finally:
            session.close()

    def _check_single_stock(self, stock, dao, session):
        """檢查單一股票"""
        stock_code = stock.stock_code

        try:
            # 取得即時資料
            stock_data = twstock.Stock(stock_code)
            price_data = stock_data.price
            capacity_data = stock_data.capacity

            if not price_data:
                logger.warning(f"股票 {stock_code} 無價格資料")
                return

            current_price = price_data[-1]
            current_volume = capacity_data[-1] if capacity_data else 0
            yesterday_volume = capacity_data[-2] if capacity_data and len(capacity_data) >= 2 else 0

            # 更新資料庫
            dao.update_price_info(
                stock_code,
                current_price=current_price,
                current_volume=current_volume,
                yesterday_volume=yesterday_volume
            )
            session.commit()

            # 檢查價格監控條件
            self._check_price_condition(stock, current_price, dao, session)

            # 檢查成交量監控條件
            self._check_volume_condition(stock, current_volume, yesterday_volume, dao, session)

        except Exception as e:
            logger.error(f"取得股票 {stock_code} 資料失敗: {e}")
            raise

    def _check_price_condition(self, stock, current_price, dao, session):
        """檢查價格監控條件"""
        # 檢查是否已通知
        if stock.price_notified_today:
            return

        triggered = False
        if stock.watch_condition == '大於' and current_price > stock.watch_price:
            triggered = True
        elif stock.watch_condition == '小於' and current_price < stock.watch_price:
            triggered = True

        if triggered:
            success, _ = notifier.send_price_alert(
                stock_code=stock.stock_code,
                stock_name=stock.stock_name,
                condition=stock.watch_condition,
                watch_price=stock.watch_price,
                current_price=current_price
            )

            if success:
                stock.price_notified_today = True
                stock.last_notification_date = date.today()
                session.commit()

                # 記錄日誌
                log_dao = NotificationLogDAO(session)
                log_dao.add_log(
                    stock_code=stock.stock_code,
                    notification_type='price_alert',
                    notification_message=f"價格{stock.watch_condition}{stock.watch_price}，現價{current_price}"
                )
                session.commit()
                logger.info(f"股票 {stock.stock_code} 價格通知已發送")

    def _check_volume_condition(self, stock, current_volume, yesterday_volume, dao, session):
        """檢查成交量監控條件 (2-5倍)"""
        if not yesterday_volume or yesterday_volume == 0:
            return

        ratio = current_volume / yesterday_volume

        # 檢查是否在 2-5 倍範圍內
        if ratio < Config.VOLUME_MULTIPLIER_MIN or ratio > Config.VOLUME_MULTIPLIER_MAX:
            return

        # 檢查是否已通知 (每倍數通知一次)
        multiplier_key = int(ratio)
        if multiplier_key > 5:
            multiplier_key = 5

        # 簡化: 每日成交量通知一次 (可擴展為每倍數通知)
        if stock.volume_notified_today:
            return

        success, _ = notifier.send_volume_alert(
            stock_code=stock.stock_code,
            stock_name=stock.stock_name,
            current_volume=current_volume,
            yesterday_volume=yesterday_volume,
            multiplier=ratio
        )

        if success:
            stock.volume_notified_today = True
            stock.last_notification_date = date.today()
            session.commit()

            # 記錄日誌
            log_dao = NotificationLogDAO(session)
            log_dao.add_log(
                stock_code=stock.stock_code,
                notification_type='volume_alert',
                notification_message=f"成交量為昨日的 {ratio:.1f} 倍"
            )
            session.commit()
            logger.info(f"股票 {stock.stock_code} 成交量通知已發送")

    def stop_monitoring(self):
        """停止監控並發送通知"""
        logger.info("監控程式已停止")
        notifier.send_monitoring_stop()

    def run_analysis(self):
        """執行盤後分析"""
        logger.info("執行盤後分析...")
        session = get_session()

        try:
            dao = StockWatchDAO(session)
            stocks = dao.get_all()

            for stock in stocks:
                try:
                    analysis = self._analyze_single_stock(stock.stock_code)
                    if analysis:
                        # 更新技術分析資料
                        dao.update_technical_info(
                            stock.stock_code,
                            ma5=analysis.get('ma5'),
                            ma20=analysis.get('ma20'),
                            best_four_point=analysis.get('best_four_point')
                        )
                        session.commit()

                        # 發送分析報告
                        notifier.send_analysis_report(stock.stock_code, analysis)
                        logger.info(f"股票 {stock.stock_code} 分析完成")

                    time_module.sleep(1)
                except Exception as e:
                    logger.error(f"分析股票 {stock.stock_code} 失敗: {e}")
                    continue

        except Exception as e:
            logger.error(f"盤後分析執行失敗: {e}")
        finally:
            session.close()

    def _analyze_single_stock(self, stock_code):
        """分析單一股票 (F-003)"""
        try:
            stock = twstock.Stock(stock_code)
            price_data = stock.price

            if not price_data:
                return None

            current_price = price_data[-1]

            # 5MA 分析
            ma5 = round(sum(price_data[-5:]) / 5, 2) if len(price_data) >= 5 else None
            ma5_trend = '高於5日均價' if (ma5 and current_price > ma5) else '低於5日均價' if ma5 else '無法計算'

            # 20MA 分析
            ma20 = round(sum(price_data[-20:]) / 20, 2) if len(price_data) >= 20 else None
            ma20_trend = '高於20日均價' if (ma20 and current_price > ma20) else '低於20日均價' if ma20 else '無法計算'

            # BestFourPoint 分析
            bfp = twstock.BestFourPoint(stock)
            bfp_result = bfp.best_four_point()
            bfp_str = str(bfp_result) if bfp_result else '無買賣訊號'

            # 當日趨勢分析
            high_prices = stock.high
            low_prices = stock.low
            today_trend = '盤整'

            if len(high_prices) >= 2 and len(low_prices) >= 2:
                today_high = high_prices[-1]
                today_low = low_prices[-1]
                yesterday_high = high_prices[-2]
                yesterday_low = low_prices[-2]

                if today_high > yesterday_high and today_low > yesterday_low:
                    today_trend = '日出趨勢'
                elif today_high < yesterday_high and today_low < yesterday_low:
                    today_trend = '日落趨勢'

            return {
                'stock_code': stock_code,
                'current_price': current_price,
                'ma5': ma5,
                'ma20': ma20,
                'ma5_trend': ma5_trend,
                'ma20_trend': ma20_trend,
                'best_four_point': bfp_str,
                'today_trend': today_trend
            }

        except Exception as e:
            logger.error(f"分析股票 {stock_code} 時發生錯誤: {e}")
            return None

    def check_revenue(self):
        """檢查營收資料 (F-005)"""
        logger.info("執行營收檢查...")
        # F-005: 從 https://mopsov.twse.com.tw/mops/web/t05st10_ifrs 取得營收資料
        # 實作待完成
        pass

    def start(self):
        """啟動監控服務"""
        if self.is_running:
            logger.warning("監控服務已在執行中")
            return

        self.scheduler.start()
        self.is_running = True
        logger.info("監控服務已啟動")

        # 發送啟動通知 (測試永豐 API 連線)
        try:
            # 嘗試取得一筆資料測試連線
            test_stock = twstock.Stock('2330')
            if test_stock.price:
                notifier.send_monitoring_start(status="連線成功")
            else:
                notifier.send_monitoring_start(status="連線成功但無資料")
        except Exception as e:
            notifier.send_monitoring_start(status=f"連線失敗: {e}")
            logger.error(f"永豐 API 連線測試失敗: {e}")

    def stop(self):
        """停止監控服務"""
        if not self.is_running:
            return

        self.scheduler.shutdown(wait=False)
        self.is_running = False
        logger.info("監控服務已停止")

    def reset_daily_flags(self):
        """重置每日通知旗標 (每日開盤前執行)"""
        session = get_session()
        try:
            dao = StockWatchDAO(session)
            dao.reset_daily_notifications()
            session.commit()
            logger.info("每日通知旗標已重置")
        except Exception as e:
            logger.error(f"重置每日通知旗標失敗: {e}")
        finally:
            session.close()


# 全域監控服務實例
monitor = StockMonitor()

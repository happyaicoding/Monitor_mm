# database.py - 資料庫初始化與操作
import sqlite3
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, scoped_session
from config import Config
from models import Base, StockWatch, RevenueData, NotificationLog


def get_engine():
    """建立資料庫引擎,設定 WAL 模式"""
    engine = create_engine(
        f'sqlite:///{Config.DATABASE_PATH}',
        connect_args={'check_same_thread': False}  # 支援多執行緒
    )

    # 設定 WAL 模式以支援高效讀寫併發
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_conn, connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA busy_timeout=5000;")
        cursor.close()

    return engine


def init_database():
    """初始化資料庫,建立所有表格"""
    engine = get_engine()

    # 建立所有表格
    Base.metadata.create_all(engine)
    print(f"資料庫初始化完成: {Config.DATABASE_PATH}")

    return engine


def get_session():
    """取得資料庫連線 Session"""
    engine = get_engine()
    session_factory = sessionmaker(bind=engine)
    Session = scoped_session(session_factory)
    return Session()


class StockWatchDAO:
    """監控清單資料存取物件"""

    def __init__(self, session):
        self.session = session

    def add_or_update(self, stock_code, watch_price, watch_condition, stock_name=None):
        """
        新增或更新監控股票
        若股票代碼已存在則覆蓋原資料
        """
        existing = self.session.query(StockWatch).filter_by(stock_code=stock_code).first()

        if existing:
            existing.watch_price = watch_price
            existing.watch_condition = watch_condition
            if stock_name:
                existing.stock_name = stock_name
            existing.updated_at = __import__('datetime').datetime.now()
            print(f"更新監控股票: {stock_code}")
            return existing
        else:
            new_stock = StockWatch(
                stock_code=stock_code,
                stock_name=stock_name,
                watch_price=watch_price,
                watch_condition=watch_condition
            )
            self.session.add(new_stock)
            print(f"新增監控股票: {stock_code}")
            return new_stock

    def get_all(self):
        """取得所有監控股票"""
        return self.session.query(StockWatch).all()

    def get_by_stock_code(self, stock_code):
        """依股票代碼取得監控股票"""
        return self.session.query(StockWatch).filter_by(stock_code=stock_code).first()

    def delete(self, stock_code):
        """刪除監控股票"""
        stock = self.get_by_stock_code(stock_code)
        if stock:
            self.session.delete(stock)
            print(f"刪除監控股票: {stock_code}")
            return True
        return False

    def update_price_info(self, stock_code, current_price=None, current_volume=None,
                          yesterday_volume=None, closing_price=None):
        """更新股價資訊"""
        stock = self.get_by_stock_code(stock_code)
        if stock:
            if current_price is not None:
                stock.current_price = current_price
            if current_volume is not None:
                stock.current_volume = current_volume
            if yesterday_volume is not None:
                stock.yesterday_volume = yesterday_volume
            if closing_price is not None:
                stock.closing_price = closing_price
            return stock
        return None

    def update_technical_info(self, stock_code, ma5=None, ma20=None, best_four_point=None):
        """更新技術分析資訊"""
        stock = self.get_by_stock_code(stock_code)
        if stock:
            if ma5 is not None:
                stock.ma5 = ma5
            if ma20 is not None:
                stock.ma20 = ma20
            if best_four_point is not None:
                stock.best_four_point = best_four_point
            return stock
        return None

    def reset_daily_notifications(self):
        """重置每日通知狀態"""
        from datetime import date
        today = date.today()

        stocks = self.get_all()
        for stock in stocks:
            if stock.last_notification_date != today:
                stock.price_notified_today = False
                stock.volume_notified_today = False
                stock.last_notification_date = today


class RevenueDataDAO:
    """營收資料資料存取物件"""

    def __init__(self, session):
        self.session = session

    def add_or_update(self, stock_code, year_month, revenue=None, prev_year_revenue=None,
                      change_amount=None, yoy=None, ytd_revenue=None, prev_ytd_revenue=None,
                      ytd_change_amount=None, ytd_yoy=None, note=None):
        """新增或更新營收資料"""
        existing = self.session.query(RevenueData).filter_by(
            stock_code=stock_code,
            year_month=year_month
        ).first()

        if existing:
            if revenue is not None:
                existing.revenue = revenue
            if prev_year_revenue is not None:
                existing.prev_year_revenue = prev_year_revenue
            if change_amount is not None:
                existing.change_amount = change_amount
            if yoy is not None:
                existing.yoy = yoy
            if ytd_revenue is not None:
                existing.ytd_revenue = ytd_revenue
            if prev_ytd_revenue is not None:
                existing.prev_ytd_revenue = prev_ytd_revenue
            if ytd_change_amount is not None:
                existing.ytd_change_amount = ytd_change_amount
            if ytd_yoy is not None:
                existing.ytd_yoy = ytd_yoy
            if note is not None:
                existing.note = note
            existing.updated_at = __import__('datetime').datetime.now()
            return existing
        else:
            new_revenue = RevenueData(
                stock_code=stock_code,
                year_month=year_month,
                revenue=revenue,
                prev_year_revenue=prev_year_revenue,
                change_amount=change_amount,
                yoy=yoy,
                ytd_revenue=ytd_revenue,
                prev_ytd_revenue=prev_ytd_revenue,
                ytd_change_amount=ytd_change_amount,
                ytd_yoy=ytd_yoy,
                note=note
            )
            self.session.add(new_revenue)
            return new_revenue

    def get_by_stock(self, stock_code):
        """取得指定股票的營收資料"""
        return self.session.query(RevenueData).filter_by(
            stock_code=stock_code
        ).order_by(RevenueData.year_month.desc()).all()

    def get_latest(self, stock_code):
        """取得最新營收資料"""
        return self.session.query(RevenueData).filter_by(
            stock_code=stock_code
        ).order_by(RevenueData.year_month.desc()).first()

    def delete_by_stock(self, stock_code):
        """刪除指定股票的所有營收資料"""
        self.session.query(RevenueData).filter_by(stock_code=stock_code).delete()

    def get_all(self):
        """取得所有營收資料"""
        return self.session.query(RevenueData).order_by(
            RevenueData.stock_code, RevenueData.year_month.desc()
        ).all()


class NotificationLogDAO:
    """通知日誌資料存取物件"""

    def __init__(self, session):
        self.session = session

    def add_log(self, stock_code, notification_type, notification_message):
        """新增通知日誌"""
        log = NotificationLog(
            stock_code=stock_code,
            notification_type=notification_type,
            notification_message=notification_message
        )
        self.session.add(log)
        return log

    def get_recent_logs(self, stock_code=None, limit=50):
        """取得最近的通知日誌"""
        query = self.session.query(NotificationLog)
        if stock_code:
            query = query.filter_by(stock_code=stock_code)
        return query.order_by(NotificationLog.sent_at.desc()).limit(limit).all()

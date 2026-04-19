# models.py - 資料庫模型
from datetime import datetime, date
from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, Date, create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from config import Config

Base = declarative_base()


class StockWatch(Base):
    """監控清單模型"""
    __tablename__ = 'stock_watch'

    id = Column(Integer, primary_key=True, autoincrement=True)
    stock_code = Column(String(10), unique=True, nullable=False, index=True, comment='股票代碼')
    stock_name = Column(String(50), nullable=True, comment='股票名稱')
    watch_price = Column(Float, nullable=False, comment='監控價位')
    watch_condition = Column(String(10), nullable=False, comment='監控條件: 大於 或 小於')
    created_at = Column(DateTime, default=datetime.now, comment='建立時間')
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment='更新時間')

    # 即時價格資訊 (非持久化欄位,每次API取得)
    current_price = Column(Float, nullable=True)
    current_volume = Column(Integer, nullable=True)
    yesterday_volume = Column(Integer, nullable=True)
    closing_price = Column(Float, nullable=True)

    # 技術分析資料
    ma5 = Column(Float, nullable=True, comment='5日均價')
    ma20 = Column(Float, nullable=True, comment='20日均價')
    best_four_point = Column(String(100), nullable=True, comment='BestFourPoint結果')

    # 通知狀態
    price_notified_today = Column(Boolean, default=False, comment='今日價格監控已通知')
    volume_notified_today = Column(Boolean, default=False, comment='今日成交量監控已通知')
    last_notification_date = Column(Date, nullable=True, comment='最後通知日期')

    def __repr__(self):
        return f'<StockWatch {self.stock_code} - {self.stock_name}>'

    def to_dict(self):
        """轉換為字典格式"""
        return {
            'id': self.id,
            'stock_code': self.stock_code,
            'stock_name': self.stock_name,
            'watch_price': self.watch_price,
            'watch_condition': self.watch_condition,
            'current_price': self.current_price,
            'current_volume': self.current_volume,
            'yesterday_volume': self.yesterday_volume,
            'closing_price': self.closing_price,
            'ma5': self.ma5,
            'ma20': self.ma20,
            'best_four_point': self.best_four_point,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


class RevenueData(Base):
    """營收資料模型"""
    __tablename__ = 'revenue_data'

    id = Column(Integer, primary_key=True, autoincrement=True)
    stock_code = Column(String(10), nullable=False, index=True, comment='股票代碼')
    year_month = Column(String(7), nullable=False, comment='年月 (YYYY-MM)')
    revenue = Column(Float, nullable=True, comment='本月營收')
    prev_year_revenue = Column(Float, nullable=True, comment='去年同期營收')
    change_amount = Column(Float, nullable=True, comment='增減金額')
    yoy = Column(Float, nullable=True, comment=' YoY 增減百分比')
    ytd_revenue = Column(Float, nullable=True, comment='本年累計營收')
    prev_ytd_revenue = Column(Float, nullable=True, comment='去年累計營收')
    ytd_change_amount = Column(Float, nullable=True, comment='累計增減金額')
    ytd_yoy = Column(Float, nullable=True, comment='累計 YoY')
    note = Column(String(200), nullable=True, comment='備註')
    created_at = Column(DateTime, default=datetime.now, comment='建立時間')
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment='更新時間')

    def __repr__(self):
        return f'<RevenueData {self.stock_code} - {self.year_month}>'


class NotificationLog(Base):
    """通知日誌模型"""
    __tablename__ = 'notification_log'

    id = Column(Integer, primary_key=True, autoincrement=True)
    stock_code = Column(String(10), nullable=False, index=True, comment='股票代碼')
    notification_type = Column(String(20), nullable=False, comment='通知類型: price_alert, volume_alert')
    notification_message = Column(String(500), nullable=False, comment='通知訊息')
    sent_at = Column(DateTime, default=datetime.now, comment='發送時間')

    def __repr__(self):
        return f'<NotificationLog {self.stock_code} - {self.notification_type}>'

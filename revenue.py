# revenue.py - 營收資料服務 (F-005)
import logging
import re
import warnings
import requests
from requests.packages.urllib3.exceptions import InsecureRequestWarning
from datetime import datetime
from bs4 import BeautifulSoup

from database import get_session, StockWatchDAO, RevenueDataDAO
from notifier import notifier

# MOPS 憑證缺少 Subject Key Identifier，關閉 SSL 驗證警告
warnings.filterwarnings('ignore', category=InsecureRequestWarning)

logger = logging.getLogger(__name__)

MOPS_URL = "https://mopsov.twse.com.tw/mops/web/ajax_t05st10_ifrs"

HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/120.0.0.0 Safari/537.36'
    ),
    'Referer': 'https://mopsov.twse.com.tw/mops/web/t05st10_ifrs',
    'Content-Type': 'application/x-www-form-urlencoded',
}


def _ce_to_roc(year: int) -> int:
    """西元年轉民國年"""
    return year - 1911


def _parse_number(text: str):
    """清除千分位逗號後轉數字，失敗回傳 None"""
    try:
        return float(text.replace(',', '').strip())
    except (ValueError, AttributeError):
        return None


def fetch_revenue_for_stock(stock_code: str, year: int, month: int) -> dict | None:
    """
    從 MOPS 查詢指定股票的月營收資料
    year: 西元年, month: 月份
    回傳單一 dict 或 None
    """
    roc_year = _ce_to_roc(year)
    payload = {
        'encodeURIComponent': '1',
        'step': '1',
        'firstin': '1',
        'off': '1',
        'keyword4': '',
        'code1': '',
        'TYPEK': 'all',
        'isnew': 'false',
        'co_id': stock_code,
        'year': str(roc_year),
        'month': str(month).zfill(2),
    }

    try:
        response = requests.post(
            MOPS_URL,
            data=payload,
            headers=HEADERS,
            timeout=30,
            verify=False
        )
        response.raise_for_status()
        # MOPS 回傳 Big5 編碼
        html = response.content.decode('big5', errors='replace')
        return parse_revenue_table(html, stock_code, year, month)
    except requests.RequestException as e:
        logger.error("查詢 %s 營收失敗 (%d/%d): %s", stock_code, year, month, e)
        return None


def parse_revenue_table(html: str, stock_code: str, year: int, month: int) -> dict | None:
    """
    解析 MOPS 垂直 key-value 格式的 hasBorder 表格
    回傳單一營收 dict 或 None
    """
    try:
        soup = BeautifulSoup(html, 'lxml')
        table = soup.find('table', class_='hasBorder')
        if not table:
            logger.warning("股票 %s：未找到 hasBorder 表格", stock_code)
            return None

        rows = table.find_all('tr')
        if len(rows) < 5:
            logger.warning("股票 %s：表格列數不足 (%d 列)", stock_code, len(rows))
            return None

        def cell_value(row_idx: int) -> str:
            cells = rows[row_idx].find_all('td')
            return cells[0].get_text(strip=True) if cells else ''

        def int_val(row_idx: int):
            v = _parse_number(cell_value(row_idx))
            return int(v) if v is not None else None

        revenue = int_val(1)
        if revenue is None:
            logger.warning("股票 %s：無法解析當月營收數值", stock_code)
            return None

        return {
            'stock_code': stock_code,
            'year': year,
            'month': month,
            'revenue': revenue,
            'prev_year_revenue': int_val(2),
            'change_amount': int_val(3),
            'yoy': _parse_number(cell_value(4)),
            'ytd_revenue': int_val(5),
            'prev_ytd_revenue': int_val(6),
            'ytd_change_amount': int_val(7),
            'ytd_yoy': _parse_number(cell_value(8)),
        }

    except Exception as e:
        logger.error("解析 %s 營收 HTML 失敗: %s", stock_code, e)
        return None


class RevenueService:
    """營收資料服務"""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)

    def fetch_revenue(self, stock_code, year, month):
        """從 MOPS 取得指定股票的營收資料"""
        return fetch_revenue_for_stock(stock_code, year, month)

    def check_and_update_revenue(self):
        """檢查並更新所有監控股票的營收資料"""
        session = get_session()

        try:
            watch_dao = StockWatchDAO(session)
            stocks = watch_dao.get_all()
            if not stocks:
                logger.info("監控清單為空，跳過營收檢查")
                return

            now = datetime.now()
            # 月營收在次月 1-10 日公告，永遠取上個月作為最新公告月
            if now.month > 1:
                year, month = now.year, now.month - 1
            else:
                year, month = now.year - 1, 12

            for stock in stocks:
                try:
                    rec = self.fetch_revenue(stock.stock_code, year, month)
                    if not rec:
                        continue

                    year_month = f"{year}-{str(month).zfill(2)}"
                    revenue_dao = RevenueDataDAO(session)

                    # 檢查是否已有資料
                    existing = revenue_dao.get_latest(stock.stock_code)

                    if existing and existing.revenue == rec['revenue']:
                        continue

                    # 新增或更新營收資料
                    revenue_dao.add_or_update(
                        stock_code=stock.stock_code,
                        year_month=year_month,
                        revenue=rec.get('revenue'),
                        prev_year_revenue=rec.get('prev_year_revenue'),
                        change_amount=rec.get('change_amount'),
                        yoy=rec.get('yoy'),
                        ytd_revenue=rec.get('ytd_revenue'),
                        prev_ytd_revenue=rec.get('prev_ytd_revenue'),
                        ytd_change_amount=rec.get('ytd_change_amount'),
                        ytd_yoy=rec.get('ytd_yoy'),
                        note=rec.get('note')
                    )
                    session.commit()

                    # 發送通知
                    notifier.send_revenue_update(stock.stock_code, stock.stock_name, year_month, rec['revenue'])
                    logger.info(f"股票 {stock.stock_code} 營收已更新: {rec['revenue']}")

                except Exception as e:
                    logger.error(f"檢查股票 {stock.stock_code} 營收失敗: {e}")
                    continue

        except Exception as e:
            logger.error(f"營收檢查執行失敗: {e}")
            notifier.send_error_alert("營收檢查錯誤", str(e))
        finally:
            session.close()

    def get_revenue_history(self, stock_code):
        """取得股票營收歷史"""
        session = get_session()
        try:
            revenue_dao = RevenueDataDAO(session)
            records = revenue_dao.get_by_stock(stock_code)
            return [
                {
                    'stock_code': r.stock_code,
                    'year_month': r.year_month,
                    'revenue': r.revenue,
                    'updated_at': r.updated_at.isoformat() if r.updated_at else None
                }
                for r in records
            ]
        finally:
            session.close()


# 全域營收服務實例
revenue_service = RevenueService()

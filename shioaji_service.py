# shioaji_service.py - Shioaji API 整合服務
import logging
import time
from datetime import datetime

import shioaji as sj
from shioaji import TickVersion, BidAskVersion

from config import Config

logger = logging.getLogger(__name__)


class ShioajiService:
    """Shioaji API 服務"""

    def __init__(self):
        self.api = None
        self.connected = False
        self._contracts_cache = {}

    def login(self, api_key=None, secret_key=None):
        """
        登入 Shioaji API
        API 資訊從環境變數或參數取得
        """
        api_key = api_key or Config.SINOPAC_API_KEY
        secret_key = secret_key or Config.SINOPAC_SECRET_KEY

        if not api_key or not secret_key:
            logger.error("未設定 Shioaji API 憑證")
            return False, "未設定 API 憑證"

        try:
            self.api = sj.Shioaji(simulation=True)

            # 登入
            accounts = self.api.login(
                api_key=api_key,
                secret_key=secret_key
            )

            logger.info(f"Shioaji 登入成功: {accounts}")
            self.connected = True
            return True, accounts

        except Exception as e:
            logger.error(f"Shioaji 登入失敗: {e}")
            self.connected = False
            return False, str(e)

    def activate_ca(self, ca_path=None, ca_password=None):
        """
        啟用 CA 憑證 (下單必須)
        """
        if not self.api:
            return False, "未登入"

        try:
            # 如果沒有提供 CA 路徑，使用預設路徑
            if not ca_path:
                import os
                # 嘗試常見路徑
                possible_paths = [
                    os.path.expanduser("~/Sinopac.pfx"),
                    "C:/Sinopac/Sinopac.pfx",
                    "C:/Sinopac.pfx",
                ]
                for path in possible_paths:
                    if os.path.exists(path):
                        ca_path = path
                        break

            if not ca_path:
                return False, "未找到 CA 憑證檔案"

            self.api.activate_ca(
                ca_path=ca_path,
                ca_passwd=ca_password or ""
            )

            logger.info("CA 憑證啟用成功")
            return True, "CA 憑證啟用成功"

        except Exception as e:
            logger.error(f"CA 憑證啟用失敗: {e}")
            return False, str(e)

    def get_stock_contract(self, stock_code):
        """取得股票合約"""
        if not self.api:
            return None

        try:
            # 嘗試快取
            if stock_code in self._contracts_cache:
                return self._contracts_cache[stock_code]

            contract = self.api.Contracts.Stocks[stock_code]
            self._contracts_cache[stock_code] = contract
            return contract

        except Exception as e:
            logger.error(f"取得股票合約失敗 {stock_code}: {e}")
            return None

    def get_realtime_tick(self, stock_code):
        """
        取得即時 Tick 資料
        回傳: dict 含 price, volume, bid, ask 等
        """
        if not self.api:
            return None

        try:
            contract = self.get_stock_contract(stock_code)
            if not contract:
                return None

            # 取得快照資料
            snapshot = self.api.quote.subscribe(
                contract,
                quote_type=sj.constant.QuoteType.Tick
            )

            time.sleep(0.2)  # 等待資料

            # 取得最新報價
            if hasattr(contract, 'tick') and contract.tick:
                tick = contract.tick
                return {
                    'stock_code': stock_code,
                    'price': tick.price if hasattr(tick, 'price') else None,
                    'volume': tick.volume if hasattr(tick, 'volume') else None,
                    'bid_price': tick.bid_price if hasattr(tick, 'bid_price') else None,
                    'ask_price': tick.ask_price if hasattr(tick, 'ask_price') else None,
                    'timestamp': datetime.now().isoformat()
                }

            return None

        except Exception as e:
            logger.error(f"取得 Tick 資料失敗 {stock_code}: {e}")
            return None

    def get_realtime_bidask(self, stock_code):
        """
        取得即時 Bid/Ask 五檔資料
        """
        if not self.api:
            return None

        try:
            contract = self.get_stock_contract(stock_code)
            if not contract:
                return None

            snapshot = self.api.quote.subscribe(
                contract,
                quote_type=sj.constant.QuoteType.BidAsk
            )

            time.sleep(0.2)

            if hasattr(contract, 'bidask') and contract.bidask:
                ba = contract.bidask
                return {
                    'stock_code': stock_code,
                    'bid': {
                        'price': [ba.bid_price[i] if hasattr(ba, 'bid_price') else None for i in range(5)],
                        'volume': [ba.bid_volume[i] if hasattr(ba, 'bid_volume') else None for i in range(5)]
                    },
                    'ask': {
                        'price': [ba.ask_price[i] if hasattr(ba, 'ask_price') else None for i in range(5)],
                        'volume': [ba.ask_volume[i] if hasattr(ba, 'ask_volume') else None for i in range(5)]
                    },
                    'timestamp': datetime.now().isoformat()
                }

            return None

        except Exception as e:
            logger.error(f"取得 BidAsk 失敗 {stock_code}: {e}")
            return None

    def get_stock_info(self, stock_code):
        """
        取得股票基本資訊
        """
        if not self.api:
            return None

        try:
            contract = self.get_stock_contract(stock_code)
            if not contract:
                return None

            return {
                'code': contract.code,
                'name': contract.name,
                'category': contract.category if hasattr(contract, 'category') else None,
                'unit': contract.unit if hasattr(contract, 'unit') else None,
                'limit_up': contract.limit_up if hasattr(contract, 'limit_up') else None,
                'limit_down': contract.limit_down if hasattr(contract, 'limit_down') else None,
            }

        except Exception as e:
            logger.error(f"取得股票資訊失敗 {stock_code}: {e}")
            return None

    def subscribe_stocks(self, stock_codes, callback=None):
        """
        訂閱多支股票報價
        stock_codes: list of stock codes
        callback: 回調函數
        """
        if not self.api:
            return False

        try:
            contracts = []
            for code in stock_codes:
                contract = self.get_stock_contract(code)
                if contract:
                    contracts.append(contract)

            if not contracts:
                return False

            # 設定回調
            if callback:
                @self.api.quote.on_quote
                def on_quote(topic, quote):
                    callback(topic, quote)

            # 批量訂閱
            for contract in contracts:
                self.api.quote.subscribe(
                    contract,
                    quote_type=sj.constant.QuoteType.Tick
                )
                time.sleep(0.05)

            logger.info(f"已訂閱 {len(contracts)} 支股票")
            return True

        except Exception as e:
            logger.error(f"訂閱股票失敗: {e}")
            return False

    def unsubscribe_stocks(self, stock_codes):
        """取消訂閱"""
        if not self.api:
            return

        try:
            for code in stock_codes:
                contract = self.get_stock_contract(code)
                if contract:
                    self.api.quote.unsubscribe(
                        contract,
                        quote_type=sj.constant.QuoteType.Tick
                    )
        except Exception as e:
            logger.error(f"取消訂閱失敗: {e}")

    def logout(self):
        """登出"""
        if self.api:
            try:
                self.api.logout()
                self.connected = False
                logger.info("Shioaji 已登出")
            except Exception as e:
                logger.error(f"登出失敗: {e}")


# 全域服務實例
shioaji_service = ShioajiService()


# ============== 輔助函數 ==============

def login_shioaji():
    """登入 Shioaji 並啟用 CA"""
    # 登入
    success, result = shioaji_service.login()
    if not success:
        return success, result

    # 啟用 CA (下單必須)
    # success, result = shioaji_service.activate_ca()
    # 備註: CA 憑證需要個人設定

    return True, "登入成功"


def get_realtime_price(stock_code):
    """取得即時股價 (使用 Shioaji)"""
    if not shioaji_service.connected:
        # 自動登入
        success, _ = login_shioaji()
        if not success:
            return None

    return shioaji_service.get_realtime_tick(stock_code)

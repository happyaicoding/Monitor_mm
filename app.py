# app.py - Flask 主程式
import os
import sys
import logging
from flask import Flask, render_template, request, jsonify, flash, redirect, url_for
from datetime import datetime, date

# 設定日誌
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 匯入本機模組
from config import Config
from database import init_database, get_session, StockWatchDAO, RevenueDataDAO, NotificationLogDAO
from models import StockWatch
from notifier import notifier, TelegramNotifier
from monitor import monitor
from revenue import revenue_service

# 初始化 Flask 應用
app = Flask(__name__)
app.config.from_object(Config)

# 初始化資料庫
db_engine = init_database()


# ============== 頁面路由 ==============

@app.route('/')
def index():
    """首頁 - 監控設定頁面"""
    return render_template('index.html')


@app.route('/analysis')
def analysis_page():
    """分析頁面"""
    return render_template('index.html', active_tab='analysis')


# ============== 監控清單 API (F-001) ==============

@app.route('/api/watchlist', methods=['GET'])
def get_watchlist():
    """取得監控清單 API"""
    session = get_session()
    try:
        dao = StockWatchDAO(session)
        stocks = dao.get_all()
        return jsonify({
            'success': True,
            'data': [stock.to_dict() for stock in stocks]
        })
    except Exception as e:
        logger.error(f"取得監控清單失敗: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()


@app.route('/api/watchlist', methods=['POST'])
def add_watchlist():
    """新增監控股票 API"""
    data = request.get_json()

    # 驗證輸入
    if not data:
        return jsonify({'success': False, 'error': '無效的資料格式'}), 400

    stock_code = data.get('stock_code', '').strip()
    watch_price = data.get('watch_price')
    watch_condition = data.get('watch_condition', '').strip()

    # 輸入驗證
    if not stock_code:
        return jsonify({'success': False, 'error': '請輸入股票代碼'}), 400

    if not stock_code.isdigit():
        return jsonify({'success': False, 'error': '股票代碼必須是數字'}), 400

    if len(stock_code) != 4:
        return jsonify({'success': False, 'error': '股票代碼必須是4位數'}), 400

    if not watch_price or float(watch_price) <= 0:
        return jsonify({'success': False, 'error': '請輸入有效的監控價位'}), 400

    if watch_condition not in ['大於', '小於']:
        return jsonify({'success': False, 'error': '監控條件必須是大於或小於'}), 400

    session = get_session()
    try:
        dao = StockWatchDAO(session)

        # 嘗試取得股票名稱
        stock_name = data.get('stock_name')
        if not stock_name:
            try:
                import twstock
                stock_name = twstock.codes[stock_code].name if stock_code in twstock.codes else None
            except Exception:
                stock_name = None

        stock = dao.add_or_update(
            stock_code=stock_code,
            watch_price=float(watch_price),
            watch_condition=watch_condition,
            stock_name=stock_name
        )
        session.commit()

        # 新增時自動抓取營收資料
        try:
            now = datetime.now()
            if now.month > 1:
                year, month = now.year, now.month - 1
            else:
                year, month = now.year - 1, 12

            rec = revenue_service.fetch_revenue(stock_code, year, month)
            if rec:
                revenue_dao = RevenueDataDAO(session)
                year_month = f"{year}-{str(month).zfill(2)}"
                revenue_dao.add_or_update(
                    stock_code=stock_code,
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
                logger.info(f"股票 {stock_code} 營收已抓取: {rec['revenue']}")
        except Exception as e:
            logger.error(f"抓取股票 {stock_code} 營收失敗: {e}")

        logger.info(f"新增監控股票: {stock_code}")
        return jsonify({
            'success': True,
            'message': f'股票 {stock_code} 已新增至監控清單',
            'data': stock.to_dict()
        })
    except Exception as e:
        session.rollback()
        logger.error(f"新增監控股票失敗: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()


@app.route('/api/watchlist/<stock_code>', methods=['DELETE'])
def delete_watchlist(stock_code):
    """刪除監控股票 API"""
    session = get_session()
    try:
        dao = StockWatchDAO(session)
        success = dao.delete(stock_code)

        # 同時刪除營收資料
        if success:
            revenue_dao = RevenueDataDAO(session)
            revenue_dao.delete_by_stock(stock_code)

        session.commit()
        if success:
            logger.info(f"刪除監控股票: {stock_code}")
            return jsonify({'success': True, 'message': f'股票 {stock_code} 已刪除'})
        else:
            return jsonify({'success': False, 'error': '找不到該股票'}), 404
    except Exception as e:
        session.rollback()
        logger.error(f"刪除監控股票失敗: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()


@app.route('/api/watchlist/<stock_code>', methods=['PUT'])
def update_watchlist(stock_code):
    """更新監控股票 API"""
    data = request.get_json()

    if not data:
        return jsonify({'success': False, 'error': '無效的資料格式'}), 400

    session = get_session()
    try:
        dao = StockWatchDAO(session)
        stock = dao.get_by_stock_code(stock_code)

        if not stock:
            return jsonify({'success': False, 'error': '找不到該股票'}), 404

        # 更新欄位
        if 'watch_price' in data:
            try:
                stock.watch_price = float(data['watch_price'])
            except (ValueError, TypeError):
                return jsonify({'success': False, 'error': '無效的監控價位'}), 400

        if 'watch_condition' in data:
            if data['watch_condition'] not in ['大於', '小於']:
                return jsonify({'success': False, 'error': '監控條件必須是大於或小於'}), 400
            stock.watch_condition = data['watch_condition']

        if 'stock_name' in data:
            stock.stock_name = data['stock_name']

        session.commit()
        logger.info(f"更新監控股票: {stock_code}")
        return jsonify({
            'success': True,
            'message': f'股票 {stock_code} 已更新',
            'data': stock.to_dict()
        })
    except Exception as e:
        session.rollback()
        logger.error(f"更新監控股票失敗: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()


# ============== 即時股價 API (F-001) ==============

@app.route('/api/price/<stock_code>', methods=['GET'])
def get_realtime_price(stock_code):
    """取得即時股價"""
    try:
        import twstock

        stock = twstock.Stock(stock_code)
        price = stock.price[-1] if stock.price else None
        volume = stock.transaction[-1] if hasattr(stock, 'transaction') and stock.transaction else None

        return jsonify({
            'success': True,
            'data': {
                'stock_code': stock_code,
                'price': price,
                'volume': volume
            }
        })
    except Exception as e:
        logger.error(f"取得股價失敗: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


# ============== 分析功能 API (F-003) ==============

@app.route('/api/analyze/<stock_code>', methods=['GET'])
def analyze_stock(stock_code):
    """分析指定股票"""
    try:
        import twstock

        # 取得股票資料
        stock = twstock.Stock(stock_code)
        price_data = stock.price

        if not price_data:
            return jsonify({'success': False, 'error': '無法取得股價資料'}), 500

        current_price = price_data[-1]

        # 計算 MA5, MA20
        ma5 = round(sum(price_data[-5:]) / 5, 2) if len(price_data) >= 5 else None
        ma20 = round(sum(price_data[-20:]) / 20, 2) if len(price_data) >= 20 else None

        # BestFourPoint 分析
        bfp = twstock.BestFourPoint(stock)
        bfp_result = bfp.best_four_point()

        # 趨勢分析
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

        # MA 比較
        ma5_trend = '高於5日均價' if current_price > ma5 else '低於5日均價' if ma5 else '無法計算'
        ma20_trend = '高於20日均價' if current_price > ma20 else '低於20日均價' if ma20 else '無法計算'

        # 取得股票名稱
        stock_name = None
        try:
            stock_name = twstock.codes[stock_code].name if stock_code in twstock.codes else None
        except Exception:
            pass

        return jsonify({
            'success': True,
            'data': {
                'stock_code': stock_code,
                'stock_name': stock_name,
                'current_price': current_price,
                'ma5': ma5,
                'ma20': ma20,
                'ma5_trend': ma5_trend,
                'ma20_trend': ma20_trend,
                'best_four_point': str(bfp_result) if bfp_result else '無買賣訊號',
                'today_trend': today_trend
            }
        })
    except Exception as e:
        logger.error(f"分析股票 {stock_code} 失敗: {e}")
        return jsonify({'success': False, 'error': f'分析失敗: {str(e)}'}), 500


@app.route('/api/analyze/all', methods=['POST'])
def analyze_all_stocks():
    """分析所有監控股票"""
    session = get_session()
    try:
        dao = StockWatchDAO(session)
        stocks = dao.get_all()

        if not stocks:
            return jsonify({'success': False, 'error': '監控清單為空'}), 400

        results = []
        for stock in stocks:
            try:
                import twstock
                stock_data = twstock.Stock(stock.stock_code)
                price_data = stock_data.price

                if not price_data:
                    continue

                current_price = price_data[-1]
                ma5 = round(sum(price_data[-5:]) / 5, 2) if len(price_data) >= 5 else None
                ma20 = round(sum(price_data[-20:]) / 20, 2) if len(price_data) >= 20 else None

                bfp = twstock.BestFourPoint(stock_data)
                bfp_result = bfp.best_four_point()

                # 趨勢
                high_prices = stock_data.high
                low_prices = stock_data.low
                today_trend = '盤整'
                if len(high_prices) >= 2 and len(low_prices) >= 2:
                    if high_prices[-1] > high_prices[-2] and low_prices[-1] > low_prices[-2]:
                        today_trend = '日出趨勢'
                    elif high_prices[-1] < high_prices[-2] and low_prices[-1] < low_prices[-2]:
                        today_trend = '日落趨勢'

                result = {
                    'stock_code': stock.stock_code,
                    'stock_name': stock.stock_name,
                    'current_price': current_price,
                    'ma5': ma5,
                    'ma20': ma20,
                    'ma5_trend': '高於5日均價' if current_price > ma5 else '低於5日均價' if ma5 else '無法計算',
                    'ma20_trend': '高於20日均價' if current_price > ma20 else '低於20日均價' if ma20 else '無法計算',
                    'best_four_point': str(bfp_result) if bfp_result else '無買賣訊號',
                    'today_trend': today_trend
                }

                # 更新資料庫
                dao.update_technical_info(
                    stock.stock_code,
                    ma5=ma5,
                    ma20=ma20,
                    best_four_point=result['best_four_point']
                )

                results.append(result)

                # 發送 Telegram 通知
                notifier.send_analysis_report(stock.stock_code, result)

            except Exception as e:
                logger.error(f"分析股票 {stock.stock_code} 失敗: {e}")
                continue

        session.commit()
        return jsonify({
            'success': True,
            'message': f'已完成 {len(results)} 支股票的分析',
            'data': results
        })

    except Exception as e:
        session.rollback()
        logger.error(f"批量分析失敗: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()


# ============== 營收資料 API (F-005) ==============

@app.route('/api/revenue', methods=['GET'])
def get_all_revenue():
    """取得所有營收資料"""
    session = get_session()
    try:
        revenue_dao = RevenueDataDAO(session)
        watch_dao = StockWatchDAO(session)
        watch_list = watch_dao.get_all()

        # 只取得監控清單中股票的營收
        watch_codes = {w.stock_code for w in watch_list}
        stock_names = {w.stock_code: w.stock_name for w in watch_list}

        records = [r for r in revenue_dao.get_all() if r.stock_code in watch_codes]

        return jsonify({
            'success': True,
            'data': [
                {
                    'stock_code': r.stock_code,
                    'stock_name': stock_names.get(r.stock_code),
                    'year_month': r.year_month,
                    'revenue': r.revenue,
                    'prev_year_revenue': r.prev_year_revenue,
                    'change_amount': r.change_amount,
                    'yoy': r.yoy,
                    'ytd_revenue': r.ytd_revenue,
                    'prev_ytd_revenue': r.prev_ytd_revenue,
                    'ytd_change_amount': r.ytd_change_amount,
                    'ytd_yoy': r.ytd_yoy,
                    'note': r.note,
                    'updated_at': r.updated_at.isoformat() if r.updated_at else None
                }
                for r in records
            ]
        })
    except Exception as e:
        logger.error(f"取得營收資料失敗: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()


@app.route('/api/revenue/<stock_code>', methods=['GET'])
def get_revenue(stock_code):
    """取得股票營收資料"""
    session = get_session()
    try:
        revenue_dao = RevenueDataDAO(session)
        records = revenue_dao.get_by_stock(stock_code)

        # 取得股票名稱
        watch_dao = StockWatchDAO(session)
        watch_item = watch_dao.get_by_stock_code(stock_code)
        stock_name = watch_item.stock_name if watch_item else None

        return jsonify({
            'success': True,
            'data': [
                {
                    'stock_code': r.stock_code,
                    'stock_name': stock_name,
                    'year_month': r.year_month,
                    'revenue': r.revenue,
                    'prev_year_revenue': r.prev_year_revenue,
                    'change_amount': r.change_amount,
                    'yoy': r.yoy,
                    'ytd_revenue': r.ytd_revenue,
                    'prev_ytd_revenue': r.prev_ytd_revenue,
                    'ytd_change_amount': r.ytd_change_amount,
                    'ytd_yoy': r.ytd_yoy,
                    'note': r.note,
                    'updated_at': r.updated_at.isoformat() if r.updated_at else None
                }
                for r in records
            ]
        })
    except Exception as e:
        logger.error(f"取得營收資料失敗: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()


@app.route('/api/revenue/check', methods=['POST'])
def check_revenue():
    """手動觸發營收檢查"""
    try:
        revenue_service.check_and_update_revenue()
        return jsonify({
            'success': True,
            'message': '營收檢查完成'
        })
    except Exception as e:
        logger.error(f"營收檢查失敗: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/monitor/check', methods=['POST'])
def trigger_monitor_check():
    """手動觸發價格/成交量監控檢查"""
    try:
        monitor.check_price_and_volume()
        return jsonify({
            'success': True,
            'message': '監控檢查已觸發'
        })
    except Exception as e:
        logger.error(f"監控檢查失敗: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


# ============== 系統狀態 API ==============

@app.route('/api/status', methods=['GET'])
def get_status():
    """取得系統狀態"""
    return jsonify({
        'success': True,
        'data': {
            'monitor_running': monitor.is_running,
            'sinopac_configured': bool(Config.SINOPAC_API_KEY and Config.SINOPAC_SECRET_KEY),
            'telegram_configured': bool(Config.TELEGRAM_BOT_TOKEN and Config.TELEGRAM_CHAT_ID),
            'current_time': datetime.now().isoformat()
        }
    })


@app.route('/api/monitor/start', methods=['POST'])
def start_monitor():
    """啟動監控服務"""
    try:
        if not monitor.is_running:
            monitor.start()
        return jsonify({
            'success': True,
            'message': '監控服務已啟動'
        })
    except Exception as e:
        logger.error(f"啟動監控服務失敗: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/monitor/stop', methods=['POST'])
def stop_monitor():
    """停止監控服務"""
    try:
        monitor.stop()
        return jsonify({
            'success': True,
            'message': '監控服務已停止'
        })
    except Exception as e:
        logger.error(f"停止監控服務失敗: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


# ============== 錯誤處理 (F-006) ==============

@app.errorhandler(404)
def not_found(e):
    return jsonify({'success': False, 'error': '找不到頁面'}), 404


@app.errorhandler(500)
def server_error(e):
    logger.error(f"伺服器錯誤: {e}")
    return jsonify({'success': False, 'error': '伺服器錯誤'}), 500


@app.errorhandler(Exception)
def handle_exception(e):
    logger.error(f"未處理的異常: {e}")
    return jsonify({'success': False, 'error': str(e)}), 500


# ============== 主程式進入點 ==============

if __name__ == '__main__':
    print("=" * 50)
    print("個股營收與股價監控程式")
    print("=" * 50)

    # 檢查環境變數
    if not Config.SINOPAC_API_KEY or not Config.SINOPAC_SECRET_KEY:
        print("警告: 未設定永豐 API 環境變數 (SINOPAC_API_KEY, SINOPAC_SECRET_KEY)")

    if not Config.TELEGRAM_BOT_TOKEN or not Config.TELEGRAM_CHAT_ID:
        print("警告: 未設定 Telegram 環境變數 (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID)")

    # 啟動監控服務 (背景執行)
    print("啟動監控服務...")
    monitor.start()

    # 啟動 Flask 應用
    print("啟動 Flask 應用...")
    app.run(debug=True, host='0.0.0.0', port=5001)

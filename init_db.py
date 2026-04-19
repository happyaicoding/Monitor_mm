"""
資料庫初始化腳本
首次部署時執行此腳本建立資料庫
"""
from database import init_database

if __name__ == '__main__':
    print("初始化資料庫...")
    engine = init_database()
    print("資料庫初始化完成！")
    print(f"資料庫位置: {engine.url.database}")

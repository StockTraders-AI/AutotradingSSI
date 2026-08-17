# crawler_service.py
import logging
import httpx
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from config import PENDING_5000_URL

logger = logging.getLogger(__name__)

# ====== FETCH PENDING FROM 5000 ======
async def fetch_pending_from_5000(min_smdt=70, need_streak=3):
    """
    Gọi API :5000 để lấy danh sách mã đủ điều kiện (SMDT>=min_smdt và streak>=need_streak).
    Chuẩn hoá về [{ticker, type, close, strength}] để dùng khi tính khối lượng & đặt lệnh.
    """
    payload = {
        "min_smdt": min_smdt,
        "streak": need_streak,
        "ignore_api": True,       # nếu 5000 hỗ trợ, giữ nguyên như bạn đang dùng
        "whitelist_only": True    # nếu có whitelist
    }
    async with httpx.AsyncClient(timeout=10) as cx:
        r = await cx.post(PENDING_5000_URL, json=payload)
        r.raise_for_status()
        data = r.json() or {}

    symbols = []
    for it in data.get("pending", []):
        ticker = (it.get("ticker") or it.get("symbol") or "").upper().strip()
        if not ticker:
            continue

        close_val = float(it.get("close") or it.get("price") or 0.0)
        strength_val = float(it.get("strength") or 0.0)

        symbols.append({
            "ticker": ticker,
            "type": it.get("type") or "HSX",
            "close": close_val,         # giá kVND/cp
            "strength": strength_val,   # ✅ GIỮ LẠI ĐIỂM SỨC MẠNH
        })

    return symbols

# ====== CRAWL STOCK DATA (Selenium) ======
async def crawl_stock_data():
    global stock_data, last_update_time
    
    # Cấu hình cho chế độ headless (không mở trình duyệt) và các tùy chọn khác
    chrome_options = Options()
    chrome_options.add_argument("--headless")  # Chạy chế độ không giao diện
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    
    # Đường dẫn đến ChromeDriver (tải từ bước trước)
    service = Service(executable_path="E:\\chromedriver-win64\\chromedriver.exe")  # Thay bằng đường dẫn thực tế đến ChromeDriver

    # Khởi tạo trình duyệt Google Chrome
    driver = webdriver.Chrome(service=service, options=chrome_options)

    try:
        exchanges = ['HSX', 'HNX', 'UPCOM']
        new_stock_data = {}
        
        for exchange in exchanges:
            url = f'https://quotes.vcbs.com.vn/a/exchange.html?symbol={exchange}'
            driver.get(url)
            
            # Thực thi các lệnh JavaScript để thiết lập localStorage
            driver.execute_script("localStorage.setItem('HSX.ls_showOpen', '1');")
            driver.execute_script("localStorage.setItem('HNX.ls_showOpen', '1');")
            driver.execute_script("localStorage.setItem('UPCOM.ls_showOpen', '1');")
            
            driver.refresh()  # Làm mới trang sau khi thiết lập localStorage
            
            # Chờ bảng dữ liệu xuất hiện
            wait = WebDriverWait(driver, 5)
            table = wait.until(EC.presence_of_element_located((By.ID, "tblScroll1")))
            
            rows = table.find_elements(By.TAG_NAME, "tr")
            for row in rows:
                cells = row.find_elements(By.TAG_NAME, "td")
                if len(cells) >= 24:
                    symbol = cells[3].text
                    new_stock_data[symbol] = {
                        "Exchange": exchange,
                        "Symbol": symbol,
                        "OpenPrice": cells[20].text,
                        "LastPrice": cells[10].text,
                        "HighPrice": cells[21].text,
                        "LowPrice": cells[22].text
                    }
        
        # Cập nhật dữ liệu chứng khoán toàn cầu và thời gian cập nhật cuối cùng
        stock_data = new_stock_data
        last_update_time = datetime.now()
    
    except Exception as e:
        print(f"Có lỗi xảy ra khi crawl dữ liệu: {str(e)}")
    
    finally:
        driver.quit()  # Đảm bảo trình duyệt được đóng ngay cả khi xảy ra lỗi

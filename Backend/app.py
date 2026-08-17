# ===== Standard library =====
import os, json, httpx, random, logging, asyncio, uvicorn
from datetime import datetime, timedelta

# ===== Third-party =====
import pandas as pd
from fastapi import FastAPI, Depends, HTTPException, Query, Request, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.security import OAuth2PasswordBearer
from fastapi.staticfiles import StaticFiles
from fastapi_utils.tasks import repeat_every
from unidecode import unidecode

# ===== Internal modules =====
from account_service import update_account_detail
from auth_manager import create_token, verify_token, get_access_token
from autotrade_loop import _t_plus_1, _t_plus_2, _t_plus_3, _pick_ssi_identity, _map_market, _parse_new_order_resp, _positions_due_today, get_two_fa_type
from crawler_service import fetch_pending_from_5000, crawl_stock_data
from dnse_service import login_dnse, verify_smart_otp, get_account_info, get_account_balance, get_sub_accounts, get_loan_packages, send_trading_order, get_dnse_account_info
from fc_trading_client import FCTradingClient
from fcdata_service import get_last_price, get_average_price, hose_tick_round
from helpers import _now_vn, _today_vn, _today_str_vn, _map_market_ssi
from models import LoginRequest, OtpVerification, DNSETradeOrder, SSITradeOrder, SSIAccessTokenRequest, AutoTradeToggle
from positions_manager import add_position, mark_sold_fifo, load_positions
from ssi_service import get_ssi_account_info, get_ssi_client
from state_manager import STATE, sell_mark, account_configs, _is_trading_day
from stocktraders_service import get_stock_wave_real, get_stock_wave_history, get_noti_branch, get_industry_wave, get_trading_signals
from rsa_utils import cancel_pending_orders
from data.repos import get_credentials_by_user

from state_manager import *
from config import *
try:
    from data.models_db import init_schemas
    from data.repos import upsert_user, upsert_credentials, upsert_state, set_autotrade_enabled
except Exception:
    # giai đoạn đầu nếu chưa có data/* thì vẫn cho app chạy
    init_schemas = None

# Thiết lập logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Khởi tạo client toàn cục
client = None

# Thêm biến global để lưu trữ dữ liệu chứng khoán
stock_data = {}
last_update_time = None

app = FastAPI()
stock_info_data = None
stock_info_data2 = None

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve frontend static files
@app.get("/")
async def read_index():
    return FileResponse(os.path.join(BASE_DIR, "index.html"))

@app.get("/fcdata")
async def goto_fcdata():
    return RedirectResponse(url=f"{FCDATA_UI_URL}/", status_code=307)

# Routes
@app.post("/api/login")
async def login(login_request: LoginRequest):
    logger.info(f"Login attempt for user: {login_request.username}")
    try:
        # Thực hiện xác thực username và password
        # Nếu xác thực thành công, tạo token
        access_token = create_token({"username": login_request.username, "platform": "DNSE"})
        
        # Lưu thông tin vào account_configs
        account_configs[login_request.username] = {
            "access_token": access_token,
            "password": login_request.password,
            "platform": "DNSE"
        }
        
        logger.info(f"Login successful for user: {login_request.username}")
        return {"access_token": access_token, "token_type": "bearer"}
    except httpx.HTTPStatusError as e:
        logger.error(f"HTTP error during login for user {login_request.username}: {str(e)}")
        raise HTTPException(status_code=e.response.status_code, detail=f"Login failed: {str(e)}")
    except Exception as e:
        logger.error(f"Unexpected error during login for user {login_request.username}: {str(e)}")
        raise HTTPException(status_code=500, detail="An unexpected error occurred during login")

@app.post("/api/verify-otp")
async def verify_otp(verification: OtpVerification):
    try:
        user_config = account_configs.get(verification.username)
        if not user_config:
            raise HTTPException(status_code=404, detail="Login information not found")

        dnse_access_token = await login_dnse(verification.username, user_config['password'])

        trading_token = await verify_smart_otp(dnse_access_token, verification.smart_otp)

        access_token = create_token({"username": verification.username})

        account_info = await get_account_info(dnse_access_token)
        sub_accounts = await get_sub_accounts(dnse_access_token)
        
        if sub_accounts:
            try:
                account_balance = await get_account_balance(dnse_access_token, sub_accounts[0]["id"])


            except HTTPException as e:
                print(f"Error fetching account balance: {e.detail}")
                account_balance = {}  # Use an empty object if unable to get balance information
            loan_packages = await get_loan_packages(dnse_access_token, sub_accounts[0]["id"])
        else:
            account_balance = {}
            loan_packages = []

        account_configs[verification.username].update({
            "dnse_access_token": dnse_access_token,
            "trading_token": trading_token,
            "account_info": account_info,
            "account_balance": account_balance,
            "sub_accounts": sub_accounts,
            "loan_packages": loan_packages,
            "platform": "DNSE"
        })

        response_data = {
            "access_token": access_token,
            "trading_token": trading_token,
            "username": verification.username,
            "account_balance": account_balance.get("totalEquity", 0),
            "sub_accounts": sub_accounts,
            "loan_packages": loan_packages
        }
        return response_data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error verifying OTP: {str(e)}")

@app.get("/api/signals")
async def get_signals():
    signals = await get_trading_signals()
    signals.sort(key=lambda x: datetime.strptime(x.datetime, "%Y-%m-%d %H:%M:%S.%f"), reverse=True)
    update_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return {"signals": [signal.dict() for signal in signals], "update_time": update_time}

@app.get("/api/ssi-cash-balance")
async def ssi_cash_balance(
    authorization: str = Header(None),
    client: FCTradingClient = Depends(get_ssi_client)
):
    # --- Bắt đầu phần thêm mới ---
    from user_context import get_current_user_id
    user_id = get_current_user_id(authorization)

    account = getattr(client, "_account", None)
    if not account:
        raise HTTPException(status_code=404, detail="Không tìm thấy số tài khoản")

    if str(account) != str(user_id):
        raise HTTPException(status_code=403, detail="Token/account không khớp")
    # --- Kết thúc phần thêm mới ---

    rs = await client.get_stock_account_balance(client._account)
    d = rs.get("data") or {}
    available_cash = float(d.get("availableCash") or 0.0)
    total_cash     = float(d.get("totalCash") or 0.0)
    cash_bal       = float(d.get("cashBal") or 0.0)
    buying_power   = float(d.get("purchasingPower") or 0.0)
    receiving      = float(d.get("receivingAmount") or 0.0)
    secure         = float(d.get("secureAmount") or 0.0)

    cash_available = 0.0
    if buying_power > 0:
        cash_available = buying_power
    elif cash_bal > 0:
        cash_available = cash_bal
    elif total_cash > 0:
        cash_available = total_cash
    else:
        cash_available = available_cash

    USE_RECEIVABLES = True
    if USE_RECEIVABLES:
        cash_available += receiving
        cash_available -= secure

    SAFETY_BUFFER_VND = 5000.0
    cash_available = max(0.0, cash_available - SAFETY_BUFFER_VND)

    return {
        "availableCash": cash_available,
        "raw": d  # tiện debug để so sánh các field
    }

@app.post("/api/trade")
async def trade(order: DNSETradeOrder, token: str = Depends(get_access_token)):
    # --- Xác thực token ---
    payload = verify_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid token")

    username = payload.get("username")
    user_config = account_configs.get(username)
    if not user_config:
        raise HTTPException(status_code=404, detail="Account configuration not found")

    dnse_access_token = user_config.get('dnse_access_token')
    trading_token = user_config.get('trading_token')
    if not dnse_access_token or not trading_token:
        raise HTTPException(status_code=401, detail="Missing DNSE tokens, please log in again")

    try:
        # --- Gửi lệnh đến DNSE ---
        result = await send_trading_order(
            dnse_access_token,
            trading_token,
            order
        )

        # --- ✅ Cập nhật vị thế ngay khi lệnh thành công ---
        try:
            if result and isinstance(result, dict) and "orderId" in result:
                symbol = order.symbol.upper()
                qty = int(order.quantity)
                market = order.accountNo[:3] if order.accountNo else "HSX"
                today = datetime.now().strftime("%Y-%m-%d")

                if order.side.upper() == "B":  # MUA
                    add_position(symbol, qty, market, today)
                    logging.info(f"[TRADE] ✅ Added position {symbol}, qty={qty}")
                elif order.side.upper() == "S":  # BÁN
                    mark_sold_fifo(symbol, qty)
                    logging.info(f"[TRADE] ✅ Decreased position {symbol}, qty={qty}")
        except Exception as e:
            logging.error(f"[POS-UPDATE] ❌ Error updating positions: {e}")

        return result

    except HTTPException as e:
        raise e
    except Exception as e:
        logging.error(f"[TRADE] ❌ Exception during trade: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"An error occurred while placing the order: {str(e)}"
        )

@app.get("/api/trade-history")
async def get_trade_history(request: Request):
    token = request.headers.get('Authorization')
    if not token:
        raise HTTPException(status_code=401, detail="Missing authentication token")
    
    token = token.split()[1]  # Remove 'Bearer ' prefix
    payload = verify_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid token")
    
    username = payload.get("username")
    user_config = account_configs.get(username)
    if not user_config:
        raise HTTPException(status_code=404, detail="User configuration not found")
    
    dnse_access_token = user_config.get('dnse_access_token')
    if not dnse_access_token:
        raise HTTPException(status_code=401, detail="DNSE access token not found, please log in again")

    sub_account = user_config.get('sub_accounts', [{}])[0].get('id')
    if not sub_account:
        raise HTTPException(status_code=404, detail="Sub-account not found")

    try:
        # Lấy lịch sử giao dịch trong 1 tháng
        end_date = datetime.now()
        start_date = end_date - timedelta(days=30)
        
        orders_url = f"{DNSE_BASE_URL}/dnse-order-service/v2/orders?accountNo={sub_account}&startDate={start_date.strftime('%d/%m/%Y')}&endDate={end_date.strftime('%d/%m/%Y')}"
        headers = {
            "Authorization": f"Bearer {dnse_access_token}",
            "Content-Type": "application/json"
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.get(orders_url, headers=headers)
            response.raise_for_status()
            orders_data = response.json()

        # Add update time
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return {
            "orders": orders_data.get('orders', []),
            "updateTime": current_time
        }

    except httpx.HTTPStatusError as e:
        error_detail = f"Error from DNSE API: {e.response.status_code} - {e.response.text}"
        raise HTTPException(status_code=e.response.status_code, detail=error_detail)
    except Exception as e:
        error_detail = f"An unexpected error occurred while fetching trade history: {str(e)}"
        raise HTTPException(status_code=500, detail=error_detail)

@app.post("/api/check-token")
async def check_token(token: dict):
    access_token = token.get("access_token")
    if not access_token:
        return {"valid": False, "message": "No token provided"}
    
    payload = verify_token(access_token)
    if payload:
        return {"valid": True, "username": payload.get("username"), "platform": payload.get("platform")}  # Thêm platform
    else:
        return {"valid": False, "message": "Invalid or expired token"}

@app.get("/api/account-info")
async def get_account_info_route(request: Request):
    token = request.headers.get('Authorization')
    if not token:
        raise HTTPException(status_code=401, detail="Missing token")
    
    token = token.split()[1]  # Remove 'Bearer ' prefix
    payload = verify_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid token")
    
    username = payload.get("username")
    
    user_config = account_configs.get(username)
    if not user_config:
        raise HTTPException(status_code=404, detail="User not found")
    
    platform = user_config.get('platform')

    try:
        if platform == 'DNSE':
            return await get_dnse_account_info(user_config)
        elif platform == 'SSI':
            return await get_ssi_account_info(user_config)
        else:
            raise HTTPException(status_code=400, detail="Invalid platform")
    except Exception as e:
        logging.error(f"Error in get_account_info_route: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error getting account information: {str(e)}")

# SSI specific routes
@app.post("/api/ssi-access-token")
async def ssi_access_token(request: SSIAccessTokenRequest):
    try:
        client = FCTradingClient(
            SSI_URL,
            request.consumerID,
            request.consumerSecret,
            get_two_fa_type(request.twoFactorType)
        )
        response = await client.get_access_token(request.code)

        logging.info(f"SSI access_token response: {response}")

        if not client.access_token:
            raise Exception("Không lấy được access_token")

        # Tạo JWT token bao gồm thông tin cần thiết
        token_payload = {
            "username": request.consumerID,
            "consumerID": request.consumerID,
            "consumerSecret": request.consumerSecret,
            "twoFactorType": request.twoFactorType,
            "ssi_access_token": client.access_token,
            "account": request.account,
            "platform": "SSI"
        }
        
        logging.info(f"token_payload: {token_payload}")
        
        jwt_token = create_token(token_payload)

        # Lưu thông tin vào account_configs
        account_configs[request.consumerID] = {
            "consumerID": request.consumerID,
            "consumerSecret": request.consumerSecret,
            "twoFactorType": request.twoFactorType,
            "ssi_access_token": client.access_token,
            "account": request.account,
            "platform": "SSI"
        }

        logging.info(f"access_token: {jwt_token}")

        # ==============================
        # 🟩 [MULTI-USER] GHI VÀO DATABASE
        # ==============================
        try:
            from data.repos import upsert_user, upsert_credentials, upsert_state
            from data.models_db import init_schemas

            # Đảm bảo DB schema tồn tại
            init_schemas()

            # Ghi thông tin user, credentials, và autotrade state
            upsert_user(user_id=request.account, role="user")
            logging.warning(f"[LOGIN] token nhận được từ SSI: {client.access_token}")
            logging.warning(f"[LOGIN] consumer_id={request.consumerID}, secret_ref={request.consumerSecret}")

            upsert_credentials(
                user_id=request.account,
                consumer_id=request.consumerID,
                two_factor_type=request.twoFactorType,
                secret_ref=request.consumerSecret,
                ssi_access_token=client.access_token
            )
            upsert_state(user_id=request.account, enabled=0)

            logging.info(f"[DB] Upsert user/credentials/state OK for {request.account}")
        except Exception as db_e:
            logging.warning(f"[DB] Upsert failed (non-blocking): {db_e}")
        # ==============================

        return {"access_token": jwt_token}
    except Exception as e:
        logging.error(f"Lỗi trong ssi_access_token: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/ssi-account-info")
async def ssi_account_info(request: Request):
    token = request.headers.get('Authorization')
    if not token:
        raise HTTPException(status_code=401, detail="Thiếu token")
    
    token = token.split()[1]  # Loại bỏ tiền tố 'Bearer '
    payload = verify_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Token không hợp lệ")
    
    username = payload.get("username")
    user_config = account_configs.get(username)
    if not user_config:
        raise HTTPException(status_code=404, detail="Không tìm thấy người dùng")
    
    try:
        account_info = await get_ssi_account_info(user_config)

        logging.info(f"Thông tin tài khoản SSI: {account_info}")

        return account_info
    except Exception as e:
        logging.error(f"Lỗi trong ssi_account_info: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Lỗi khi lấy thông tin tài khoản SSI: {str(e)}")

@app.get("/api/ssi-order-history")
async def ssi_order_history(
    authorization: str = Header(None),
    client: FCTradingClient = Depends(get_ssi_client)
):
    # --- Bắt đầu phần thêm mới ---
    from user_context import get_current_user_id
    user_id = get_current_user_id(authorization)

    account = getattr(client, "_account", None)
    if not account:
        raise HTTPException(status_code=404, detail="Không tìm thấy số tài khoản")

    if str(account) != str(user_id):
        raise HTTPException(status_code=403, detail="Token/account không khớp")
    # --- Kết thúc phần thêm mới ---

    end_date = datetime.now()
    start_date = end_date - timedelta(days=6)

    rs = await client.get_order_history(
        account,
        start_date.strftime("%d/%m/%Y"),
        end_date.strftime("%d/%m/%Y"),
    )

    data_section = (rs or {}).get("data") or {}
    raw_orders = data_section.get("orderHistories", []) if isinstance(data_section, dict) else []

    def parse_order_date(order_id: str):
        """Chuyển orderID (YYMMDDxxxxxx) → dd/mm/yyyy"""
        try:
            if not order_id or len(order_id) < 6:
                return "—"
            y, m, d = order_id[0:2], order_id[2:4], order_id[4:6]
            return f"{d}/{m}/20{y}"
        except Exception:
            return "—"

    def format_order_history(raw):
        formatted = []
        for o in raw:
            try:
                date = parse_order_date(o.get("orderID", ""))
                side = "Mua" if o.get("buySell") == "B" else "Bán"

                avg_price = o.get("avgPrice") or 0
                fallback_price = o.get("price") or 0
                price_val = avg_price if avg_price > 0 else fallback_price

                status_map = {
                    "FF": "Khớp toàn bộ",
                    "PF": "Khớp một phần",
                    "RJ": "Từ chối",
                    "CN": "Hủy lệnh",
                    "OP": "Chờ khớp"
                }
                status = status_map.get(o.get("orderStatus"), o.get("orderStatus", "—"))

                formatted.append({
                    "instrumentID": o.get("instrumentID"),
                    "buySell": o.get("buySell"),
                    "quantity": o.get("quantity", 0),
                    "matchedPrice": price_val,
                    "orderTime": date.replace("00:00:00 ", ""),
                    "status": status
                })
            except Exception as e:
                logging.error(f"[HISTORY] Lỗi format order: {e}")
        return formatted

    formatted_orders = format_order_history(raw_orders)

    return {
        "platform": "SSI",
        "account": account,
        "order_histories": formatted_orders
    }

@app.get("/api/ssi-stocktraders-signals")
async def ssi_stocktraders_signals():
    signals = await get_trading_signals()
    return {"signals": [signal.dict() for signal in signals], "update_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

@app.post("/api/ssi-place-order")
async def ssi_place_order(
    order: SSITradeOrder,
    request: Request,
    authorization: str = Header(None),
    client: FCTradingClient = Depends(get_ssi_client)
):
    # --- Bắt đầu phần thêm mới ---
    from user_context import get_current_user_id
    user_id = get_current_user_id(authorization)

    if str(order.account) != str(user_id):
        raise HTTPException(status_code=403, detail="order.account không khớp user token")
    # --- Kết thúc phần thêm mới ---

    try:
        if not order.deviceId:
            order.deviceId = client.get_deviceid()
        
        order_request = {
            "instrumentID": order.instrumentID,
            "Market": _map_market_ssi(order.market),
            "buySell": order.buySell,
            "orderType": order.orderType,
            "channelID": order.channelID,
            "price": order.price * 1000,
            "quantity": order.quantity,
            "account": order.account,
            "requestID": order.requestID,
            "stopOrder": order.stopOrder,
            "stopPrice": order.stopPrice,
            "stopType": order.stopType,
            "stopStep": order.stopStep,
            "profitStep": 0,
            "deviceId": order.deviceId,
        }
        
        response = await client.new_order(order_request)

        if isinstance(response, dict) and str(response.get("code", "0")) != "0":
            detail = response.get("desc") or response.get("msg") or str(response)
            raise HTTPException(status_code=400, detail=detail)
        return response

    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        logger.error(f"Lỗi khi đặt lệnh SSI: {e}\nTraceback:\n{tb}")

        detail = str(e)
        if hasattr(e, "response") and e.response is not None:
            try:
                data = e.response.json()
                detail = data.get("desc") or data.get("msg") or data.get("message") or str(data)
            except Exception:
                detail = getattr(e.response, "text", str(e))
        raise HTTPException(status_code=400, detail=detail)

@app.get("/api/stock-wave-real")
async def api_get_stock_wave_real():
    try:
        data = await get_stock_wave_real()
        return data["StockWaveRealReply"]["waveDataReal"]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching real-time stock wave data: {str(e)}")

@app.get("/api/stock-wave-history")
async def api_get_stock_wave_history():
    try:
        data = await get_stock_wave_history()
        if "StockWaveRequest" in data and "stockWaves" in data["StockWaveRequest"]:
            wave_data = data["StockWaveRequest"]["stockWaves"].get("waveDatas", [])
            return {"waveData": wave_data}
        else:
            raise ValueError("Unexpected data structure in API response")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting stock wave history data: {str(e)}")

@app.get("/api/noti-branch")
async def api_get_noti_branch():
    try:
        data = await get_noti_branch()
        return data["NotiBranchReply"]["notiBranchs"]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting today's branch wave data: {str(e)}")

@app.get("/api/industry-wave")
async def api_get_industry_wave():
    try:
        data = await get_industry_wave()
        return data["IndustryWaveReply"]["industryWaves"]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting industry wave history data: {str(e)}")

@app.get("/api/stock-info")
async def get_stock_info(query: str):
    global stock_info_data, stock_info_data2
    try:
        if not stock_info_data or not stock_info_data2:
            raise HTTPException(status_code=500, detail="Stock data not loaded")
        
        query_lower = unidecode(query.lower())
        
        stock_info = [stock for stock in stock_info_data if 
                      query_lower in unidecode(stock['ma_co_phieu'].lower()) or 
                      query_lower in unidecode(stock['ten_cong_ty'].lower())]
        
        stock_ownership = [stock for stock in stock_info_data2 if 
                           query_lower in unidecode(stock['co_phieu'].lower())]
        
        return {
            "stock_info": stock_info,
            "stock_ownership": stock_ownership
        }
    except Exception as e:
        import traceback
        raise HTTPException(status_code=500, detail=f"Error processing request: {str(e)}")
    
@app.get("/api/check-data")
async def check_data():
    global stock_info_data, stock_info_data2
    return {
        "stock_info_loaded": bool(stock_info_data),
        "stock_info2_loaded": bool(stock_info_data2),
        "stock_info_length": len(stock_info_data) if stock_info_data else None,
        "stock_info2_length": len(stock_info_data2) if stock_info_data2 else None,
        "stock_info_keys": list(stock_info_data[0].keys()) if stock_info_data else None,
        "stock_info2_keys": list(stock_info_data2[0].keys()) if stock_info_data2 else None
    }

@app.get("/api/all-stocks")
async def get_all_stocks(
    page: int = Query(1, ge=1),
    pageSize: int = Query(100, ge=1, le=1000),
    search: str = Query(None)
):
    global stock_info_data, stock_info_data2
    
    try:
        if not stock_info_data or not stock_info_data2:
            raise HTTPException(status_code=500, detail="Stock data not loaded")
        
        # Lọc dữ liệu dựa trên tìm kiếm (giữ nguyên tiếng Việt)
        filtered_data = stock_info_data
        if search:
            search_lower = search.lower() if isinstance(search, str) else ""
            filtered_data = [
                stock for stock in stock_info_data
                if search_lower in stock['ma_co_phieu'].lower() or
                search_lower in stock['ten_cong_ty'].lower()
            ]
        
        # Phân trang
        total = len(filtered_data)
        start_index = (page - 1) * pageSize
        end_index = min(start_index + pageSize, total)
        paginated_data = filtered_data[start_index:end_index]
        
        # Xử lý và định dạng dữ liệu
        result = []
        for stock in paginated_data:
            item = stock.copy()
            
            # Xử lý cấu trúc cổ đông
            ownership_data = [s for s in stock_info_data2 if s['co_phieu'] == stock['ma_co_phieu']]
            item['co_cau_co_dong'] = [{
                'loai_co_dong': s['loai_co_dong'],
                'ti_le_nam_giu': s['ti_le_nam_giu']
            } for s in ownership_data]
            
            result.append(item)
        
        return {
            "stocks": result,
            "total": total
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing request: {str(e)}")
        
@app.get("/api/stock-data")
async def get_stock_data():
    global stock_data, last_update_time
    if not stock_data or (datetime.now() - last_update_time).total_seconds() > 60:
        await crawl_stock_data()
    return {
        "data": stock_data,
        "last_update": last_update_time.isoformat() if last_update_time else None
    }

@app.get("/api/export-csv")
async def export_csv(search: str = Query(None)):
    try:
        # Lấy dữ liệu từ API /api/all-stocks
        # data = await get_all_stocks(page=page, pageSize=pageSize, search=search)
        data = await get_all_stocks(page=1, pageSize=2000, search=search)
        
        stock_data = data["stocks"]

        if not stock_data:
            return Response("Không có dữ liệu chứng khoán để xuất", media_type="text/plain")
        
        # Chuẩn bị dữ liệu để xuất ra CSV
        processed_data = []
        for stock in stock_data:
            item = stock.copy()
            # Xử lý 'co_cau_co_dong' thành chuỗi gộp lại
            if 'co_cau_co_dong' in item and item['co_cau_co_dong']:
                ownership_info = []
                for shareholder in item['co_cau_co_dong']:
                    loai_co_dong = shareholder.get('loai_co_dong', 'N/A')
                    ti_le_nam_giu = shareholder.get('ti_le_nam_giu', 0)
                    ownership_info.append(f"{loai_co_dong}: {ti_le_nam_giu:.2f}%")
                # Gộp lại thành chuỗi với ký tự xuống dòng
                item['co_cau_co_dong'] = "\n".join(ownership_info)
            else:
                item['co_cau_co_dong'] = "Không có thông tin"

            processed_data.append(item)

        # Chuyển đổi dữ liệu thành DataFrame với từng key là một cột riêng
        df = pd.DataFrame(processed_data)

        # Đổi tên các cột
        df.rename(columns={
            'ma_co_phieu': 'Mã cổ phiếu',
            'ten_cong_ty': 'Tên công ty',
            'gioi_thieu': 'Giới thiệu',
            'nganh_nghe': 'Ngành nghề',
            'eps_co_ban': 'EPS cơ bản',
            'eps_pha_loang': 'EPS pha loãng',
            'pe': 'P/E',
            'gia_tri_so_sach': 'Giá trị sổ sách',
            'pb': 'P/B',
            'klgd_tb_10_phien': 'KL giao dịch TB 10 phiên',
            'klcp_niem_yet': 'KLCP niêm yết',
            'klcp_luu_hanh': 'KLCP lưu hành',
            'von_hoa_thi_truong': 'Vốn hóa thị trường',
            'co_cau_co_dong': 'Cơ cấu cổ đông'
        }, inplace=True)

        # Tạo đường dẫn để lưu file CSV
        file_path = "D:\\stocktraders\\stock_data.csv"

        # Lưu DataFrame ra file CSV với encoding UTF-8
        df.to_csv(file_path, index=False, encoding="utf-8-sig", lineterminator='\n')
        
        # Trả về thông báo rằng file đã được lưu thành công
        return Response(f"File CSV đã được lưu tại: {file_path}", media_type="text/plain")
    
    except Exception as e:
        return Response(f"Đã xảy ra lỗi: {e}", media_type="text/plain")

async def build_ssi_client_for_user(user_id: str) -> FCTradingClient:
    creds = get_credentials_by_user(user_id)
    if not creds:
        logging.warning(f"[MULTI] user {user_id} chưa có credentials → bỏ qua")
        return None

    cli = FCTradingClient(
        SSI_URL,
        creds["consumer_id"],
        creds["secret_ref"],
        get_two_fa_type(creds["two_factor_type"]),
    )
    cli.access_token = creds.get("ssi_access_token") or ""
    cli._account = user_id
    return cli
# =========================
# STARTUP & SCHEDULERS (CLEAN)
# =========================

@app.on_event("startup")
async def startup_init_db():
    if init_schemas:
        try:
            init_schemas()
            logging.info("[DB] schemas ready (users.db, trading_data.db)")
        except Exception as e:
            logging.error(f"[DB] init error: {e}")
            
# 1) Đọc JSON khi khởi động (đổi tên để không trùng)
@app.on_event("startup")
async def startup_load_jsons():
    global stock_info_data, stock_info_data2
    try:
        with open(STOCK_INFO_JSON, 'r', encoding='utf-8') as f:
            stock_info_data = json.load(f)
        with open(STOCK_INFO_JSON2, 'r', encoding='utf-8') as f:
            stock_info_data2 = json.load(f)
    except Exception:
        import traceback
        stock_info_data = []
        stock_info_data2 = []

# 4) Log cấu hình khi khởi động (đổi tên để không trùng)
@app.on_event("startup")
async def startup_log_boot():
    logging.info(f"Server starting. Initial account_configs: {account_configs}")

# 5) Nhiệm vụ nền: cập nhật chi tiết tài khoản mỗi phút (đổi tên để không trùng)
@app.on_event("startup")
async def startup_start_account_detail_update():
    async def update_all_accounts():
        while True:
            from data.repos import list_enabled_users
            try:
                user_ids = list_enabled_users() or []
            except Exception as e:
                logging.warning(f"[ACCOUNT] list_enabled_users() error: {e}")
                user_ids = []

            for user_id in user_ids:
                try:
                    logging.info(f"[DEBUG][ACCOUNT] Gọi update_account_detail(user_id={user_id})")
                    await update_account_detail(user_id)
                except Exception as e:
                    logging.warning(f"update_account_detail({user_id}) error: {e}")
            await asyncio.sleep(60)  # Update every minute

    asyncio.create_task(update_all_accounts())

# 6) (Tuỳ chọn) Scheduler crawl dữ liệu 60s/lần
#    CẢNH BÁO: crawl bằng Selenium nặng, cân nhắc tắt trên server Docker.
@app.on_event("startup")
@repeat_every(seconds=60)
async def schedule_crawl_stock_data():
    try:
        await crawl_stock_data()
    except Exception as e:
        logging.warning(f"schedule_crawl_stock_data error: {e}")

@app.on_event("startup")
@repeat_every(seconds=SELL_CHECK_PERIOD_SEC, wait_first=False)
async def t2_sell_loop():
    from data.repos import (
        list_enabled_users,
        get_credentials_by_user,
        list_positions,
        mark_position_sold,
    )

    now = _now_vn()
    logging.warning(f"[TRACE S0] ENTER t2_sell_loop at {now}")
    logging.info(f"[SELL] Scheduler tick at {now:%H:%M:%S}")

    # 1️⃣ Chỉ chạy vào ngày giao dịch
    if not _is_trading_day(now):
        logging.warning(f"[TRACE S1] Not trading day — skip")
        logging.info("[SELL] Not trading day — skip")
        return
    logging.warning(f"[TRACE S1] Trading day OK")

    today = _today_str_vn()
    logging.warning(f"[TRACE S2] Reset OK | today={today}")

    # ⭐ RESET SELL STATE THEO NGÀY (MULTI-USER)
    sell_state = STATE.setdefault("sell_orders_map", {
        "date": None,
        "orders": {}
    })

    if sell_state.get("date") != today:
        sell_state["date"] = today
        sell_state["orders"] = {}
        logging.warning(f"[SELL][RESET] Initialized sell_orders_map for {today}")

    # 2️⃣ Duyệt từng user đang bật autotrade (đa-user từ DB)
    try:
        user_ids = list_enabled_users() or []
        logging.warning(f"[TRACE S3] list_enabled_users -> {user_ids}")
    except Exception as e:
        logging.error(f"[SELL] list_enabled_users() error: {e}")
        logging.warning(f"[TRACE ERR] list_enabled_users exception: {e}")
        return

    if not user_ids:
        logging.warning(f"[TRACE S4] No enabled users — skip")
        logging.info("[SELL] No enabled users — skip")
        return
    logging.warning(f"[TRACE S4] Time windows set OK")

    # Các mốc giờ giữ nguyên
    pause_start = datetime.strptime("14:15:00", "%H:%M:%S").time()
    pause_end   = datetime.strptime("14:29:00", "%H:%M:%S").time()
    atc_start   = datetime.strptime("14:29:00", "%H:%M:%S").time()
    atc_end     = datetime.strptime("14:45:00", "%H:%M:%S").time()

    for user_id in user_ids:
        logging.warning(f"[TRACE U0][{user_id}] START user loop")
        try:
            cred = get_credentials_by_user(user_id)
            logging.warning(f"[TRACE U1][{user_id}] cred = {cred}")
        except Exception as e:
            logging.error(f"[TRACE U1-ERR][{user_id}] get_credentials_by_user error: {e}")
            continue

        if not cred:
            logging.warning(f"[SELL][{user_id}] No credentials — skip user")
            continue

        if not all([cred.get("consumer_id"), cred.get("secret_ref"), cred.get("two_factor_type")]):
            logging.warning(f"[SELL][{user_id}] Missing SSI fields (ID/Secret/2FA) — skip user")
            continue

        try:
            cli = FCTradingClient(
                SSI_URL,
                cred["consumer_id"],
                cred["secret_ref"],
                get_two_fa_type(str(cred["two_factor_type"]))
            )
            account_no = user_id  # account = user_id (theo thiết kế hiện tại)

            # ⭐ GIỐNG HỆT HÀM MUA — CỰC KỲ QUAN TRỌNG
            cli.access_token = cred.get("ssi_access_token") or ""
            cli._account = user_id

            logging.warning(f"[TRACE U2][{user_id}] FCTradingClient OK | account_no={account_no} | token={cli.access_token}")
        except Exception as e:
            logging.warning(f"[TRACE U2-ERR][{user_id}] Build SSI client error: {e}")
            continue

        # 4️⃣ Lấy các vị thế đang holding trong DB để tính đến hạn theo t1_no_buy (T+2/T+3)
        try:
            db_positions = list_positions(user_id, status="holding") or []
            logging.warning(f"[TRACE U3][{user_id}] list_positions -> {len(db_positions)} items")
        except Exception as e:
            logging.warning(f"[TRACE U3-ERR][{user_id}] list_positions error: {e}")
            continue

        def _normalize_t1(t1_val) -> str:
            """Chuyển t1_no_buy về 'YYYY-MM-DD' nếu đang là int YYYYMMDD / hoặc rỗng."""
            if not t1_val:
                return ""
            if isinstance(t1_val, str):
                t1_val = t1_val.strip()
                if len(t1_val) == 10 and "-" in t1_val:
                    return t1_val
                if len(t1_val) == 8 and t1_val.isdigit():
                    return f"{t1_val[0:4]}-{t1_val[4:6]}-{t1_val[6:8]}"
                return ""
            if isinstance(t1_val, int):
                s = str(t1_val)
                if len(s) == 8:
                    return f"{s[0:4]}-{s[4:6]}-{s[6:8]}"
            return ""

        def _t_due_flags(t1_str: str) -> tuple[bool, bool]:
            """Trả (is_due_today, is_force_exit_today) theo t1_no_buy."""
            if not t1_str:
                return (False, False)
            t2 = _t_plus_1(t1_str)
            t3 = _t_plus_2(t1_str)
            if today == t3:
                return (True, True)   # T+3 force_exit
            if today == t2:
                return (True, False)  # T+2 target
            return (False, False)

        due_positions = []
        try:
            for p in db_positions:
                pid = p.get("id")
                raw_t1 = p.get("t1_no_buy")

                logging.warning(f"[TRACE T1 RAW][{user_id}] id={pid} raw_t1={raw_t1} typeof={type(raw_t1)}")

                t1_str = _normalize_t1(raw_t1)
                logging.warning(f"[TRACE T1 NORMALIZED][{user_id}] id={pid} t1_str='{t1_str}'")

                # Test T+2 / T+3 mapping
                if t1_str:
                    t2 = _t_plus_1(t1_str)
                    t3 = _t_plus_2(t1_str)
                    logging.warning(f"[TRACE T1 MAP][{user_id}] id={pid} T+2={t2} | T+3={t3} | today={today}")
                else:
                    logging.warning(f"[TRACE T1 MAP][{user_id}] id={pid} t1_str EMPTY → SKIP")

                is_due, is_force = _t_due_flags(t1_str)
                logging.warning(f"[TRACE T1 FLAGS][{user_id}] id={pid} is_due={is_due} force_exit={is_force}")

                if not is_due:
                    continue

                remain_qty = int(p.get("qty") or 0)
                if remain_qty <= 0:
                    logging.warning(f"[TRACE T1 REMAIN][{user_id}] id={pid} remain_qty={remain_qty} → SKIP")
                    continue

                due_positions.append({
                    "pos_id": pid,
                    "symbol": (p.get("ticker") or "").upper(),
                    "market": "HSX",
                    "qty_remaining": remain_qty,
                    "t1_no_buy": t1_str,
                    "buy_date": p.get("buy_date") or "",
                    "force_exit": bool(is_force),
                })
            logging.warning(f"[TRACE U4b][{user_id}] due_positions -> {len(due_positions)}")

        except Exception as e:
            logging.error(f"[TRACE U4-ERR][{user_id}] build due_positions crashed: {e}")
            continue
        if not due_positions:
            logging.info(f"[SELL][{user_id}] No positions due today (by t1_no_buy)")
            logging.warning(f"[TRACE U4c][{user_id}] CONTINUE user loop (no due)")
            continue

        # Phân loại
        t2_positions = [p for p in due_positions if not p.get("force_exit", False)]
        t3_positions = [p for p in due_positions if p.get("force_exit", False)]
        logging.info(f"[SELL][{user_id}] Found {len(t2_positions)} T+2 & {len(t3_positions)} T+3 positions.")

        # T+2 chỉ sau 13h (giữ nguyên logic)
        if not t3_positions and now.hour < 13:
            logging.info(f"[SELL][{user_id}] T+2 trước 13h → skip")
            continue

        # 5️⃣ Duyệt từng lô đến hạn và bán theo logic cũ
        for pos in due_positions:
            now = _now_vn()
            sym = pos["symbol"]
            market = (pos.get("market") or "HOSE").upper()
            remain = int(pos.get("qty_remaining", 0))
            force_exit = bool(pos.get("force_exit", False))
            t1_no_buy = (pos.get("t1_no_buy") or "").strip()
            buy_date = (pos.get("buy_date") or "").strip()
            pos_id = pos["pos_id"]
            mode = "T+3" if force_exit else "T+2"

            # Chặn T+2 buổi sáng
            if not force_exit and now.hour < 13:
                logging.info(f"[SELL][{user_id}][{sym}] T+2 trước 13h → bỏ qua | buy_date={buy_date}")
                continue

            logging.info(f"[SELL][{user_id}][LOOP][{mode}] symbol={sym}, remain={remain}, market={market}, buy_date={buy_date}, t1_no_buy={t1_no_buy}")
            await asyncio.sleep(0.5)

            if not sym or remain <= 0:
                logging.info(f"[SELL][{user_id}][{sym}] Skip (missing symbol/remain={remain}) | buy_date={buy_date}")
                continue

            if t1_no_buy == today:
                logging.info(f"[SELL][{user_id}][{sym}] Hôm nay trùng t1_no_buy ({t1_no_buy}) → không bán. | buy_date={buy_date}")
                continue

            # ⚙️ SAU 14:15 — nếu là T+3 → bán MP cưỡng bức
            if force_exit and now.time() >= pause_start:
                logging.warning(f"[T3][{user_id}][{sym}] Sau 14:15 → cưỡng bức bán MP full {remain} | buy_date={buy_date}")
                try:
                    req_id = f"{random.randint(10**7, 10**8 - 1)}"
                    order_req = {
                        "instrumentID": sym,
                        "Market": _map_market_ssi(_map_market(market)),
                        "buySell": "S",
                        "orderType": "MP",
                        "channelID": "TA",
                        "price": 0,
                        "quantity": remain,
                        "account": account_no,
                        "requestID": req_id,
                        "deviceId": cli.get_deviceid() or "",
                    }
                    logging.info(f"[T3][{user_id}][MARKET][{sym}] Gửi lệnh MP SELL: {order_req} | buy_date={buy_date}")
                    rs = await cli.new_order(order_req)
                    logging.info(f"[SELL][{user_id}][{sym}] RAW RESPONSE: {rs} | buy_date={buy_date}")
                    ok, order_id, client_order_id_real, detail = _parse_new_order_resp(rs)
                    so_key = f"{user_id}|{sym}|{buy_date}"
                    if ok:
                        logging.info(f"[T3][{user_id}][{sym}] MP OK {remain} (order_id={order_id}) | buy_date={buy_date}")
                        STATE["sell_orders_map"]["orders"].setdefault(user_id, {})[so_key] = True
                        try:
                            sell_mark(sym, order_id, remain, 0, client_order_id=(client_order_id_real or req_id), buy_date=buy_date)
                        except TypeError:
                            logging.warning(f"[SELL][{user_id}][{sym}] sell_mark không nhận buy_date → fallback FIFO.")
                            sell_mark(sym, order_id, remain, 0, client_order_id=(client_order_id_real or req_id))
                        try:
                            mark_position_sold(user_id, pos_id, sell_date=today, force_exit=True)
                        except Exception as e:
                            logging.warning(f"[SELL][{user_id}][{sym}] mark_position_sold DB error: {e}")
                    else:
                        logging.error(f"[T3][{user_id}][{sym}] MP FAIL qty={remain}, detail={detail} | buy_date={buy_date}")
                except Exception as e:
                    logging.error(f"[T3][{user_id}][{sym}] Exception: {e} | buy_date={buy_date}")
                continue

            # ⚙️ PAUSE ZONE (14:15–14:29)
            if pause_start <= now.time() <= pause_end:
                logging.info(f"[SELL][{user_id}][{sym}] Pause zone → không bán, chờ qua ATC | buy_date={buy_date}")
                continue

            # ⚙️ ATC ZONE (14:29–14:45)
            if atc_start <= now.time() <= atc_end:
                logging.info(f"[SELL][{user_id}][{sym}] ATC zone → dừng hoàn toàn để tránh xung đột mua ATC | buy_date={buy_date}")
                continue

            # ⚙️ BÁN LO TRƯỚC CUT-OFF
            try:
                logging.info(f"[AVE_CALL] Gọi get_average_price({sym}) ... | buy_date={buy_date}")
                avg = await get_average_price(sym)
            except Exception as e:
                logging.warning(f"[SELL][{user_id}][{sym}] avg error: {e} | buy_date={buy_date}")
                avg = 0.0

            base = avg if avg > 0 else (await get_last_price(sym) or 0.0)
            logging.info(f"[SELL][{user_id}][{sym}] base_price={base}, avg={avg} | buy_date={buy_date}")
            if base <= 0:
                logging.info(f"[SELL][{user_id}][{sym}] Skip vì base_price={base} | buy_date={buy_date}")
                continue

            tgt = hose_tick_round(base * 1.010)
            cur = await get_last_price(sym)
            logging.info(f"[SELL][{user_id}][{sym}] cur_price={cur}, target={tgt} | buy_date={buy_date}")

            if cur <= 0:
                logging.warning(f"[SELL][{user_id}][{sym}] cur<=0 ({cur}) → skip | buy_date={buy_date}")
                continue

            logging.info(f"[CHECK][{user_id}][{mode}] {sym} | avg={avg:.3f} | tgt={tgt:.3f} | cur={cur:.3f} | remain={remain} | buy_date={buy_date}")
            if cur < tgt:
                logging.info(f"[WAIT][{user_id}][{mode}] {sym} cur={cur:.3f} < tgt={tgt:.3f} → chưa bán | buy_date={buy_date}")
                continue

            so_key = f"{user_id}|{sym}|{buy_date}"
            if STATE["sell_orders_map"]["orders"].get(user_id, {}).get(so_key):
                logging.info(f"[SELL][{user_id}][{sym}] Đã có lệnh bán trước đó cho lô này → skip | buy_date={buy_date}")
                continue

            qty = remain
            try:
                logging.info(f"[SELL][{user_id}][{mode}] ĐỦ target → tiến hành bán LO {qty} @ {tgt:.3f} | buy_date={buy_date}")
                req_id = f"{random.randint(10**7, 10**8 - 1)}"
                order_req = {
                    "instrumentID": sym,
                    "Market": _map_market_ssi(_map_market(market)),
                    "buySell": "S",
                    "orderType": "LO",
                    "channelID": "TA",
                    "price": tgt,
                    "quantity": qty,
                    "account": account_no,
                    "requestID": req_id,
                    "deviceId": cli.get_deviceid() or "",
                }
                logging.info(f"[SELL][{user_id}][{sym}] Gửi lệnh LO: {order_req} | buy_date={buy_date}")
                await cancel_pending_orders(cli, account_no, sym)
                rs = await cli.new_order(order_req)
                logging.info(f"[SELL][{user_id}][{sym}] RAW RESPONSE: {rs} | buy_date={buy_date}")
                ok, order_id, client_order_id_real, detail = _parse_new_order_resp(rs)
                if ok:
                    logging.info(f"[SELL][{user_id}] {sym} SELL OK {qty} @ {tgt:.3f} (order_id={order_id}) | buy_date={buy_date}")
                    STATE["sell_orders_map"]["orders"].setdefault(user_id, {})[so_key] = True
                    try:
                        sell_mark(sym, order_id, qty, tgt, client_order_id=(client_order_id_real or req_id), buy_date=buy_date)
                    except TypeError:
                        logging.warning(f"[SELL][{user_id}][{sym}] sell_mark không nhận buy_date → fallback FIFO.")
                        sell_mark(sym, order_id, qty, tgt, client_order_id=(client_order_id_real or req_id))
                    try:
                        mark_position_sold(user_id, pos_id, sell_date=today, force_exit=False)
                    except Exception as e:
                        logging.warning(f"[SELL][{user_id}][{sym}] mark_position_sold DB error: {e}")
                else:
                    logging.error(f"[SELL][{user_id}] {sym} SELL FAIL tgt={tgt:.3f}, qty={qty}, detail={detail} | buy_date={buy_date}")
            except Exception as e:
                logging.error(f"[SELL][{user_id}] {sym} SELL Exception tgt={tgt:.3f}, qty={qty}, e={e} | buy_date={buy_date}")

        # 6️⃣ Đồng bộ lại danh mục thực tế cho user này
        logging.info(f"[SELL][{user_id}] Cycle done ✅")

    logging.warning(f"[TRACE S9] t2_sell_loop END CYCLE ✅✅✅")

@app.on_event("startup")
@repeat_every(seconds=20, wait_first=False)
async def atc_snapshot_1429():
    from data.repos import list_enabled_users  # 📦 lấy user đang bật autotrade
    now = _now_vn()
    if not _is_trading_day(now):
        return

    today_str = _today_str_vn()

    try:
        user_ids = list_enabled_users() or []
    except Exception as e:
        logging.error(f"[ATC] list_enabled_users() error: {e}")
        return

    if not user_ids:
        logging.info("[ATC] No enabled users — skip snapshot.")
        return

    # ✅ Duyệt từng user riêng biệt (multi-user)
    for user_id in user_ids:
        user_state = STATE.setdefault(user_id, {
            "pending": [],
            "date": None,
            "generated_at": None,
        })

        # ❗ reset snapshot theo ngày
        if user_state.get("date") != today_str:
            user_state["pending"] = []
            user_state["generated_at"] = None
            user_state["date"] = today_str

        # 14:29 và hôm nay chưa có pending -> chụp danh sách
        if now.hour == ATC_ARM_HOUR and now.minute == ATC_ARM_MIN and not user_state.get("pending"):
            try:
                # Giả định snapshot chung cho tất cả user (hoặc có thể fetch theo user nếu cần)
                raw = await fetch_pending_from_5000(70, 3)

                # ✅ Làm sạch + khử trùng lặp + GIỮ strength
                seen, cleaned = set(), []
                for it in (raw or []):
                    tk = (it.get("ticker") or it.get("symbol") or "").upper().strip()
                    if not tk or tk in seen:
                        continue
                    close_k = float(it.get("close") or 0.0)
                    if close_k <= 0:
                        continue
                    strength_k = float(it.get("strength") or 0.0)
                    cleaned.append({
                        "ticker": tk,
                        "type": it.get("type") or "HSX",
                        "close": close_k,
                        "strength": strength_k,  # ✅ giữ strength
                    })
                    seen.add(tk)

                # ✅ Sort đúng thứ tự: strength ↓, close ↑
                cleaned.sort(key=lambda x: (-float(x.get("strength", 0.0)), float(x.get("close", 0.0))))

                if not cleaned:
                    logging.info(f"[ATC][{user_id}] Snapshot at {now}: no valid symbols after cleaning")
                    continue

                # Ghi snapshot vào STATE theo từng user
                user_state["pending"] = cleaned
                user_state["date"] = today_str
                user_state["generated_at"] = now.isoformat()

                LOT = 100
                min_item = cleaned[0]
                min_cost_vnd = int(min_item["close"] * 1000.0 * LOT)
                logging.info(
                    f"[ATC][{user_id}] Snapshot {len(cleaned)} symbols at {now} — "
                    f"cheapest {min_item['ticker']} (strength={min_item['strength']:.2f}) "
                    f"~ {min_cost_vnd:,} VND/lot"
                )

                # (Tuỳ chọn) log top 5 strength để xác nhận
                logging.info(f"[ATC][{user_id}][SNAPSHOT] Top 5 theo strength:")
                for i, it in enumerate(cleaned[:5], start=1):
                    logging.info(f"   {i:02d}. {it['ticker']} | strength={it['strength']:.2f} | close={it['close']}")
            except Exception as e:
                logging.exception(f"[ATC][{user_id}] snapshot error: {e}")

@app.on_event("startup")
@repeat_every(seconds=20, wait_first=False)
async def atc_send_orders_1431():
    now = _now_vn()
    if not _is_trading_day(now):
        logging.warning("[ATC] ❌ Không phải ngày giao dịch → SKIP")
        return

    from data.repos import (
        list_enabled_users,
        get_credentials_by_user,
        list_positions,
        insert_position,
    )

    # ==== 0) Lấy danh sách user đang bật autotrade ====
    try:
        user_ids = list_enabled_users() or []
        logging.info(f"[ATC] >>> {len(user_ids)} user đang bật autotrade: {user_ids}")
    except Exception as e:
        logging.error(f"[ATC] ❌ Lỗi list_enabled_users(): {e}")
        return

    if not user_ids:
        logging.info("[ATC] ❌ Không có user nào bật autotrade → STOP")
        return

    # ==== 1) Kiểm tra đúng thời điểm 14:31 ====
    target_min = ATC_ARM_MIN + ATC_ORDER_DELAY_MIN  # 29 + 2 = 31
    if not (now.hour == ATC_ARM_HOUR and now.minute == target_min):
        return

    logging.info(f"[ATC] >>> ĐÚNG GIỜ ATC: {now}")

    today_str = _today_str_vn()

    # ==== 2) Xử lý từng user độc lập ====
    for user_id in user_ids:
        logging.info("=" * 80)
        logging.info(f"[ATC][{user_id}] === BẮT ĐẦU USER ===")

        # ----------------------------------------------------------------------
        # 🔥 FIX DUY NHẤT — RESET orders_sent_map theo ngày cho từng user
        # ----------------------------------------------------------------------
        user_state = STATE.setdefault(user_id, {})
        if user_state.get("date") != today_str:
            STATE.setdefault("orders_sent_map", {})[user_id] = False
            STATE.setdefault("orders_result_map", {})[user_id] = []
            user_state["date"] = today_str
        # ----------------------------------------------------------------------

        # ==== 2.1) Kiểm tra pending ====
        user_pending = user_state.get("pending", [])
        if not user_pending:
            logging.info(f"[ATC][{user_id}] ❌ Không có pending → SKIP")
            continue

        if STATE.get("orders_sent_map", {}).get(user_id):
            logging.info(f"[ATC][{user_id}] ❌ Đã gửi lệnh hôm nay → SKIP")
            continue

        logging.info(f"[ATC][{user_id}] Có {len(user_pending)} mã pending")

        # ==== 2.2) Credentials ====
        cred = get_credentials_by_user(user_id)
        if not cred:
            logging.error(f"[ATC][{user_id}] ❌ Không tìm thấy credentials → SKIP")
            continue

        # ==== 2.3) Tạo SSI client ====
        try:
            cli = FCTradingClient(
                SSI_URL,
                cred["consumer_id"],
                cred["secret_ref"],
                get_two_fa_type(str(cred["two_factor_type"]))
            )
            cli.access_token = cred.get("ssi_access_token") or ""
            cli._account = user_id
            logging.info(f"[ATC][{user_id}] ✓ SSI client READY")
        except Exception as e:
            logging.error(f"[ATC][{user_id}] ❌ Client lỗi: {e}")
            continue

        # ==== 2.4) Lấy sức mua ====
        try:
            bal = await cli.get_stock_account_balance(user_id)
            data = bal.get("data") or {}

            buying_power   = float(data.get("purchasingPower") or 0)
            cash_bal       = float(data.get("cashBal") or 0)
            total_cash     = float(data.get("totalCash") or 0)
            available_cash = float(data.get("availableCash") or 0)
            receiving      = float(data.get("receivingAmount") or 0)
            secure         = float(data.get("secureAmount") or 0)

            if buying_power > 0:
                cash_available = buying_power
            elif cash_bal > 0:
                cash_available = cash_bal
            elif total_cash > 0:
                cash_available = total_cash
            else:
                cash_available = available_cash

            cash_available += receiving
            cash_available -= secure
            cash_available = max(0, cash_available - 5000)

            logging.info(
                f"[ATC][{user_id}] ✓ Sức mua = {cash_available:,.0f} "
                f"(PP={buying_power}, cashBal={cash_bal}, recv={receiving}, sec={secure})"
            )

        except Exception as e:
            logging.error(f"[ATC][{user_id}] ❌ Lỗi số dư: {e}")
            continue

        # ==== 2.5) Lấy vị thế đang mở ====
        try:
            positions = list_positions(user_id, status="holding") or []
            logging.info(f"[ATC][{user_id}] Đang giữ {len(positions)} mã")
        except Exception as e:
            logging.error(f"[ATC][{user_id}] ❌ Lỗi load positions: {e}")
            continue

        # ==== 2.6) Phân bổ vốn ====
        LOT = 100
        planned_orders = []
        remaining_cash = cash_available

        prioritized = sorted(
            user_pending,
            key=lambda it: (-float(it.get("strength", 0)), float(it.get("close", 0)))
        )

        logging.info(f"[ATC][{user_id}] >>> PHÂN BỔ | vốn: {cash_available:,.0f}")

        for it in prioritized:
            tk = it["ticker"].upper()
            est_px = float(it.get("close") or 0)

            if est_px <= 0:
                logging.warning(f"[ATC][{user_id}] {tk} ❌ Giá invalid")
                continue

            lot_cost = est_px * LOT * 1000 * 1.0015
            if remaining_cash < lot_cost:
                logging.info(f"[ATC][{user_id}] {tk} ❌ Không đủ tiền")
                continue

            planned_orders.append({
                "ticker": tk,
                "qty": LOT,
                "est_price": est_px
            })

            remaining_cash -= lot_cost
            logging.info(
                f"[ATC][{user_id}] ✓ Mua {tk} | 1 lot | giá {est_px} "
                f"| tốn {lot_cost:,.0f} | còn {remaining_cash:,.0f}"
            )

        if not planned_orders:
            logging.info(f"[ATC][{user_id}] ❌ Không có mã mua được")
            continue

        # ==== 2.7) Gửi lệnh ====
        results = []
        for od in planned_orders:
            tk = od["ticker"]
            qty = od["qty"]
            est_px = od["est_price"]

            order_req = {
                "instrumentID": tk,
                "Market": "VN",
                "buySell": "B",
                "orderType": "ATC",
                "channelID": "TA",
                "price": 0,
                "quantity": qty,
                "account": user_id,
                "requestID": f"{random.randint(10**7,10**8-1)}",
                "deviceId": cli.get_deviceid() or ""
            }

            try:
                rs = await cli.new_order(order_req)
                ok, order_id, client_order_id, detail = _parse_new_order_resp(rs)

                results.append({
                    "ticker": tk,
                    "ok": ok,
                    "order_id": order_id,
                    "detail": detail
                })

                if ok:
                    buy_date = _now_vn().date()

                    t1 = buy_date + timedelta(days=1)
                    while t1.weekday() >= 5:  # 5=Sat,6=Sun
                        t1 += timedelta(days=1)

                    insert_position(
                        user_id=user_id,
                        ticker=tk,
                        qty=qty,
                        buy_price=est_px,
                        buy_date=buy_date.strftime("%Y-%m-%d"),
                        t1_no_buy=t1.strftime("%Y-%m-%d")
                    )

                    logging.info(f"[ATC][{user_id}] ✓ LƯU DB OK {tk} | T+1={t1}")
                else:
                    logging.warning(f"[ATC][{user_id}] ❌ FAIL {tk}: {detail}")

            except Exception as e:
                logging.error(f"[ATC][{user_id}] ❌ Lỗi gửi {tk}: {e}")

        # ==== 2.8) Đánh dấu user đã gửi lệnh ====
        STATE.setdefault("orders_sent_map", {})[user_id] = True
        STATE.setdefault("orders_result_map", {})[user_id] = results

        logging.info(f"[ATC][{user_id}] >>> DONE | RESULT = {results}")

    logging.info("[ATC] === KẾT THÚC VÒNG ATC ===")

@app.get("/autotrade/pending-today")
async def get_pending_today():
    return {
        "date": str(STATE.get("date")),
        "generated_at": STATE.get("generated_at"),
        "count": len(STATE.get("pending", [])),
        "pending": STATE.get("pending", [])
    }

@app.get("/autotrade/orders-today")
async def get_orders_today():
    return {
        "date": str(STATE.get("date")),
        "sent": STATE.get("orders_sent"),
        "results": STATE.get("orders_result", [])
    }

@app.post("/api/pending-list-proxy")
async def pending_list_proxy():
    url = "http://45.251.114.164:5000/api/pending-list"
    try:
        timeout = httpx.Timeout(connect=3.0, read=10.0, write=5.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(url, json={}, headers={"Content-Type": "application/json"})
            r.raise_for_status()
            return JSONResponse(r.json())
    except httpx.HTTPError as e:
        return JSONResponse({"error": "upstream_error", "detail": str(e)}, status_code=502)

if __name__ == "__main__":
    uvicorn.run("app:app", host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))

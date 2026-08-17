# dnse_service.py
import httpx
import logging
from fastapi import HTTPException
from models import DNSETradeOrder
from config import DNSE_BASE_URL

logger = logging.getLogger(__name__)

# ========== LOGIN & OTP ==========
async def login_dnse(username: str, password: str):
    login_url = f"{DNSE_BASE_URL}/dnse-auth-service/login"
    login_data = {"username": username, "password": password}
    headers = {"Content-Type": "application/json"}
    async with httpx.AsyncClient() as client:
        response = await client.post(login_url, json=login_data, headers=headers)
        response.raise_for_status()
        data = response.json()
        access_token = data.get("token")
        if not access_token:
            raise HTTPException(status_code=401, detail="Token not found in login response")
        logging.info(f"access_token: {access_token}")
        return access_token

async def verify_smart_otp(access_token: str, smart_otp: str):
    verify_url = f"{DNSE_BASE_URL}/dnse-order-service/trading-token"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "smart-otp": smart_otp
    }
    async with httpx.AsyncClient() as client:
        response = await client.post(verify_url, headers=headers, content='')
        response.raise_for_status()
        data = response.json()
        trading_token = data.get("tradingToken")
        if not trading_token:
            raise HTTPException(status_code=401, detail="Trading token không tìm thấy trong phản hồi Smart OTP")
        return trading_token

# ========== ACCOUNT & BALANCE ==========
async def get_account_info(access_token: str):
    info_url = f"{DNSE_BASE_URL}/dnse-user-service/api/me"
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient() as client:
        response = await client.get(info_url, headers=headers)
        response.raise_for_status()
        return response.json()

async def get_sub_accounts(access_token: str):
    accounts_url = f"{DNSE_BASE_URL}/dnse-order-service/accounts"
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
    async with httpx.AsyncClient() as client:
        response = await client.get(accounts_url, headers=headers)
        response.raise_for_status()
        data = response.json()
        return data.get("accounts", [])

async def get_account_balance(access_token: str, account: str):
    balance_url = f"{DNSE_BASE_URL}/dnse-order-service/account-balances/{account}"
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(balance_url, headers=headers)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            raise HTTPException(status_code=e.response.status_code, detail=f"Error from DNSE API: {e.response.text}")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"An error occurred while fetching account balance: {str(e)}")

# ========== LOAN PACKAGES ==========
async def get_loan_packages(access_token: str, account: str):
    loan_packages_url = f"{DNSE_BASE_URL}/dnse-order-service/accounts/{account}/loan-packages"
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
    async with httpx.AsyncClient() as client:
        response = await client.get(loan_packages_url, headers=headers)
        response.raise_for_status()
        data = response.json()
        return data.get("loanPackages", [])

# ========== TRADING ORDER ==========
async def send_trading_order(access_token: str, trading_token: str, order: DNSETradeOrder):

    order_url = f"{DNSE_BASE_URL}/dnse-order-service/v2/orders"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Trading-Token": trading_token,
    }
    orders = {
        "symbol": order.symbol,
        "side": order.side, 
        "orderType": order.orderType,
        "price": order.price * 1000,  # DNSE yêu cầu giá trị giá trị phải nhân 1000
        "quantity": order.quantity,
        "loanPackageId":order.loanPackageId,  # Assuming no loan package for now
        "accountNo": order.accountNo 
    }

    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(order_url, json=orders, headers=headers)
            response.raise_for_status()  # Raise exception if status code >= 400
            return response.json()

        except httpx.HTTPStatusError as e:
            try:
                error_detail = e.response.json()

                logging.error(f"Error detail: {error_detail}")

            except ValueError:
                # Trả về nguyên mẫu chi tiết lỗi từ DNSE để debug
                raise HTTPException(status_code=e.response.status_code, detail=e.response.json()) from e

        except httpx.RequestError as e:
            # Lỗi kết nối network, DNS, v.v.
            logging.error(f"RequestError: {str(e)}")
            raise HTTPException(status_code=500, detail=str(e)) from e
        
async def get_dnse_account_info(user_config):
    dnse_access_token = user_config.get('dnse_access_token')
    if not dnse_access_token:
        raise HTTPException(status_code=401, detail="DNSE access token does not exist, please log in again")

    account_info = await get_account_info(dnse_access_token)
    sub_accounts = user_config.get("sub_accounts", [])
    loan_packages = user_config.get("loan_packages", [])
    account_balances = user_config.get("account_balance", {})
    
    return {
        "platform": "DNSE",
        "custodyCode": account_info.get("custodyCode", ""),
        "name": account_info.get("name", ""),
        "mobile": account_info.get("mobile", ""),
        "email": account_info.get("email", ""),
        "sub_accounts": sub_accounts,
        "loan_packages": loan_packages,
        "account_balance": account_balances
    }

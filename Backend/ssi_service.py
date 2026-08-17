# ssi_service.py
import logging
from config import *
from fastapi import Depends, HTTPException
from autotrade_loop import (
    get_two_fa_type
)
from auth_manager import (
    verify_token,
    get_access_token
)
from fc_trading_client import FCTradingClient
logger = logging.getLogger(__name__)

async def get_ssi_account_info(user_config):
    ssi_access_token = user_config.get('ssi_access_token')
    
    account = user_config.get('account')

    if not ssi_access_token or not account:
        raise HTTPException(status_code=401, detail="SSI access token hoặc số tài khoản không tồn tại, vui lòng đăng nhập lại")

    client = FCTradingClient(
        SSI_URL,
        user_config['consumerID'],
        user_config['consumerSecret'],
        get_two_fa_type(user_config['twoFactorType'])
    )
    client.access_token = ssi_access_token

    try:
        # Lấy thông tin số dư tài khoản
        account_balance_response = await client.get_stock_account_balance(account)
        account_balance = account_balance_response.get('data', {})
        if not account_balance:
            raise Exception("Không lấy được thông tin số dư tài khoản.")

        # Lấy danh sách vị thế chứng khoán
        stock_position_response = await client.get_stock_position(account)

        stock_position = stock_position_response.get('data', [])

        return {
            "platform": "SSI",
            "custodyCode": account,
            "account_balance": account_balance,
            "stock_position": stock_position
        }
    except Exception as e:
        logging.error(f"Lỗi khi lấy thông tin tài khoản SSI: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Lỗi khi lấy thông tin tài khoản SSI: {str(e)}")

async def get_ssi_client(token: str = Depends(get_access_token)):
    payload = verify_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Token không hợp lệ")

    consumerID = payload.get("consumerID")
    consumerSecret = payload.get("consumerSecret")
    twoFactorType = payload.get("twoFactorType")
    ssi_access_token = payload.get("ssi_access_token")
    account = payload.get("account")  # <-- LẤY ACCOUNT TỪ TOKEN

    if not all([consumerID, consumerSecret, twoFactorType, ssi_access_token, account]):
        raise HTTPException(status_code=401, detail="Thiếu dữ liệu xác thực")

    client = FCTradingClient(
        SSI_URL,
        consumerID,
        consumerSecret,
        get_two_fa_type(twoFactorType)
    )
    client.access_token = ssi_access_token
    client._account = account          # <-- GẮN VÀO CLIENT ĐỂ DÙNG SAU
    return client

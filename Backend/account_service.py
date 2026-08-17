# account_service.py
import logging
from datetime import datetime
from dnse_service import get_account_balance
from config import *
from data.repos import get_credentials_by_user

logger = logging.getLogger(__name__)

async def update_account_detail(user_id: str):
    """
    Cập nhật chi tiết tài khoản DNSE hoặc SSI cho từng user.
    Logic cũ giữ nguyên, chỉ thay account_configs bằng credentials trong DB.
    """
    # 🟢 Log để kiểm tra giá trị thực tế của user_id
    logger.info(f"[DEBUG][ACCOUNT] Gọi update_account_detail(user_id={user_id})")

    cred = get_credentials_by_user(user_id)
    if not cred:
        logger.warning(f"[ACCOUNT] Không tìm thấy credentials cho user_id={user_id}")
        return

    # tuỳ broker, nếu DNSE thì có access_token + sub_account_id
    access_token = cred.get("dnse_access_token")
    sub_accounts = cred.get("sub_accounts") or []

    try:
        # gọi API DNSE để lấy thông tin tài khoản
        account_detail = await get_account_balance(access_token, sub_accounts[0]["id"])
        logger.info(f"[ACCOUNT] Chi tiết tài khoản {user_id}: {account_detail}")

        # Nếu bạn muốn lưu lại account_detail này vào DB (thay vì memory),
        # có thể thêm hàm update_account_detail_in_db(user_id, account_detail) tại đây.
        # Ở đây chỉ log, giữ nguyên cách xử lý cũ.

        account_detail_parsed = {
            "totalCash": account_detail.get("totalCash", 0),
            "availableCash": account_detail.get("availableCash", 0),
            "netAssetValue": account_detail.get("netAssetValue", 0),
            "receivingAmount": account_detail.get("receivingAmount", 0),
            "secureAmount": account_detail.get("secureAmount", 0),
            "lastUpdated": datetime.now().isoformat()
        }

        logger.info(f"[ACCOUNT][{user_id}] Update account_detail: {account_detail_parsed}")
        return account_detail_parsed

    except Exception as e:
        logger.error(f"[ACCOUNT][{user_id}] Lỗi khi cập nhật chi tiết tài khoản: {e}")
        return None

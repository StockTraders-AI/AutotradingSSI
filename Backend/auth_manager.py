# auth_manager.py
import jwt
import logging
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from datetime import datetime
from config import *

logger = logging.getLogger(__name__)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")


# ========== TẠO TOKEN ==========
def create_token(data: dict):
    # Xác định thời gian hết hạn của token
    expiration = datetime.utcnow() + TOKEN_EXPIRATION
    # Cập nhật thông tin expiration và issuer (iss)
    data.update({
        "exp": expiration,
        "iss": "stocktraders"  # Đảm bảo đây là giá trị đúng mà API yêu cầu
    })
    # Mã hóa và tạo token
    encoded_token = jwt.encode(data, SECRET_KEY, algorithm="HS256")
    return encoded_token

# ========== KIỂM TRA TOKEN ==========
def verify_token(token: str):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None

# ========== TRUY XUẤT TOKEN TỪ REQUEST ==========
async def get_access_token(token: str = Depends(oauth2_scheme)):
    if not token:
        raise HTTPException(status_code=401, detail="Thiếu token xác thực")
    return token

# Backend/utils/user_context.py
from fastapi import Header, HTTPException
from auth_manager import verify_token   # import từ project gốc
from typing import Optional

def _require_bearer(authorization: Optional[str]) -> str:
    """Tách token từ header Authorization"""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    return authorization.split()[1]

def get_jwt_payload(authorization: str = Header(None)) -> dict:
    """Giải mã JWT và trả payload"""
    token = _require_bearer(authorization)
    payload = verify_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid token")
    return payload

def get_current_user_id(authorization: str = Header(None)) -> str:
    """Lấy user_id (số tài khoản SSI) từ JWT"""
    payload = get_jwt_payload(authorization)
    return payload.get("account") or payload.get("username") or payload.get("consumerID")

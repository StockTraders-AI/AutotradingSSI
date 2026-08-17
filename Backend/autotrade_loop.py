import logging
from datetime import datetime, timedelta
from typing import Optional
from state_manager import (
    is_trading_day,
    account_configs,
)
from positions_manager import get_due_positions_for_t2_t3, is_no_action_today
from fc_trading_client import FCTradingClient

from config import *
from helpers import _today_str_vn

logger = logging.getLogger(__name__)

# ======================
# CORE GIỮ NGUYÊN
# ======================

def _pick_ssi_identity():
    for _, cfg in account_configs.items():
        if cfg.get("platform") == "SSI" and cfg.get("ssi_access_token") and cfg.get("account"):
            return cfg
    return None

def get_two_fa_type(two_fa_type: str) -> int:
    if two_fa_type.upper() == "PIN":
        return 0
    elif two_fa_type.upper() == "OTP":
        return 1
    else:
        raise ValueError("Invalid TwoFAType. Must be 'PIN' or 'OTP'")
    
def _map_market(raw: str):
    raw = (raw or "").upper()
    if raw in ("HSX","HOSE","HOSE/HSX"): return "HSX"
    if raw in ("HNX",): return "HNX"
    if raw in ("UPCOM","UPCoM","UPCOM/UPCoM","UPCOM/UPC"): return "UPCOM"
    return "HSX"

def _parse_new_order_resp(rs) -> tuple[bool, Optional[str], Optional[str], str]:
    try:
        if not isinstance(rs, dict):
            return (False, None, None, f"Invalid resp type: {type(rs)}")
        status = rs.get("status")
        data = rs.get("data") or {}

        order_id = data.get("orderId") or data.get("OrderId") or data.get("orderID")
        request_id = data.get("requestID") or data.get("RequestID")

        client_order_id = (
            data.get("clientOrderId")
            or data.get("ClientOrderId")
            or request_id
        )

        if status == 200:
            return (True, str(order_id) if order_id else None,
                    str(client_order_id) if client_order_id else None,
                    "OK")

        detail = rs.get("message") or rs.get("desc") or rs.get("msg") or str(rs)
        return (False, None, None, detail)
    except Exception as e:
        return (False, None, None, f"Parse error: {e}")

def _t_plus_1(date_yyyy_mm_dd: str) -> str:
    d = datetime.strptime(date_yyyy_mm_dd, "%Y-%m-%d").date()
    cur = d
    while True:
        cur += timedelta(days=1)
        if is_trading_day(cur):
            return cur.strftime("%Y-%m-%d")
        
def _t_plus_2(date_yyyy_mm_dd: str) -> str:
    d = datetime.strptime(date_yyyy_mm_dd, "%Y-%m-%d").date()
    add = 0
    cur = d
    while add < 2:
        cur += timedelta(days=1)
        if is_trading_day(cur):
            add += 1
    return cur.strftime("%Y-%m-%d")
        
def _t_plus_3(date_yyyy_mm_dd: str) -> str:
    d = datetime.strptime(date_yyyy_mm_dd, "%Y-%m-%d").date()
    add = 0
    cur = d
    while add < 3:
        cur += timedelta(days=1)
        if is_trading_day(cur):
            add += 1
    return cur.strftime("%Y-%m-%d")

def _positions_due_today() -> list[dict]:
    today = datetime.strptime(_today_str_vn(), "%Y-%m-%d").date()
    due = []
    candidates = get_due_positions_for_t2_t3(today=today, subtract_for_t1=True)
    for r in candidates:
        if is_no_action_today(r, today=today):
            logging.info(
                f"[T2CHECK] SKIP {r['symbol']} buy_date={r['buy_date']} "
                f"vì hôm nay là t1_no_buy={r.get('t1_no_buy')}"
            )
            continue
        logging.info(
            f"[T2CHECK] {r['symbol']} buy_date={r['buy_date']} -> phase={r.get('phase')} "
            f"force_exit={r.get('force_exit')} today={today}"
        )
        due.append(r)
    return due

async def get_max_buy_qty(symbol: str, est_price: float, client: FCTradingClient, cash_available: float) -> int:
    try:
        resp = None
        if resp and "maxQty" in resp:
            return int(resp["maxQty"])
    except Exception as e:
        logging.warning(f"[ATC] MaxBuyQty API fail for {symbol}: {e}")

    fee_pct = 0.0015
    lot_cost = int(round(est_price)) * LOT * (1 + fee_pct)
    if lot_cost <= 0:
        return 0
    lots = int(cash_available // lot_cost)
    return lots * LOT

# ======================
# BỔ SUNG HỖ TRỢ ĐA-USER
# ======================

try:
    from data.repos import list_enabled_users, get_credentials_by_user
except Exception:
    list_enabled_users = None
    get_credentials_by_user = None

async def build_ssi_client_for_user(user_id: str) -> Optional[FCTradingClient]:
    """Tạo FCTradingClient riêng cho từng user từ DB credentials."""
    if get_credentials_by_user is None:
        logger.warning("[MULTI] repos.get_credentials_by_user() chưa khả dụng.")
        return None

    try:
        cred = get_credentials_by_user(user_id)
        if not cred:
            logger.warning(f"[MULTI] Không tìm thấy credentials cho user_id={user_id}")
            return None

        consumer_id = cred.get("consumer_id")
        consumer_secret = cred.get("secret_ref") or cred.get("consumer_secret")
        two_fa = cred.get("two_factor_type") or "PIN"
        access_token = cred.get("access_token")

        if not all([consumer_id, consumer_secret, two_fa, access_token]):
            logger.warning(f"[MULTI] Thiếu dữ liệu SSI (ID/Secret/2FA/Token) cho user_id={user_id}")
            return None

        cli = FCTradingClient(
            SSI_URL,
            consumer_id,
            consumer_secret,
            get_two_fa_type(str(two_fa))
        )
        cli.access_token = access_token
        return cli
    except Exception as e:
        logger.warning(f"[MULTI] build_ssi_client_for_user({user_id}) lỗi: {e}")
        return None

def iter_enabled_users():
    """Trả về iterator danh sách user_id đang bật autotrade."""
    if list_enabled_users is None:
        logger.warning("[MULTI] repos.list_enabled_users() chưa khả dụng.")
        return []
    try:
        return list_enabled_users() or []
    except Exception as e:
        logger.warning(f"[MULTI] list_enabled_users() lỗi: {e}")
        return []

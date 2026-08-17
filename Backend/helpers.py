# helpers.py
import math
from datetime import datetime, timezone, timedelta
from config import *
from datetime import datetime

# múi giờ Việt Nam (UTC+7)
VN_TZ = timezone(timedelta(hours=7))

def _now_vn():
    """Trả về datetime.now() theo giờ Việt Nam"""
    return datetime.now(VN_TZ).replace(tzinfo=None)

def _today_vn():
    return _now_vn().date()

def _today_str_vn():
    return _today_vn().strftime("%Y-%m-%d")

def handle_float(obj):
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return float(obj)
    return obj

def _map_market_ssi(raw: str) -> str:
    return "VN"


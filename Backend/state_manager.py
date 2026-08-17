# Backend/state_manager.py
import json
import os
import asyncio
import logging
import time
from datetime import date, datetime
from typing import Optional
from zoneinfo import ZoneInfo
from helpers import _today_vn

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

# ========== GLOBAL STATE ==========
STATE = {
    "date": None,
    "generated_at": None,
    "pending": [],
    "orders_sent": False,
    "orders_result": [],
    "sell_orders": {},
}

account_configs = {}
trade_history = []
_trading_days = None

# ========== FILE PATHS ==========
AUTOTRADE_STATE_FILE = os.path.join(os.path.dirname(__file__), "autotrade_state.json")
TRADING_CALENDAR_FILE = os.getenv("TRADING_CALENDAR_FILE", "trading_days.json")

# ========== TRADING DAYS MGMT ==========
def load_trading_days():
    global _trading_days
    if _trading_days is None and os.path.exists(TRADING_CALENDAR_FILE):
        with open(TRADING_CALENDAR_FILE, "r", encoding="utf-8") as f:
            _trading_days = set(json.load(f))
    return _trading_days

def is_trading_day(d: date) -> bool:
    cal = load_trading_days()
    return d.strftime("%Y-%m-%d") in cal if cal else d.weekday() < 5

def _is_trading_day(d):
    return is_trading_day(d)

# ========== STATE UTILS ==========
def sell_mark(sym: str, order_id: str, qty: int, target: float, client_order_id: str = None):
    STATE.setdefault("sell_orders", {})[sym] = {
        "symbol": sym,
        "order_id": str(order_id) if order_id else None,
        "client_order_id": client_order_id,
        "qty": int(qty),
        "target": float(target),
        "status": "PENDING",
        "ts": time.time(),
    }

    # ✅ (tùy chọn, khuyên dùng) — seed bộ đếm fill để tránh trừ lặp khi sync history
    STATE.setdefault("sell_fills_applied", {}).setdefault(str(order_id), 0)

    try:
        with open("autotrade_state.json", "w", encoding="utf-8") as f:
            json.dump(STATE, f, ensure_ascii=False, indent=2, default=str)  # 👈 thêm default=str
    except Exception as e:
        logging.warning(f"[SELL_MARK] persist error: {e}")

def sell_clear(sym: str):
    STATE["sell_orders"].pop(sym, None)

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

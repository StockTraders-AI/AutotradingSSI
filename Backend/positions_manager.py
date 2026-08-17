# positions_manager.py
# Quản lý positions.json cho mô hình đa phiên (mỗi lô = 1 dòng).
# - KHÔNG dùng session_id (dùng buy_date để phân biệt lô).
# - t1_no_buy là NGÀY (YYYY-MM-DD) để "hôm đó không làm gì".
# - Tự động đặt t1_no_buy = buy_date + 1 nếu caller không truyền.
# - Cung cấp mark_sold FIFO theo buy_date và tiện ích cho sell loop.

import json, os, logging
from datetime import datetime, date, timedelta
from typing import List, Dict, Optional
from filelock import FileLock

POS_FILE = "positions.json"
LOCK = FileLock(POS_FILE + ".lock", timeout=5)

# ------------------ utils ------------------
def _today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")

def _as_date(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()

def _plus_one_day_str(d: str) -> str:
    return (_as_date(d) + timedelta(days=1)).strftime("%Y-%m-%d")

# ------------------ core i/o ------------------
def load_positions() -> List[Dict]:
    """Đọc toàn bộ danh sách vị thế từ positions.json (mảng dict)."""
    if not os.path.exists(POS_FILE):
        return []
    try:
        with open(POS_FILE, "r", encoding="utf-8") as f:
            rows = json.load(f)
            return rows if isinstance(rows, list) else []
    except Exception as e:
        logging.error(f"[POS] Load error: {e}")
        return []

def save_positions(rows: List[Dict]) -> None:
    """Ghi toàn bộ danh sách vị thế (thread-safe)."""
    with LOCK:
        with open(POS_FILE, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)

# ------------------ CRUD ------------------
def add_position(symbol: str, market: str, qty: int,
                 buy_date: Optional[str] = None,
                 t1_no_buy: Optional[str] = None) -> None:
    buy_date = buy_date or _today_str()
    _ = _as_date(buy_date)
    if t1_no_buy is None:
        t1_no_buy = _plus_one_day_str(buy_date)
    else:
        _ = _as_date(t1_no_buy)

    symbol = (symbol or "").upper()
    market = (market or "HSX").upper()
    qty = int(qty)

    rows = load_positions()

    # ✅ Kiểm tra xem đã có mã + ngày mua này chưa
    for r in rows:
        if r.get("symbol") == symbol and r.get("buy_date") == buy_date:
            logging.info(f"[POS] Skip ADD {symbol} vì đã có buy_date={buy_date}")
            return

    # Nếu chưa có thì thêm mới
    rows.append({
        "symbol": symbol,
        "market": market,
        "buy_qty": qty,
        "qty_remaining": qty,
        "buy_date": buy_date,
        "status": "open",
        "t1_no_buy": t1_no_buy,
    })
    save_positions(rows)
    logging.info(f"[POS] ADD {symbol} x{qty} buy_date={buy_date} t1_no_buy={t1_no_buy}")

def mark_sold_fifo(symbol: str, sell_qty: int) -> None:
    """
    Giảm số lượng còn lại cho SYMBOL theo FIFO (lô cũ trước – sắp theo buy_date tăng dần).
    Khi qty_remaining về 0 -> status='closed'.
    """
    sell_qty = int(sell_qty)
    if sell_qty <= 0:
        return

    rows = load_positions()
    # lọc các lô open của symbol, sắp theo buy_date tăng dần
    targets = sorted(
        [r for r in rows if r.get("status") == "open" and (r.get("symbol") or "").upper() == symbol.upper()],
        key=lambda r: r.get("buy_date", "")
    )

    remaining_to_sell = sell_qty
    for r in targets:
        remain = int(r.get("qty_remaining", 0))
        if remain <= 0:
            continue
        take = min(remain, remaining_to_sell)
        r["qty_remaining"] = remain - take
        remaining_to_sell -= take
        if r["qty_remaining"] == 0:
            r["status"] = "closed"
        if remaining_to_sell == 0:
            break

    save_positions(rows)
    done = sell_qty - remaining_to_sell
    logging.info(f"[POS] SOLD {symbol} FIFO qty={done} (request={sell_qty})")

# ------------------ helpers for sell loop ------------------
def is_no_action_today(pos: Dict, today: Optional[date] = None) -> bool:
    """
    Trả về True nếu hôm nay trùng đúng 't1_no_buy' của lô này -> vòng bán có thể skip sớm.
    """
    t1 = pos.get("t1_no_buy")
    if not t1:
        return False
    today = today or date.today()
    try:
        return _as_date(t1) == today
    except Exception:
        return False
    
def _add_trading_days(start_date: date, days: int) -> date:
    """Cộng ngày giao dịch, bỏ qua Thứ 7 & CN"""
    d = start_date
    added = 0
    while added < days:
        d += timedelta(days=1)
        if d.weekday() < 5:  # 0=Mon, ..., 4=Fri
            added += 1
    return d

def get_due_positions_for_t2_t3(today: Optional[date] = None, subtract_for_t1: bool = True) -> List[Dict]:
    """
    Trả về danh sách các lô đến hạn bán theo T+2/T+3.
    - Bỏ qua thứ 7 và CN (chỉ tính ngày giao dịch thực tế).
    - Nếu subtract_for_t1=True và có t1_no_buy -> skip đúng ngày đó.
    - phase = 'T+2' khi hôm nay trùng _add_trading_days(buy_date, 2)
    - phase = 'T+3' khi hôm nay >= _add_trading_days(buy_date, 3)
    """
    today = today or date.today()
    out: List[Dict] = []

    for r in load_positions():
        if r.get("status") != "open" or int(r.get("qty_remaining", 0)) <= 0:
            continue

        try:
            buy_date = _as_date(r["buy_date"])
        except Exception:
            continue

        t2_date = _add_trading_days(buy_date, 2)
        t3_date = _add_trading_days(buy_date, 3)

        # Nếu hôm nay trùng t1_no_buy → bỏ qua
        if subtract_for_t1 and r.get("t1_no_buy"):
            try:
                if _as_date(r["t1_no_buy"]) == today:
                    logging.info(f"[T2CHECK] Skip {r['symbol']} vì hôm nay là t1_no_buy={r['t1_no_buy']}")
                    continue
            except Exception:
                pass

        if today == t2_date:
            out.append({**r, "phase": "T+2", "force_exit": False})
        elif today >= t3_date:
            out.append({**r, "phase": "T+3", "force_exit": True})

    return out

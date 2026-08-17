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
def add_position(
    symbol: str,
    market: str,
    qty: int,
    buy_date: Optional[str] = None,   # YYYY-MM-DD (mặc định hôm nay)
    t1_no_buy: Optional[str] = None,  # YYYY-MM-DD (mặc định = buy_date + 1)
) -> None:
    """
    Thêm một lô mới (một dòng trong positions.json).
    - symbol, market: mã & sàn (ví dụ HSX)
    - qty: khối lượng mua (qty_remaining sẽ = qty)
    - buy_date: ngày mua (YYYY-MM-DD)
    - t1_no_buy: ngày 'không làm gì' (skip trong T2 sell loop). Nếu None -> auto = buy_date + 1.
    """
    buy_date = buy_date or _today_str()
    # validate & chuẩn hoá
    _ = _as_date(buy_date)
    if t1_no_buy is None:
        t1_no_buy = _plus_one_day_str(buy_date)
    else:
        _ = _as_date(t1_no_buy)

    symbol = (symbol or "").upper()
    market = (market or "HSX").upper()
    qty = int(qty)

    rows = load_positions()
    rows.append({
        "symbol": symbol,
        "market": market,
        "buy_qty": qty,
        "qty_remaining": qty,
        "buy_date": buy_date,
        "status": "open",          # open | closed
        "t1_no_buy": t1_no_buy,    # YYYY-MM-DD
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

def get_due_positions_for_t2_t3(today: Optional[date] = None, subtract_for_t1: bool = True) -> List[Dict]:
    """
    Trả về danh sách các lô ĐẾN HẠN bán theo T+2/T+3.
    - Quy ước: delta = (today - buy_date).days
    - Nếu subtract_for_t1=True và lô có t1_no_buy -> delta -= 1 (để bù cuối tuần/lễ theo ý bạn).
    - phase = 'T+2' khi delta == 2 ; 'T+3' khi delta == 3 (kèm force_exit = True).
    """
    today = today or date.today()
    out: List[Dict] = []
    for r in load_positions():
        if r.get("status") != "open" or int(r.get("qty_remaining", 0)) <= 0:
            continue
        try:
            bd = _as_date(r["buy_date"])
        except Exception:
            continue

        delta = (today - bd).days
        if subtract_for_t1 and r.get("t1_no_buy"):
            try:
                _ = _as_date(r["t1_no_buy"])
                delta -= 1
            except Exception:
                pass

        if delta == 2:
            item = {**r, "phase": "T+2", "force_exit": False}
            out.append(item)
        elif delta == 3:
            item = {**r, "phase": "T+3", "force_exit": True}
            out.append(item)
    return out

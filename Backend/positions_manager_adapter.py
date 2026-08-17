# Backend/positions_manager_adapter.py
from data.repos import insert_position, mark_position_sold, list_positions

def add_position_db(user_id, symbol, qty, buy_price, buy_date, t1_no_buy=0, session_id=None):
    """Thêm vị thế mới vào DB (song song với positions.json cũ)."""
    insert_position(user_id, symbol, qty, buy_price, buy_date, t1_no_buy, session_id)

def mark_sold_db(user_id, pos_id, sell_date, force_exit=False):
    """Đánh dấu vị thế đã bán trong DB."""
    mark_position_sold(user_id, pos_id, sell_date, force_exit)

def load_positions_db(user_id, status=None):
    """Tải danh sách vị thế của user từ DB."""
    return list_positions(user_id, status=status)

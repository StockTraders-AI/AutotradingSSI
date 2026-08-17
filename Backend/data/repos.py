# Backend/data/repos.py
from datetime import datetime
from typing import Optional, List, Dict
from data.db_manager import users_session, trading_session
from data.models_db import Users, Credentials, Positions, TradeLogs, AutotradeState
from sqlalchemy import text
import logging

# ===== users.db =====
def upsert_user(user_id:str, role:str="user", team_lead_id:Optional[str]=None):
    with users_session() as s:
        u = s.get(Users, user_id); now = datetime.now().isoformat()
        if not u:
            s.add(Users(user_id=user_id, role=role, team_lead_id=team_lead_id,
                        autotrade_enabled=0, created_at=now, last_login=now))
        else:
            u.last_login = now
    return True

def upsert_credentials(user_id:str, consumer_id:str, two_factor_type:int, secret_ref:str, ssi_access_token:str):
    logging.warning(f"[CREDS] upsert_credentials CALLED user_id={user_id}")
    logging.warning(f"[CREDS] token nhận vào: {ssi_access_token}")

    with users_session() as s:
        c = s.get(Credentials, user_id)
        if not c:
            logging.warning(f"[CREDS] tạo mới record cho user {user_id}")
            s.add(Credentials(
                user_id=user_id,
                consumer_id=consumer_id,
                two_factor_type=two_factor_type,
                secret_ref=secret_ref,
                ssi_access_token=ssi_access_token
            ))
        else:
            logging.warning(f"[CREDS] update record user {user_id}")
            c.consumer_id = consumer_id
            c.two_factor_type = two_factor_type
            c.secret_ref = secret_ref
            c.ssi_access_token = ssi_access_token
    return True

def set_autotrade_enabled(user_id:str, enabled:int):
    with users_session() as s:
        u = s.get(Users, user_id)
        if not u: return False
        u.autotrade_enabled = int(enabled)
    return True

def list_enabled_users() -> List[str]:
    with users_session() as s:
        return [r.user_id for r in s.query(Users).filter(Users.autotrade_enabled==1).all()]

# ===== trading_data.db =====
def upsert_state(user_id:str, enabled:int=None, last_buy_date:str=None, last_sell_date:str=None):
    with trading_session() as s:
        st = s.get(AutotradeState, user_id)
        now = datetime.now().isoformat()
        if not st:
            s.add(AutotradeState(user_id=user_id,
                                 last_buy_date=last_buy_date, last_sell_date=last_sell_date,
                                 last_update=now))
        else:
            if last_buy_date: st.last_buy_date = last_buy_date
            if last_sell_date: st.last_sell_date = last_sell_date
            st.last_update = now
    return True

def insert_position(user_id:str, ticker:str, qty:int, buy_price:float, buy_date:str,
                    t1_no_buy:int=0, session_id:str=None):
    with trading_session() as s:
        s.add(Positions(user_id=user_id, ticker=ticker, qty=qty, buy_price=buy_price,
                        buy_date=buy_date, status="holding", t1_no_buy=t1_no_buy,
                        session_id=session_id, updated_at=datetime.now().isoformat()))

def mark_position_sold(user_id:str, pos_id:int, sell_date:str, force_exit:bool=False):
    with trading_session() as s:
        p = s.get(Positions, pos_id)
        if p and p.user_id == user_id:
            p.status = "force_exit" if force_exit else "sold"
            p.sell_date = sell_date
            p.updated_at = datetime.now().isoformat()

def list_positions(user_id: str, status: Optional[str] = None):
    with trading_session() as s:
        q = """
            SELECT *
            FROM positions
            WHERE user_id = :uid
        """
        params = {"uid": user_id}
        if status:
            q += " AND status = :status"
            params["status"] = status
        q += " ORDER BY updated_at DESC"
        rows = s.execute(text(q), params).mappings().all()
        return [dict(r) for r in rows]

def add_trade_log(user_id:str, action:str, ticker:str, price:float, qty:int, note:str=""):
    with trading_session() as s:
        s.add(TradeLogs(user_id=user_id, ts=datetime.now().isoformat(),
                        action=action, ticker=ticker, price=price, qty=qty, note=note))

def get_credentials_by_user(user_id: str) -> Optional[Dict]:
    """
    Lấy credentials của user, bao gồm cả ssi_access_token (cực quan trọng).
    """
    try:
        with users_session() as session:
            q = text("""
                SELECT user_id, consumer_id, secret_ref, two_factor_type, ssi_access_token
                FROM credentials
                WHERE user_id = :uid
            """)
            row = session.execute(q, {"uid": user_id}).mappings().first()
            if not row:
                return None

            return {
                "user_id": row["user_id"],
                "consumer_id": row["consumer_id"],
                "secret_ref": row["secret_ref"],
                "two_factor_type": row["two_factor_type"],
                "ssi_access_token": row["ssi_access_token"],   
            }

    except Exception as e:
        print(f"[DB] get_credentials_by_user error: {e}")
        return None

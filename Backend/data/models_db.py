# Backend/data/models_db.py
from sqlalchemy import Column, Integer, String, Text, Float, Index
from data.db_manager import BaseUsers, BaseTrading, engine_users, engine_trading

# ===== users.db =====
class Users(BaseUsers):
    __tablename__ = "users"
    user_id = Column(String, primary_key=True)      # STK SSI
    role = Column(String)                           # super_admin | team_lead | user
    team_lead_id = Column(String)
    autotrade_enabled = Column(Integer, default=1)
    virtual_wallet_limit = Column(Float, default=10000000)   
    created_at = Column(String)
    last_login = Column(String)

class Credentials(BaseUsers):
    __tablename__ = "credentials"
    user_id = Column(String, primary_key=True)
    consumer_id = Column(String)
    two_factor_type = Column(Integer)
    secret_ref = Column(Text)                       # (chứa consumerSecret đã mã hoá / tạm plaintext)
    ssi_access_token = Column(Text)

class AuditLog(BaseUsers):
    __tablename__ = "audit_log"
    id = Column(Integer, primary_key=True, autoincrement=True)
    ts = Column(String); actor_user_id = Column(String)
    action = Column(String); target_user_id = Column(String)
    details = Column(Text)

# ===== trading_data.db =====
class Positions(BaseTrading):
    __tablename__ = "positions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, index=True)
    ticker = Column(String); qty = Column(Integer)
    buy_price = Column(Float)
    buy_date = Column(String); sell_date = Column(String)
    status = Column(String)             # holding | sold | force_exit
    t1_no_buy = Column(Integer)
    session_id = Column(String)
    updated_at = Column(String)
Index("idx_positions_user", Positions.user_id)

class TradeLogs(BaseTrading):
    __tablename__ = "trade_logs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, index=True)
    ts = Column(String); action = Column(String)
    ticker = Column(String); price = Column(Float); qty = Column(Integer)
    note = Column(Text)
Index("idx_logs_user_ts", TradeLogs.user_id, TradeLogs.ts)

class AutotradeState(BaseTrading):
    __tablename__ = "autotrade_state"
    user_id = Column(String, primary_key=True)
    last_buy_date = Column(String)
    last_sell_date = Column(String)
    last_update = Column(String)

def init_schemas():
    BaseUsers.metadata.create_all(bind=engine_users)
    BaseTrading.metadata.create_all(bind=engine_trading)

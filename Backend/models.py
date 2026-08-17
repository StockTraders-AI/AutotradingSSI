# Backend/models.py
from pydantic import BaseModel
from enum import IntEnum
from typing import Optional

# ===== ENUMS =====
class TwoFactorType(IntEnum):
    PIN = 1
    OTP = 2

# ===== REQUEST MODELS =====
class LoginRequest(BaseModel):
    username: str
    password: str

class OtpVerification(BaseModel):
    otp: str
    token: str

class DNSETradeOrder(BaseModel):
    symbol: str
    side: str
    orderType: str
    price: float 
    quantity: int
    loanPackageId: int
    accountNo: str

class SSITradeOrder(BaseModel):
    instrumentID: str
    market: str
    buySell: str # B là Buy, S là Sell
    orderType: str # Loại lệnh (LO, MP, ATC, ATC-MP)
    channelID: str # Kênh đặt lệnh VD: TA (trader API)
    price: float # Giá đặt lệnh: - Nếu loại lệnh là LO -> Giá đặt > 0 - Nếu loại lệnh khác LO -> Giá đặt = 0
    quantity: int # Số lượng đặt lệnh
    account: str # Số tài khoản
    requestID: str # ID đặt lệnh trong ngày. Bắt buộc 8 số random
    stopOrder: bool = False
    stopPrice: float = 0
    stopType: str = ""
    stopStep: float = 0
    profitStep: float = 0
    deviceId: str = ""

# ===== RESPONSE MODELS =====
class TradingSignal(BaseModel):
    ticker: str
    trade: int
    percent: str
    recommendedprice: str
    realprice: str
    datetime: str
    reliability: str

class SSIAccessTokenRequest(BaseModel):
    consumerID: str
    consumerSecret: str
    twoFactorType: str
    code: str
    account: str
    isSave: bool = True

class TradeOrder(BaseModel):
    account: str
    instrumentID: str
    ticker: Optional[str] = None
    market: Optional[str] = None
    buySell: str  # "buy" hoặc "sell"
    orderType: str
    price: float
    quantity: int
    loanPackageId: Optional[int] = None
    stopOrder: Optional[bool] = False  # Không bắt buộc, mặc định là False
    stopPrice: Optional[float] = None  # Không bắt buộc, mặc định là None
    stopType: Optional[str] = ""       # Không bắt buộc, mặc định là chuỗi rỗng
    stopStep: Optional[float] = 0      # Không bắt buộc, mặc định là 0

class AutoTradeToggle(BaseModel):
    enabled: bool

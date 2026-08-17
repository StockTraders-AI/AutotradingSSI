# fcdata_service.py
import time
import httpx
import logging
from config import FCDATA_BASE, FCDATA_ID, FCDATA_SECRET
from datetime import datetime
from helpers import _now_vn

logger = logging.getLogger(__name__)

# ====== GLOBAL CACHE TOKEN ======
_fc_tok = {"v": None, "exp": 0}

# ====== TOKEN ======
async def _fc_token():
    if not _fc_tok["v"] or time.time() >= _fc_tok["exp"]:
        url = f"{FCDATA_BASE}/Market/AccessToken"
        payload = {"consumerID": FCDATA_ID, "consumerSecret": FCDATA_SECRET}
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(url, json=payload)
            r.raise_for_status()
            tok = r.json().get("data", {}).get("accessToken")
            if not tok: raise RuntimeError("no fc token")
            _fc_tok["v"], _fc_tok["exp"] = tok, time.time() + 50*60
    return _fc_tok["v"]

# ====== COMMON FETCH ======
async def _fc_get(path: str, params: dict):
    tok = await _fc_token()
    headers = {"Authorization": f"Bearer {tok}"}
    url = f"{FCDATA_BASE}/{path}"
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.get(url, params=params, headers=headers)
            if r.status_code == 401:
                _fc_tok["v"], _fc_tok["exp"] = None, 0
                tok = await _fc_token()
                headers["Authorization"] = f"Bearer {tok}"
                r = await c.get(url, params=params, headers=headers)
            r.raise_for_status()

            js = r.json()
            return js

    except Exception as e:
        return {"data": []}
    
# ====== HELPER: HOSE ROUND ======
def hose_tick_round(price: float) -> float:
    if price < 10000: step = 10
    elif price < 50000: step = 50
    else: step = 100
    return (int(price) // step) * step

# ====== GET AVERAGE PRICE ======
async def get_average_price(symbol: str) -> float:
    url = "https://stocktraders.vn/service/data/getTotalTradeReal"
    payload = {"TotalTradeRealRequest": {"account": "stocktraders2013"}}

    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(url, json=payload)
            r.raise_for_status()
            js = r.json()
        items = js.get("TotalTradeRealReply", {}).get("stockTotalReals", [])
        if not items:
            logging.warning(f"[AVE_RESULT] {symbol}: Không có dữ liệu từ getTotalTradeReal")
            return 0.0
        for it in items:
            if (it.get("ticker") or "").upper() == symbol.upper():
                high = float(it.get("high") or 0)
                low = float(it.get("low") or 0)
                avg = ((high + low) / 2) * 1000 if high > 0 and low > 0 else 0.0
                logging.info(f"[AVE_RESULT] {symbol}: high={high}, low={low} → avg={avg}")
                return avg
        logging.warning(f"[AVE_RESULT] {symbol}: không tìm thấy trong danh sách stockTotalReals")
        return 0.0
    except Exception as e:
        logging.error(f"[AVE_ERROR] get_average_price({symbol}) -> {e}")
        return 0.0
    
# ====== GET LAST PRICE ======
async def get_last_price(symbol: str) -> float:
    today = _fmt_dmy(_now_vn())
    js = await _fc_get("Market/IntradayOhlc", {
        "pageIndex": 1, "pageSize": 1,
        "symbol": symbol,
        "fromDate": today, "toDate": today,
        "resolution": 1
    })
    rows = js.get("data") or []
    if not rows: return 0.0
    return float(str(rows[-1].get("Close") or rows[-1].get("Value") or "0").replace(",", ""))

def _fmt_dmy(d: datetime) -> str: 
    return d.strftime("%d/%m/%Y")

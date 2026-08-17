# stocktraders_service.py
import logging
import httpx
from models import TradingSignal
from config import *
logger = logging.getLogger(__name__)

# ========== STOCKTRADERS API WRAPPERS ==========
async def get_stock_wave_real():
    url = f"{STOCKTRADERS_BASE_URL}/getStockWaveReal"
    data = {"StockWaveRealRequest": {"account": STOCKTRADERS_ACCOUNT}}
    async with httpx.AsyncClient() as client:
        response = await client.post(url, json=data)
        response.raise_for_status()
        return response.json()

async def get_stock_wave_history():
    url = f"{STOCKTRADERS_BASE_URL}/getStockWave"
    data = {"StockWaveRequest": {"account": STOCKTRADERS_ACCOUNT}}
    async with httpx.AsyncClient() as client:
        response = await client.post(url, json=data)
        response.raise_for_status()
        return response.json()

async def get_noti_branch():
    url = f"{STOCKTRADERS_BASE_URL}/getNotiBranch"
    data = {"NotiBranchRequest": {"account": STOCKTRADERS_ACCOUNT}}
    async with httpx.AsyncClient() as client:
        response = await client.post(url, json=data)
        response.raise_for_status()
        return response.json()

async def get_industry_wave():
    url = f"{STOCKTRADERS_BASE_URL}/getIndustryWave"
    data = {"IndustryWaveRequest": {"account": STOCKTRADERS_ACCOUNT2}}
    async with httpx.AsyncClient() as client:
        response = await client.post(url, json=data)
        response.raise_for_status()
        return response.json()

async def get_trading_signals():
    url = f"{STOCKTRADERS_BASE_URL}/getStockSignal"
    payload = {"StockSignalRequest": {"account": STOCKTRADERS_ACCOUNT}}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.post(url, json=payload)
            r.raise_for_status()
            data = r.json() or {}

        reply = (data.get("StockSignalReply") or {})
        items = reply.get("stockSignals") or []

        out = []
        seen = set()
        for it in items:
            sds = it.get("signalDatas")
            if sds is None:
                continue
            sds = sds if isinstance(sds, list) else [sds]
            for sd in sds:
                if not isinstance(sd, dict):
                    continue
                key = (it.get("ticker"), sd.get("date"))
                if key in seen:
                    continue
                seen.add(key)
                out.append(TradingSignal(
                    ticker=(it.get("ticker") or ""),
                    trade=int(sd.get("trade", 0)),
                    percent=str(sd.get("percent", "")),
                    recommendedprice=str(sd.get("ave", "")),
                    realprice=str(sd.get("price", "")),
                    datetime=str(sd.get("date", "")),
                    reliability=str(sd.get("hold", "")),
                ))
        return out
    except Exception as e:
        print(f"Error getStockSignal: {e}")
        return []

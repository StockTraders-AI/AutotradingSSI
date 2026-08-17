# rsa_utils.py
import re
import base64
from Crypto.PublicKey import RSA
from Crypto.Signature import pkcs1_15
from Crypto.Hash import SHA256
from typing import Optional
import re
import base64
from config import *
import asyncio
from helpers import _today_str_vn
import re
import base64
import logging
import asyncio
from helpers import _today_str_vn

logger = logging.getLogger(__name__)

def parse_xml_rsa_key(xml_base64: str) -> RSA.RsaKey:
    # 1) Giải mã base64 => chuỗi XML
    xml_str = base64.b64decode(xml_base64).decode("utf-8")
    # 2) Hàm phụ để lấy nội dung giữa <tag>...</tag>
    def get_xml_element(text: str, tag: str) -> Optional[str]:
        pattern = f"<{tag}>(.*?)</{tag}>"
        match = re.search(pattern, text, flags=re.DOTALL)
        return match.group(1).strip() if match else None
    # 3) Trích các trường chính
    modulus_b64  = get_xml_element(xml_str, "Modulus")
    exponent_b64 = get_xml_element(xml_str, "Exponent")
    d_b64        = get_xml_element(xml_str, "D")
    p_b64        = get_xml_element(xml_str, "P")
    q_b64        = get_xml_element(xml_str, "Q")
    dp_b64       = get_xml_element(xml_str, "DP")
    dq_b64       = get_xml_element(xml_str, "DQ")
    inverseQ_b64 = get_xml_element(xml_str, "InverseQ")  # Thường q^-1 mod p

    if not (modulus_b64 and exponent_b64 and d_b64):
        raise ValueError("Thiếu <Modulus>, <Exponent> hoặc <D>; không đủ tạo private key RSA.")
    # 4) Decode base64 -> integer
    n = int.from_bytes(base64.b64decode(modulus_b64),  'big')
    e = int.from_bytes(base64.b64decode(exponent_b64), 'big')
    d = int.from_bytes(base64.b64decode(d_b64),        'big')
    # 5) Nếu p, q, dp, dq đều có => tạo full key
    if all([p_b64, q_b64, dp_b64, dq_b64]):
        p  = int.from_bytes(base64.b64decode(p_b64),   'big')
        q  = int.from_bytes(base64.b64decode(q_b64),   'big')
        dp = int.from_bytes(base64.b64decode(dp_b64),  'big')
        dq = int.from_bytes(base64.b64decode(dq_b64),  'big')
        # Tự tính 'u' = p^-1 mod q (thay vì xài <InverseQ> = q^-1 mod p)
        try:
            u = pow(p, -1, q)
        except ValueError as exc:
            raise ValueError(f"Không tính được p^-1 mod q. Có thể p/q sai? Lỗi: {exc}")
        # Tạo full RSA key
        # Chú ý: Thứ tự (n, e, d, p, q, dp, dq, u)
        ('n', 'e', 'd', 'p', 'q', 'u')
        result_RSA = (p * u % q)
        key = RSA.construct((n, e, d, p, q, u))
    else:
        # 6) Nếu chỉ có (n, e, d) => partial key (có thể sign, decrypt chậm)
        key = RSA.construct((n, e, d))
    return key

def sign_data_with_xml_key(xml_base64: str, data: str) -> bytes:
    logging.info("START sign_data_with_xml_key...")
    private_key = parse_xml_rsa_key(xml_base64)
    logging.info(f"Private key: {private_key}")
    # Dùng pkcs1_15 (RSA + SHA256) để ký
    h = SHA256.new(data.encode())
    logging.info(f"Hash: {h}")
    signature = pkcs1_15.new(private_key).sign(h)
    logging.info(f"Signature: {signature}")
    logging.info("END sign_data_with_xml_key.")
    return signature

# ====== ORDER ACTIONS ======
async def cancel_pending_orders(cli, account_no, sym):
    try:
        rs = await cli.get_order_history(account_no, _today_str_vn(), _today_str_vn())
        data = (rs or {}).get("data")
        if not data:
            logging.warning(f"[AUTO-CANCEL] {sym} no data in orderHistory → skip")
            return
        orders = data.get("orderHistories") or []
        pendings = [
            o for o in orders
            if (
                o.get("instrumentID") == sym
                and o.get("buySell") == "S"
                and o.get("orderStatus") in ("W", "A", "Q")  # W=Waiting, A=Accepted, Q=Queued
            )
        ]

        if not pendings:
            logging.info(f"[AUTO-CANCEL] {sym} không có lệnh chờ cần hủy.")
            return

        for o in pendings:
            oid = o.get("orderID")
            px = o.get("price")
            if not oid:
                continue
            logging.info(f"[AUTO-CANCEL] Hủy lệnh chờ {sym} (orderID={oid}, giá={px})")
            try:
                await cli.cancel_order(account_no, oid)
                await asyncio.sleep(0.8)  # chờ SSI xử lý trước khi gửi lệnh mới
            except Exception as ce:
                logging.warning(f"[AUTO-CANCEL] {sym} cancel {oid} lỗi nhỏ: {ce}")
                await asyncio.sleep(1.5)

        # 🔁 Kiểm tra lại để đảm bảo không còn pending
        await asyncio.sleep(1.5)
        confirm = await cli.get_order_history(account_no, _today_str_vn(), _today_str_vn())
        still_pending = [
            o for o in (confirm.get("data", {}).get("orderHistories", []) or [])
            if (
                o.get("instrumentID") == sym
                and o.get("buySell") == "S"
                and o.get("orderStatus") in ("W", "A", "Q")
            )
        ]
        if still_pending:
            logging.warning(f"[AUTO-CANCEL] ⚠️ {sym} vẫn còn {len(still_pending)} lệnh chưa hủy xong → chờ thêm 3s")
            await asyncio.sleep(3)

        logging.info(f"[AUTO-CANCEL] {sym} hoàn tất hủy lệnh chờ.")
    except Exception as e:
        logging.warning(f"[AUTO-CANCEL] {sym} cancel error: {e}")
        await asyncio.sleep(1.5)


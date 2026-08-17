import httpx
import logging
import psutil
import socket
import platform
import uuid
from pathlib import Path
import re
import base64
from Crypto.PublicKey import RSA
from config import *
from cryptography.hazmat.primitives import serialization
from rsa_utils import sign_data_with_xml_key
import json, logging, httpx
from helpers import  _map_market_ssi


class FCTradingClient:
    def __init__(self, base_url, consumer_id, consumer_secret, two_fa_type):
        self.base_url = base_url.rstrip('/')
        self.consumer_id = consumer_id
        self.consumer_secret = consumer_secret
        self.two_fa_type = two_fa_type  # 0: PIN, 1: OTP
        self.access_token = None
        self.device_id = self.get_deviceid()
        self.user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        # Không tải private_key ở đây
        self.private_key = None  # Khởi tạo thành None

    # Phương thức lấy các địa chỉ IP
    def _get_ip_addresses(self, family):
        # Trả về (interface, ipv4, netmask, mac)
        af_link = getattr(psutil, "AF_LINK", None)  # Linux/macOS
        for iface, snics in psutil.net_if_addrs().items():
            mac = None
            ipv4s = []
            for snic in snics:
                if af_link and snic.family == af_link:
                    mac = snic.address
                elif hasattr(socket, "AF_PACKET") and snic.family == socket.AF_PACKET:
                    mac = snic.address
            for snic in snics:
                if snic.family == family:
                    ipv4s.append((snic.address, snic.netmask))
            for ip, mask in ipv4s:
                yield (iface, ip, mask, mac)

    def get_deviceid(self):
        # Ưu tiên interface:MAC; nếu không có, dùng interface:IPv4; cuối cùng: fallback ổn định
        parts = []
        for iface, ip, mask, mac in self._get_ip_addresses(socket.AF_INET):
            if mac:
                parts.append(f"{iface}:{mac}")
            elif ip:
                parts.append(f"{iface}:{ip}")
        if parts:
            return "|".join(parts)

        # Fallback ổn định (host + uuid.getnode), persist vào file để lần sau không đổi
        node = platform.node() or socket.gethostname() or "unknown-host"
        mac_int = uuid.getnode()
        fallback = f"{node}:{mac_int:012x}"
        try:
            p = Path("/app/device_id.txt")
            if p.exists():
                return p.read_text().strip() or fallback
            p.write_text(fallback)
        except Exception:
            pass
        return fallback
    
    def xml_to_pem(self, xml_str: str) -> bytes:
        def get_xml_element(text, tag):
            pattern = f"<{tag}>(.*?)</{tag}>"
            match = re.search(pattern, text)
            return match.group(1).strip() if match else None

        modulus_b64  = get_xml_element(xml_str, "Modulus")
        exponent_b64 = get_xml_element(xml_str, "Exponent")
        d_b64        = get_xml_element(xml_str, "D")
        p_b64        = get_xml_element(xml_str, "P")
        q_b64        = get_xml_element(xml_str, "Q")
        dp_b64       = get_xml_element(xml_str, "DP")
        dq_b64       = get_xml_element(xml_str, "DQ")
        iq_b64       = get_xml_element(xml_str, "InverseQ")

        if not all([modulus_b64, exponent_b64, d_b64]):
            raise ValueError("XML key thiếu Modulus, Exponent hoặc D - không đủ để tạo Private Key.")

        # Decode base64 -> integer
        n = int.from_bytes(base64.b64decode(modulus_b64),  'big')
        e = int.from_bytes(base64.b64decode(exponent_b64), 'big')
        d = int.from_bytes(base64.b64decode(d_b64),        'big')

        if p_b64 and q_b64 and dp_b64 and dq_b64 and iq_b64:
            p  = int.from_bytes(base64.b64decode(p_b64),  'big')
            q  = int.from_bytes(base64.b64decode(q_b64),  'big')
            dp = int.from_bytes(base64.b64decode(dp_b64), 'big')
            dq = int.from_bytes(base64.b64decode(dq_b64), 'big')
            iq = int.from_bytes(base64.b64decode(iq_b64), 'big')
            key = RSA.construct((n, e, d, p, q, dp, dq, iq))
        else:
            # Chỉ có n, e, d => partial key - pycryptodome có thể sign, 
            # nhưng nhiều khi gây lỗi "Invalid RSA component".
            key = RSA.construct((n, e, d))
        return key.exportKey(format="PEM")
    
    def load_private_key(self):
        try:
            content = SSI_PRIVATE_KEY.strip()
            if not content:
                raise Exception("SSI_PRIVATE_KEY is empty.")
            try:
                # 1) Thử load như PEM chuẩn (nếu may mắn)
                private_key = serialization.load_pem_private_key(
                    # content.encode(),
                    content,
                    password=None,
                )
                logging.info("Private key loaded successfully (PEM).")
                return private_key
            except Exception as e_pem:
                # 2) Nếu lỗi => có thể là XML-based => ta parse & convert => load lại
                logging.warning(f"Không load được PEM. Thử parse XML. Lỗi: {e_pem}")

                # a) Loại bỏ header/footer `-----BEGIN PRIVATE KEY-----`...
                content_no_header = content.replace("-----BEGIN PRIVATE KEY-----", "")
                content_no_header = content_no_header.replace("-----END PRIVATE KEY-----", "")
                content_no_header = content_no_header.strip()
                # b) base64 decode => XML
                xml_str = base64.b64decode(content_no_header).decode("utf-8", errors="ignore")
                # c) Convert XML -> PEM
                pem_bytes = self.xml_to_pem(xml_str)
                # d) Load lại bằng cryptography
                private_key = serialization.load_pem_private_key(
                    pem_bytes,
                    password=None
                )
                logging.info("Private key loaded successfully (XML->PEM).")
                return private_key

        except Exception as e:
            logging.error("Error loading private key: %s", e)
            raise

    
    def sign_data(self, data):
        try: 
            logging.info("START Signing data...")
            # Tải private_key nếu chưa có
            # if not self.private_key:
            #     self.private_key = self.load_private_key()
            signature = sign_data_with_xml_key(SSI_PRIVATE_KEY, data)
            # Ký dữ liệu bằng khóa riêng sử dụng RSA với SHA-256
            # signature = self.private_key.sign(
            #     data.encode(),
            #     padding.PKCS1v15(),
            #     hashes.SHA256()
            # )
            logging.info(f"Signature: {signature}")
            # Chuyển đổi chữ ký thành dạng hex
            signature_hex = signature.hex()
            logging.info(f"Signature hex: {signature_hex}")
            logging.info("END SIGNING DATA.")
            return signature_hex
            # return signature
        except Exception as e:
            logging.error(f"Error signing data: {str(e)}")
            return None
        
    async def get_access_token(self, code):
        url = f"{self.base_url}/api/v2/Trading/AccessToken"
        headers = {
            "Content-Type": "application/json"
        }
        payload = {
            "consumerID": self.consumer_id,
            "consumerSecret": self.consumer_secret,
            "code": code,
            "twoFactorType": self.two_fa_type,
            "isSave": True
        }
        async with httpx.AsyncClient() as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
            
            self.access_token = data.get('data', {}).get('accessToken')
            if not self.access_token:
                raise Exception("Không lấy được access token")
            return self.access_token

    async def get_OTP(self):
        url = f"{self.base_url}/api/v2/Trading/GetOTP"
        headers = {
            "Content-Type": "application/json"
        }
        payload = {
            "consumerID": self.consumer_id,
            "consumerSecret": self.consumer_secret,
        }
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
                return data
        except httpx.HTTPStatusError as e:
            logging.error("HTTP Status Error: %s", str(e))
            raise Exception(f"HTTP Status Error: {str(e)}")
        except Exception as e:
            logging.error("Error calling API: %s", str(e))
            raise Exception(f"Error calling API: {str(e)}")        

    async def get_stock_account_balance(self, account):
        url = f"{self.base_url}/api/v2/Trading/cashAcctBal"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }
        params = {
            "account": account
        }
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(url, headers=headers, params=params)
                response.raise_for_status()
                return response.json()
            except httpx.HTTPStatusError as e:
                logging.error("HTTP Status Error: %s", str(e))
                raise
            except Exception as e:
                logging.error("Lỗi khi gọi API: %s", str(e))
                raise

    async def get_stock_position(self, account):
        url = f"{self.base_url}/api/v2/Trading/stockPosition"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }
        params = {
            "account": account
        }
        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=headers, params=params)
            response.raise_for_status()
            return response.json()

    
    async def new_order(self, order_request):
        # URL và headers chuẩn bị cho yêu cầu API
        url = f"{self.base_url}/api/v2/Trading/NewOrder"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
            "DeviceId": self.device_id,
        }
        # Chuyển đổi dữ liệu yêu cầu thành chuỗi JSON
        request_data_json = json.dumps(order_request, separators=(',', ':'))
        # Thêm chữ ký vào header nếu có SSI_PRIVATE_KEY
        if SSI_PRIVATE_KEY.strip():
            try:
                signature = self.sign_data(request_data_json)
                headers["X-Signature"] = signature
            except Exception as e:
                logging.error("Error signing the data: %s", str(e))
                raise Exception("Error signing the data. Please check your SSI_PRIVATE_KEY.")
        else:
            logging.error("SSI_PRIVATE_KEY không được cung cấp. Không thể ký dữ liệu.")
            raise Exception("SSI_PRIVATE_KEY không được cung cấp. Không thể ký dữ liệu.")
        # Gửi yêu cầu tới API
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(url, headers=headers, data=request_data_json)
                logging.info(f"API response: {response.status_code} - {response.text}")
                # Kiểm tra xem phản hồi có lỗi hay không
                response.raise_for_status()  # Nếu trả về lỗi HTTP, sẽ ném ngoại lệ
                # Trả về kết quả phản hồi dưới dạng JSON
                return response.json()
        except httpx.HTTPStatusError as e:
            logging.error(f"HTTP error occurred: {e.response.status_code} - {e.response.text}")
            raise Exception(f"HTTP error occurred: {e.response.status_code} - {e.response.text}")
        except Exception as e:
            logging.error(f"An unexpected error occurred: {str(e)}")
            raise Exception(f"An unexpected error occurred: {str(e)}")

    async def cancel_order_by_id(
        self,
        order_id: str = None,
        client_order_id: str = None,
        account: str = "",
        instrument_id: str = "",
        market: str = ""
    ):
        if not (order_id or client_order_id):
            raise ValueError("Need order_id or client_order_id to cancel")

        url = f"{self.base_url}/api/v2/Trading/CancelOrder"
        # headers: thêm DeviceId
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
            "DeviceId": self.device_id or "",
        }
        # payload huỷ
        payload = {
            "account": account,
            "instrumentID": instrument_id,
            "Market": _map_market_ssi(market),
        }
        if order_id:
            payload["orderId"] = str(order_id)
        if client_order_id:
            payload["clientOrderId"] = str(client_order_id)

        # ký giống NewOrder (ký chuỗi JSON đã nén)
        body = json.dumps(payload, separators=(',', ':'))
        if SSI_PRIVATE_KEY.strip():
            try:
                headers["X-Signature"] = self.sign_data(body)
            except Exception as e:
                logging.error(f"[CANCEL] sign error: {e}")
                raise

        logging.info(f"[CANCEL] headers={headers}")
        logging.info(f"[CANCEL] body={body}")

        async with httpx.AsyncClient() as client:
            r = await client.post(url, headers=headers, data=body)
            logging.info(f"[CANCEL] resp {r.status_code}: {r.text}")
            r.raise_for_status()
            return r.json()

    async def get_order_history(self, account, start_date, end_date):
        url = f"{self.base_url}/api/v2/Trading/orderHistory"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }
        params = {
            "account": account,
            "startDate": start_date,
            "endDate": end_date
        }

        # ✅ Tăng timeout lên 30 giây để tránh ReadTimeout
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.get(url, headers=headers, params=params)
                response.raise_for_status()
                return response.json()
            except httpx.ReadTimeout:
                logging.warning(f"[SSI] Timeout khi gọi get_order_history({account}, {start_date}–{end_date})")
                return {"data": {"orderHistories": []}}

    def get_user_agent(self):
        return self.user_agent

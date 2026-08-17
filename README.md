# Autotrading Final

## Yêu cầu

- Docker Desktop
- Git nếu nhận source qua repository
- Kết nối mạng để Docker tải image và cài dependency lần đầu

## Chạy bằng Docker cho môi trường dev

Từ thư mục root của project:

```powershell
docker compose -f docker-compose.dev.yml up --build
```

Sau khi chạy xong:

- Frontend: http://localhost:8081
- Backend: http://localhost:8888

## Chạy Docker compose bản build

```powershell
docker compose up --build
```

Sau khi chạy:

- Frontend: http://localhost:8081
- Backend: http://localhost:8888

## Entrypoint chính

- Backend: `Backend/app.py`
- Frontend: `fe/src/index.js` import `fe/src/App.js`
- Dockerfile: `Dockerfile`
- Dev compose: `docker-compose.dev.yml`
- Build compose: `docker-compose.yml`

## Cấu hình API frontend

Khi chạy local bằng Docker, frontend nên gọi backend qua:

```text
REACT_APP_API_URL=http://localhost:8888
```

Các file cấu hình frontend hiện có:

- `fe/.env`
- `fe/src/.env`

Nếu frontend không gọi được API, kiểm tra lại `REACT_APP_API_URL` trong các file này.

## Ghi chú vận hành

- Backend chạy port `8888`.
- Frontend chạy port `8081` khi dùng Docker compose.
- Source backend được mount vào container trong `docker-compose.dev.yml`, nên sửa code backend sẽ reload.
- Source frontend được mount vào container trong `docker-compose.dev.yml`, nên sửa code frontend sẽ reload.

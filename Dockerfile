# --------- BUILD FRONTEND ---------
FROM node:14 AS frontend-build
WORKDIR /app/frontend

# 1. COPY package.json trước để cache npm install
COPY fe/package*.json ./
RUN npm install --legacy-peer-deps

# 2. COPY source FE sau để tránh npm install lại mỗi lần sửa code
COPY fe/ .

# 3. Build FE với API url
ARG REACT_APP_API_URL
ENV REACT_APP_API_URL=$REACT_APP_API_URL
ENV NODE_OPTIONS=--max-old-space-size=1024
ENV GENERATE_SOURCEMAP=false

RUN npm run build

# --------- BACKEND RUN + SERVE FE ---------
FROM python:3.9
WORKDIR /app

# 4. Copy FE build sang folder static
COPY --from=frontend-build /app/frontend/build /app/frontend/build

# 5. Cài lib backend: copy requirements trước để cache pip install
COPY Backend/requirements.txt .
RUN pip install --no-cache-dir --timeout=100 -i https://pypi.org/simple -r requirements.txt

# 6. Copy toàn bộ code BE (để tránh rebuild pip mỗi lần sửa code BE)
COPY Backend/ .

# 7. Expose port
EXPOSE 8888

ENV TZ=Asia/Ho_Chi_Minh

# 8. Run FastAPI (nếu app BE của bạn là app.py, nếu main.py thì sửa dòng này)
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8888"]

# Image chỉ chứa phần cần để HỎI ĐÁP: code, tickers.json và data/chunks.jsonl.
# Không chứa PDF, ảnh, kết quả OCR hay key (key truyền lúc chạy bằng --env-file .env).
FROM python:3.13-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py tickers.json docker-entrypoint.sh ./
COPY .streamlit/ .streamlit/
COPY src/ src/
COPY data/chunks.jsonl data/chunks.jsonl

EXPOSE 8501
# Lần đầu (chưa có chỉ mục trong volume data/index) thì dựng chỉ mục, sau đó chạy app
ENTRYPOINT ["sh", "docker-entrypoint.sh"]

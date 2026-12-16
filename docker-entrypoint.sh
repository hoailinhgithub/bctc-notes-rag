#!/bin/sh
set -e
if [ ! -f data/index/chroma.sqlite3 ]; then
  echo "Chưa có chỉ mục: dựng từ data/chunks.jsonl (gọi API embedding một lần)..."
  python -m src.build_index
fi
exec streamlit run app.py --server.port=8501 --server.address=0.0.0.0

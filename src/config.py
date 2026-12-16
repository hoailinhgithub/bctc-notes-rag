"""Cấu hình chung: đường dẫn, công ty, trang cần bỏ, tham số truy hồi."""
import json
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
YEAR = 2025

# PDF đọc thẳng từ Dự án 1 (không chép, không sửa); có thể đổi bằng biến môi trường PDF_DIR
PDF_DIR = Path(os.getenv("PDF_DIR", r"C:\Users\HP\Documents\Chat bot du lieu\data\raw\pdf"))
OCR_DIR = ROOT / "data" / "ocr"
CHUNKS_PATH = ROOT / "data" / "chunks.jsonl"
INDEX_DIR = ROOT / "data" / "index"
CACHE_PATH = ROOT / "data" / "cache" / "llm_cache.jsonl"
TICKERS_PATH = ROOT / "tickers.json"
QUESTIONS_PATH = ROOT / "eval" / "questions.csv"
RESULTS_DIR = ROOT / "eval" / "results"

TICKERS: dict[str, dict] = json.loads(TICKERS_PATH.read_text(encoding="utf-8"))

# Trang của 3 bảng chính (CĐKT, KQKD, LCTT) lấy từ data/processed/pages.csv của Dự án 1.
# Dự án này bỏ các trang đó, chỉ OCR báo cáo kiểm toán + thuyết minh (và vài trang đầu).
MAIN_STATEMENT_PAGES: dict[str, range] = {
    "FPT": range(8, 15),
    "HPG": range(7, 13),
    "VNM": range(7, 14),
    "MWG": range(7, 12),
    "KDH": range(9, 14),
}

# Trang scan nằm ngang (bảng in xoay, chữ chạy từ dưới lên). OCR thẳng các trang này bị lệch nhãn dòng
# (ví dụ MWG tr. 33), nên ảnh được xoay 90° theo chiều kim đồng hồ trước khi OCR.
# Tìm bằng python -m src.find_rotated_pages (so độ dao động mực theo cột/hàng), rồi xem ảnh để xác nhận.
ROTATED_PAGES: dict[str, set[int]] = {
    "HPG": {15, 16, 17, 18, 31, 35, 37, 38, 40, 41, 44, 45, 46, 47},
    "MWG": {28, 31, 33, 34, 44, 45},
}

# Model OpenAI (tên lấy từ python -m src.list_models, không đoán)
CHAT_MODEL = os.getenv("OPENAI_MODEL", "gpt-5.4-mini")
EMBED_MODEL = os.getenv("OPENAI_EMBED_MODEL", "")

# Chia đoạn và truy hồi (theo đề cương)
MAX_CHUNK_CHARS = 1500
TOP_K_EACH = 10   # lấy 10 từ vector + 10 từ BM25
RRF_K = 60        # hằng số k trong công thức RRF
TOP_K_FINAL = 5   # giữ 5 đoạn đưa vào prompt

NO_INFO_ANSWER = "Tài liệu được cung cấp không có thông tin này."

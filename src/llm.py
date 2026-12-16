"""Nơi DUY NHẤT gọi API mô hình: đọc ảnh (OCR), sinh câu trả lời, tạo embedding.

- OCR và embedding: OpenAI. Sinh câu trả lời: OpenAI hoặc Gemini (LLM_PROVIDER), cùng thư viện openai
  vì Gemini có endpoint tương thích OpenAI. Model tên "gemini-..." thì gửi tới Gemini.
- Tắt thử lại của thư viện (max_retries=0, timeout 60 s); tự thử lại 2 lần khi quá tải.
- Hết tiền/hạn mức (insufficient_quota) thì báo ngay, không thử lại.
- Câu trả lời văn bản được cache theo (model, system, prompt) để chạy đánh giá không tốn lại tiền.
"""
import base64
import hashlib
import json
import os
import threading
import time

from openai import OpenAI

from src import config

TIMEOUT_S = 60
RETRY_WAITS = (10, 30)

_client: OpenAI | None = None
_gemini_client: OpenAI | None = None
_cache: dict[str, str] | None = None
_cache_lock = threading.Lock()


class QuotaExceededError(RuntimeError):
    """Hết tiền hoặc hết hạn mức tài khoản OpenAI."""


def get_client() -> OpenAI:
    global _client
    if _client is None:
        if not os.getenv("OPENAI_API_KEY"):
            raise RuntimeError("Thiếu OPENAI_API_KEY trong file .env")
        _client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), timeout=TIMEOUT_S, max_retries=0)
    return _client


def get_gemini_client() -> OpenAI:
    global _gemini_client
    if _gemini_client is None:
        if not os.getenv("GEMINI_API_KEY"):
            raise RuntimeError("LLM_PROVIDER=gemini nhưng thiếu GEMINI_API_KEY trong file .env")
        _gemini_client = OpenAI(api_key=os.getenv("GEMINI_API_KEY"), base_url=config.GEMINI_BASE_URL,
                                timeout=TIMEOUT_S, max_retries=0)
    return _gemini_client


def client_for(model: str) -> OpenAI:
    return get_gemini_client() if model.startswith("gemini") else get_client()


def _with_retry(fn, model: str = ""):
    """Gọi fn(); quá tải/vượt giới hạn mỗi phút thì chờ rồi thử lại, hết tiền thì báo ngay.

    Gemini (gói miễn phí): lỗi 429 thường là hết hạn mức trong ngày, thử lại chỉ tốn thời gian nên báo ngay."""
    last = None
    for wait in (0, *RETRY_WAITS):
        if wait:
            time.sleep(wait)
        try:
            return fn()
        except Exception as exc:
            msg = str(exc)
            if "insufficient_quota" in msg:
                raise QuotaExceededError("Tài khoản OpenAI hết tiền/hạn mức.") from exc
            if model.startswith("gemini") and "429" in msg:
                raise QuotaExceededError("Gemini hết hạn mức (429); đổi LLM_PROVIDER=openai trong .env.") from exc
            if not any(m in msg for m in ("429", "500", "502", "503", "504", "timed out", "Timeout")):
                raise
            last = exc
    raise RuntimeError(f"Mô hình {model or 'OpenAI'} quá tải sau {len(RETRY_WAITS)} lần thử lại: {last}")


def _chat(messages: list[dict], model: str | None = None) -> str:
    model = model or config.CHAT_MODEL
    client = client_for(model)
    resp = _with_retry(lambda: client.chat.completions.create(model=model, messages=messages), model)
    return resp.choices[0].message.content or ""


def read_image(png_bytes: bytes, prompt: str) -> str:
    """Gửi một ảnh trang + prompt, trả về văn bản (dùng cho OCR, không cache vì đã lưu file)."""
    data_url = "data:image/png;base64," + base64.b64encode(png_bytes).decode()
    return _chat([{"role": "user", "content": [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": data_url, "detail": "high"}},
    ]}], config.OCR_MODEL)


def _load_cache() -> dict[str, str]:
    global _cache
    if _cache is None:
        _cache = {}
        if config.CACHE_PATH.exists():
            for line in config.CACHE_PATH.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    entry = json.loads(line)
                    _cache[entry["key"]] = entry["response"]
    return _cache


def chat_cached(system: str, prompt: str, model: str | None = None) -> str:
    """Sinh văn bản; cùng (model, system, prompt) thì lấy lại kết quả cũ trong cache.

    model mặc định là CHAT_MODEL (theo LLM_PROVIDER); truyền model khác khi cần (ví dụ model chấm faithfulness)."""
    model = model or config.CHAT_MODEL
    key = hashlib.sha256(json.dumps([model, system, prompt]).encode()).hexdigest()
    cache = _load_cache()
    if key in cache:
        return cache[key]
    text = _chat([{"role": "system", "content": system}, {"role": "user", "content": prompt}], model)
    with _cache_lock:
        cache[key] = text
        config.CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with config.CACHE_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"key": key, "response": text}, ensure_ascii=False) + "\n")
    return text


def chat_with_tools(messages: list[dict], tools: list[dict], allow_tools: bool = True):
    """Một lượt hội thoại có công cụ (function calling); trả về message của model.

    allow_tools=False buộc model trả lời bằng văn bản (dùng ở lượt cuối của agent)."""
    client = client_for(config.CHAT_MODEL)
    resp = _with_retry(lambda: client.chat.completions.create(
        model=config.CHAT_MODEL, messages=messages, tools=tools,
        tool_choice="auto" if allow_tools else "none"), config.CHAT_MODEL)
    return resp.choices[0].message


def embed(texts: list[str]) -> list[list[float]]:
    """Tạo vector cho danh sách văn bản (gửi theo lô 64 đoạn)."""
    if not config.EMBED_MODEL:
        raise RuntimeError("Thiếu OPENAI_EMBED_MODEL trong .env (xem python -m src.list_models)")
    client = get_client()
    vectors: list[list[float]] = []
    for i in range(0, len(texts), 64):
        batch = texts[i:i + 64]
        resp = _with_retry(lambda: client.embeddings.create(model=config.EMBED_MODEL, input=batch))
        vectors.extend(d.embedding for d in resp.data)
    return vectors

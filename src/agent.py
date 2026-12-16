"""Chế độ agent: LLM tự gọi công cụ tìm kiếm/đọc thuyết minh, tối đa MAX_TOOL_ROUNDS lượt.

Khác pipeline cố định (answer.py) ở chỗ agent có thể:
- hỏi về nhiều công ty trong một câu (gọi search_notes cho từng công ty),
- đọc nguyên một mục (get_section) hoặc xem mục lục (list_sections) khi kết quả tìm kiếm chưa đủ.

Giữ nguyên các rào chắn của pipeline: 5 quy tắc trả lời, câu từ chối cố định, kiểm tra trích dẫn bằng
code (đối chiếu với MỌI đoạn agent đã đọc). Không dùng LangChain: vòng lặp viết tay bằng function calling.

Chạy: python -m src.agent "Vay ngắn hạn của Vinamilk và Thế Giới Di Động, bên nào lớn hơn?"
"""
import hashlib
import json
import sys

from src import config
from src.answer import SYSTEM_PROMPT, check_citations, source_label
from src.build_index import load_chunks
from src.llm import chat_with_tools
from src.retrieve import detect_ticker, retrieve

MAX_TOOL_ROUNDS = 4        # tối đa 4 lượt gọi công cụ, lượt sau đó buộc phải trả lời
MAX_SECTION_CHARS = 8000   # get_section trả tối đa ~8.000 ký tự để prompt không phình quá lớn
AGENT_CACHE_PATH = config.ROOT / "data" / "cache" / "agent_cache.jsonl"

AGENT_SYSTEM_PROMPT = SYSTEM_PROMPT + f"""

Bạn có công cụ để tìm thông tin trong BCTC hợp nhất {config.YEAR} của: {", ".join(config.TICKERS)}.
- Luôn gọi công cụ để lấy NGUỒN trước khi trả lời; NGUỒN là nội dung công cụ trả về.
- Câu hỏi về nhiều công ty: tìm riêng cho từng công ty.
- Nếu kết quả tìm kiếm chưa đủ, có thể đọc nguyên một mục (get_section) hoặc xem mục lục (list_sections).
- Nếu NGUỒN dẫn chiếu sang "Thuyết minh N" và câu hỏi cần nội dung đó, gọi get_section để đọc mục N
  thay vì suy đoán nội dung của nó.
- Mỗi trích dẫn phải trỏ tới đúng nguồn chứa ý đó; không trích một nguồn cho ý nằm ở nguồn khác.
- Được so sánh lớn hơn/nhỏ hơn giữa các số trong NGUỒN, nhưng không tự tính chênh lệch hay tỷ lệ."""

TICKER_PARAM = {"type": "string", "enum": list(config.TICKERS), "description": "Mã công ty"}
TOOLS = [
    {"type": "function", "function": {
        "name": "search_notes",
        "description": "Tìm 5 đoạn liên quan nhất trong báo cáo kiểm toán và thuyết minh của một công ty "
                       "(truy hồi lai vector + BM25).",
        "parameters": {"type": "object", "properties": {
            "ticker": TICKER_PARAM,
            "query": {"type": "string", "description": "Câu truy vấn tiếng Việt"}},
            "required": ["ticker", "query"]}}},
    {"type": "function", "function": {
        "name": "get_section",
        "description": "Đọc nguyên văn một mục thuyết minh. Mục 0 là báo cáo kiểm toán độc lập; "
                       "VNM đánh số dạng 'V.15'.",
        "parameters": {"type": "object", "properties": {
            "ticker": TICKER_PARAM,
            "section_no": {"type": "string", "description": "Số mục, ví dụ '0', '24', 'IV.7'"}},
            "required": ["ticker", "section_no"]}}},
    {"type": "function", "function": {
        "name": "list_sections",
        "description": "Liệt kê số mục và tên mục thuyết minh của một công ty.",
        "parameters": {"type": "object", "properties": {"ticker": TICKER_PARAM}, "required": ["ticker"]}}},
]

_chunks_by_section: dict[tuple[str, str], list[dict]] | None = None


def _sections() -> dict[tuple[str, str], list[dict]]:
    """(mã, số mục) -> các đoạn của mục đó, theo thứ tự trong tài liệu (nạp một lần)."""
    global _chunks_by_section
    if _chunks_by_section is None:
        _chunks_by_section = {}
        for c in load_chunks():
            _chunks_by_section.setdefault((c["ticker"], c["section_no"]), []).append(c)
    return _chunks_by_section


def format_chunks(chunks: list[dict]) -> str:
    """Định dạng đoạn trả cho model giống phần NGUỒN của pipeline: nhãn trích dẫn + nội dung."""
    return "\n\n".join(f"--- NGUỒN {source_label(c)} ---\n{c['text']}" for c in chunks)


def run_tool(name: str, args: dict) -> tuple[str, list[dict]]:
    """Chạy một công cụ. Trả về (văn bản gửi lại model, các đoạn đã đọc để kiểm tra trích dẫn)."""
    ticker = args.get("ticker")
    if ticker not in config.TICKERS:
        return f"Lỗi: mã {ticker!r} không có trong hệ thống.", []
    if name == "search_notes":
        chunks = retrieve(args.get("query", ""), ticker)
        return format_chunks(chunks), chunks
    if name == "get_section":
        chunks = _sections().get((ticker, str(args.get("section_no", "")).strip()), [])
        if not chunks:
            return "Không có mục này. Gọi list_sections để xem các mục.", []
        kept, total = [], 0
        for c in chunks:  # cắt bớt mục quá dài, giữ các đoạn đầu
            if kept and total + len(c["text"]) > MAX_SECTION_CHARS:
                break
            kept.append(c)
            total += len(c["text"])
        note = "" if len(kept) == len(chunks) else f"\n\n(Đã cắt: hiện {len(kept)}/{len(chunks)} đoạn của mục.)"
        return format_chunks(kept) + note, kept
    if name == "list_sections":
        rows = [f"Mục {no}: {cs[0]['section_title']} (tr. {cs[0]['page_start']}-{cs[-1]['page_end']})"
                for (t, no), cs in _sections().items() if t == ticker]
        return "\n".join(rows), []
    return f"Lỗi: không có công cụ {name!r}.", []


def _cache_key(question: str) -> str:
    """Khóa cache gồm cả cấu hình truy hồi: đổi cách truy hồi thì kết quả công cụ đổi, không được dùng cache cũ."""
    retrieval = [config.EMBED_MODEL, config.TOP_K_EACH, config.RRF_K, config.TOP_K_FINAL, config.USE_ROUTING,
                 config.CHUNKS_PATH.stat().st_mtime]
    return hashlib.sha256(json.dumps([config.CHAT_MODEL, AGENT_SYSTEM_PROMPT, question, retrieval]).encode()).hexdigest()


def _load_cached(key: str) -> dict | None:
    if AGENT_CACHE_PATH.exists():
        for line in AGENT_CACHE_PATH.read_text(encoding="utf-8").splitlines():
            entry = json.loads(line)
            if entry["key"] == key:
                return entry["result"]
    return None


def agent_answer(question: str) -> dict:
    """Trả về dict cùng dạng answer_question() của pipeline, thêm 'trace' (các lượt gọi công cụ)."""
    tickers = detect_ticker(question)
    if not tickers:  # giống pipeline: không nhận ra công ty thì hỏi lại, không để model tự đoán
        names = ", ".join(f"{t} ({v['aliases'][0]})" for t, v in config.TICKERS.items())
        return {"status": "ask_company", "answer": f"Bạn đang hỏi về công ty nào? Hệ thống có: {names}.",
                "chunks": [], "valid": [], "invalid": [], "refused": False, "missing_citation": False,
                "trace": []}

    key = _cache_key(question)
    cached = _load_cached(key)
    if cached:
        by_id = {c["id"]: c for c in load_chunks()}
        return {**cached, "chunks": [by_id[i] for i in cached["chunk_ids"]]}

    messages = [{"role": "system", "content": AGENT_SYSTEM_PROMPT},
                {"role": "user", "content": f"{question}\n\n(Công ty nhận ra trong câu hỏi: {', '.join(tickers)})"}]
    seen: dict[str, dict] = {}  # mọi đoạn agent đã đọc, theo id
    trace: list[str] = []
    text = ""
    for round_no in range(MAX_TOOL_ROUNDS + 1):
        # Lượt cuối không cho gọi công cụ nữa: buộc model trả lời với những gì đã có
        msg = chat_with_tools(messages, TOOLS, allow_tools=round_no < MAX_TOOL_ROUNDS)
        if not msg.tool_calls:
            text = (msg.content or "").strip()
            break
        messages.append({"role": "assistant", "content": msg.content or "",
                         "tool_calls": [tc.model_dump() for tc in msg.tool_calls]})
        for tc in msg.tool_calls:
            args = json.loads(tc.function.arguments or "{}")
            output, chunks = run_tool(tc.function.name, args)
            seen.update({c["id"]: c for c in chunks})
            trace.append(f"{tc.function.name}({', '.join(f'{k}={v!r}' for k, v in args.items())})")
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": output})

    chunks = list(seen.values())
    valid, invalid = check_citations(text, chunks)
    refused = config.NO_INFO_ANSWER.rstrip(".") in text
    result = {"status": "ok", "answer": text, "valid": valid, "invalid": invalid, "refused": refused,
              "missing_citation": not refused and not valid and not invalid, "trace": trace,
              "chunk_ids": [c["id"] for c in chunks]}
    AGENT_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with AGENT_CACHE_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"key": key, "result": result}, ensure_ascii=False) + "\n")
    return {**result, "chunks": chunks}


def main() -> None:
    question = " ".join(sys.argv[1:]) or "Vay ngắn hạn của Vinamilk và Thế Giới Di Động, bên nào lớn hơn?"
    result = agent_answer(question)
    print(f"Câu hỏi: {question}\n")
    for step in result["trace"]:
        print("  công cụ:", step)
    print(f"\n{result['answer']}\n")
    print(f"Đã đọc {len(result['chunks'])} đoạn; trích dẫn hợp lệ: {len(result['valid'])}, "
          f"không khớp: {result['invalid']}")


if __name__ == "__main__":
    main()

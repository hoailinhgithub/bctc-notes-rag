"""Sinh câu trả lời từ 5 đoạn nguồn và kiểm tra trích dẫn bằng code.

Chạy: python -m src.answer "Công ty kiểm toán của HPG là ai?"
"""
import re
import sys

from src import config
from src.llm import chat_cached
from src.retrieve import detect_ticker, retrieve

SYSTEM_PROMPT = f"""Bạn là trợ lý đọc báo cáo tài chính (BCTC) hợp nhất của doanh nghiệp Việt Nam.
Trả lời câu hỏi theo đúng 5 quy tắc:
1. Chỉ dùng thông tin trong phần NGUỒN bên dưới; không dùng kiến thức bên ngoài.
2. Mỗi câu khẳng định phải kết thúc bằng trích dẫn đúng dạng [MÃ, Mục N, tr. X], lấy MÃ, N, X từ nhãn
   của nguồn đã dùng (X là một số trang nằm trong khoảng trang của nguồn đó).
3. Nếu NGUỒN không có thông tin để trả lời, trả lời đúng một câu: "{config.NO_INFO_ANSWER}"
4. Giữ nguyên con số và đơn vị như trong nguồn; không tự cộng, trừ, quy đổi hay tính tỷ lệ.
5. Viết tiếng Việt, tối đa 150 từ; không đưa ra khuyến nghị hay tư vấn đầu tư."""

# [FPT, Mục 5, tr. 20], [VNM, Mục V.15, tr. 40] hoặc khoảng trang [MWG, Mục 24, tr. 33-34]
CITATION = re.compile(r"\[([A-Z]{3}),\s*Mục\s*([IVX]+\.\d+|[IVX]+|\d+),\s*tr\.\s*(\d+)(?:\s*[-–]\s*(\d+))?\]")


def source_label(chunk: dict) -> str:
    pages = (str(chunk["page_start"]) if chunk["page_start"] == chunk["page_end"]
             else f"{chunk['page_start']}-{chunk['page_end']}")
    return f"[{chunk['ticker']}, Mục {chunk['section_no']}, tr. {pages}]"


def build_prompt(question: str, chunks: list[dict]) -> str:
    sources = "\n\n".join(f"--- NGUỒN {i} {source_label(c)} ---\n{c['text']}" for i, c in enumerate(chunks, 1))
    return f"NGUỒN:\n{sources}\n\nCÂU HỎI: {question}"


def check_citations(answer: str, chunks: list[dict]) -> tuple[list[str], list[str]]:
    """Tách trích dẫn trong câu trả lời thành (hợp lệ, không hợp lệ).

    Hợp lệ khi khớp một đoạn nguồn: cùng mã, cùng mục, và trang (hoặc cả hai đầu của khoảng trang)
    nằm trong khoảng trang của đoạn."""
    valid, invalid = [], []
    for m in CITATION.finditer(answer):
        ticker, section = m.group(1), m.group(2)
        first, last = int(m.group(3)), int(m.group(4) or m.group(3))
        ok = any(c["ticker"] == ticker and c["section_no"] == section
                 and c["page_start"] <= first <= last <= c["page_end"] for c in chunks)
        (valid if ok else invalid).append(m.group(0))
    return valid, invalid


def answer_question(question: str) -> dict:
    """Trả về dict: status ('ok' | 'ask_company'), answer, chunks, valid/invalid citations, refused."""
    tickers = detect_ticker(question)
    if len(tickers) != 1:
        names = ", ".join(f"{t} ({v['aliases'][0]})" for t, v in config.TICKERS.items())
        msg = ("Câu hỏi nhắc tới nhiều công ty; vui lòng hỏi từng công ty một." if tickers else
               f"Bạn đang hỏi về công ty nào? Hệ thống có BCTC hợp nhất {config.YEAR} của: {names}.")
        return {"status": "ask_company", "answer": msg, "chunks": [], "valid": [], "invalid": [],
                "refused": False, "ticker": None}
    chunks = retrieve(question, tickers[0])
    try:
        text = chat_cached(SYSTEM_PROMPT, build_prompt(question, chunks)).strip()
    except Exception as exc:  # không gọi được model trả lời: vẫn đưa người dùng các đoạn nguồn liên quan nhất
        return {"status": "llm_error", "answer": f"Không gọi được mô hình trả lời ({exc}). "
                "Dưới đây là các đoạn liên quan nhất để bạn tự đọc.", "chunks": chunks, "valid": [],
                "invalid": [], "refused": False, "ticker": tickers[0], "missing_citation": False}
    valid, invalid = check_citations(text, chunks)
    refused = config.NO_INFO_ANSWER.rstrip(".") in text
    return {"status": "ok", "answer": text, "chunks": chunks, "valid": valid, "invalid": invalid,
            "refused": refused, "ticker": tickers[0],
            # Có câu khẳng định mà không có trích dẫn nào cũng là dấu hiệu cần cảnh báo
            "missing_citation": not refused and not valid and not invalid}


def main() -> None:
    question = " ".join(sys.argv[1:]) or "Công ty kiểm toán của HPG là ai?"
    result = answer_question(question)
    print(f"Câu hỏi: {question}\n\n{result['answer']}\n")
    for c in result["chunks"]:
        print("  nguồn:", source_label(c), c["section_title"][:60])
    print(f"Trích dẫn hợp lệ: {len(result['valid'])}, không khớp nguồn: {result['invalid']}")


if __name__ == "__main__":
    main()

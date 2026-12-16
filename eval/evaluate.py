"""Đánh giá pipeline cố định và agent trên cùng bộ câu hỏi (đáp án lấy từ đọc PDF).

Bộ câu hỏi:
- eval/questions.csv: 15 câu một công ty (3 ý kiến kiểm toán, 3 chính sách, 6 khoản mục, 3 ngoài tài liệu).
- eval/questions_multi.csv: câu so sánh hai công ty; gold dạng "MWG:33|VNM:47".

Tự động:
- Recall@5 (pipeline) / Recall (agent): câu có trong tài liệu được tính "trúng" khi các đoạn hệ thống đã
  đọc chứa trang đáp án của MỌI công ty trong gold. Agent có thể đọc hơn 5 đoạn (nhiều lượt công cụ),
  nên so sánh hai chế độ phải kèm số đoạn trung bình đã đọc.
- Tỷ lệ từ chối đúng / từ chối nhầm, số trích dẫn không khớp nguồn.
Chấm tay: eval/results/answers_to_grade[_agent].csv, cột grade để trống (Đúng / Một phần / Sai).

Chạy: python -m eval.evaluate                (pipeline)
      python -m eval.evaluate --mode agent   (câu trả lời được cache, chạy lại không tốn thêm)
"""
import argparse
import csv
import time

from src import config
from src.agent import agent_answer
from src.answer import answer_question, source_label

MULTI_PATH = config.ROOT / "eval" / "questions_multi.csv"


def parse_pages(text: str) -> set[int]:
    """'20;21' hoặc '20-22' -> {20, 21, 22}."""
    pages: set[int] = set()
    for part in text.replace(",", ";").split(";"):
        part = part.strip()
        if part:
            a, _, b = part.partition("-")
            pages.update(range(int(a), int(b or a) + 1))
    return pages


def load_questions() -> list[dict]:
    """Gộp hai file về một dạng: gold = {mã: tập trang}, group = 'single' | 'multi'."""
    rows = []
    for r in csv.DictReader(config.QUESTIONS_PATH.open(encoding="utf-8-sig")):
        gold = {r["ticker"]: parse_pages(r["gold_pages"])} if r["answerable"].strip() == "1" else {}
        rows.append({**r, "group": "single", "gold": gold, "gold_section": r["gold_section_no"].strip()})
    if MULTI_PATH.exists():
        for r in csv.DictReader(MULTI_PATH.open(encoding="utf-8-sig")):
            gold = {}
            for pair in r["gold"].split("|"):
                ticker, _, pages = pair.partition(":")
                gold[ticker.strip()] = parse_pages(pages)
            rows.append({**r, "ticker": r["tickers"], "group": "multi", "gold": gold, "gold_section": ""})
    return rows


def hit_gold(chunks: list[dict], gold: dict[str, set[int]]) -> bool:
    """Trúng khi với mỗi công ty trong gold, có ít nhất một đoạn đã đọc chứa trang đáp án."""
    return all(any(c["ticker"] == t and pages & set(range(c["page_start"], c["page_end"] + 1)) for c in chunks)
               for t, pages in gold.items())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["pipeline", "agent"], default="pipeline")
    args = parser.parse_args()
    ask = agent_answer if args.mode == "agent" else answer_question

    start = time.time()
    stats = {g: {"n_ans": 0, "hits": 0, "n_unans": 0, "good_ref": 0, "bad_ref": 0, "chunks": 0}
             for g in ("single", "multi")}
    invalid_cites = 0
    api_errors = []  # câu không gọi được model trả lời: báo riêng, không tính vào chỉ số
    out_rows = []
    for row in load_questions():
        result = ask(row["question"])
        chunks, s = result["chunks"], stats[row["group"]]
        answerable = row["answerable"].strip() == "1"
        hit = None
        if result["status"] == "llm_error":
            api_errors.append(row["question"])
        elif answerable:
            hit = hit_gold(chunks, row["gold"])
            s["n_ans"] += 1
            s["hits"] += hit
            s["bad_ref"] += result["refused"]
            s["chunks"] += len(chunks)
        else:
            s["n_unans"] += 1
            s["good_ref"] += result["refused"]
        invalid_cites += len(result["invalid"])
        out_rows.append({
            "group": row["group"], "question": row["question"], "ticker": row["ticker"],
            "answerable": row["answerable"], "expected_answer": row["expected_answer"],
            "answer": result["answer"], "hit_gold_page": hit, "n_chunks_read": len(chunks),
            "refused": result["refused"], "invalid_citations": " ".join(result["invalid"]),
            "tools": " -> ".join(result.get("trace", [])),
            "sources": " ".join(source_label(c) for c in chunks), "grade": ""})
        mark = "-" if hit is None else ("trúng" if hit else "TRƯỢT")
        kind = "từ chối" if result["refused"] else ("hỏi lại" if result["status"] == "ask_company" else "trả lời")
        print(f"[{mark:>5}] {kind:<7} {len(chunks):>2} đoạn  {row['question'][:65]}")

    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    suffix = ("" if args.mode == "pipeline" else "_agent") + \
        ("" if config.LLM_PROVIDER == "openai" else f"_{config.LLM_PROVIDER}")  # không ghi đè kết quả OpenAI
    out_path = config.RESULTS_DIR / f"answers_to_grade{suffix}.csv"
    with out_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(out_rows[0]))
        writer.writeheader()
        writer.writerows(out_rows)

    print(f"\nChế độ: {args.mode}")
    for group, label in (("single", "Câu một công ty"), ("multi", "Câu hai công ty")):
        s = stats[group]
        if not s["n_ans"] and not s["n_unans"]:
            continue
        avg = s["chunks"] / max(s["n_ans"], 1)
        print(f"{label}: trúng trang đáp án {s['hits']}/{s['n_ans']} (đọc TB {avg:.1f} đoạn); "
              f"từ chối nhầm {s['bad_ref']}/{s['n_ans']}"
              + (f"; từ chối đúng {s['good_ref']}/{s['n_unans']}" if s["n_unans"] else ""))
    print(f"Trích dẫn không khớp nguồn: {invalid_cites}")
    if api_errors:
        print(f"Lỗi API, không tính ({len(api_errors)} câu): " + "; ".join(q[:50] for q in api_errors))
    print(f"File để chấm tay: {out_path.relative_to(config.ROOT)} ({time.time() - start:.0f} giây)")


if __name__ == "__main__":
    main()

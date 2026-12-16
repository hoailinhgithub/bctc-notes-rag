"""Đánh giá trên eval/questions.csv (15 câu, đáp án lấy từ đọc PDF).

Tự động:
- Recall@5: với câu có trong tài liệu, ít nhất 1 trong 5 đoạn lấy về chứa trang đáp án (gold_pages)
  -> trúng. Báo thêm tỷ lệ trúng đúng mục (gold_section_no) để tham khảo.
- Tỷ lệ từ chối đúng: câu không có trong tài liệu mà hệ thống trả đúng câu từ chối.
- Từ chối nhầm: câu có trong tài liệu mà hệ thống lại từ chối.
Chấm tay: ghi eval/results/answers_to_grade.csv, cột grade để trống cho người chấm (Đúng/Sai/Một phần).

Chạy: python -m eval.evaluate   (câu trả lời LLM được cache, chạy lại không tốn thêm)
"""
import csv
import time

from src import config
from src.answer import answer_question, source_label


def parse_pages(text: str) -> set[int]:
    """'20;21' hoặc '20-22' -> {20, 21, 22}."""
    pages: set[int] = set()
    for part in text.replace(",", ";").split(";"):
        part = part.strip()
        if part:
            a, _, b = part.partition("-")
            pages.update(range(int(a), int(b or a) + 1))
    return pages


def main() -> None:
    start = time.time()
    rows = list(csv.DictReader(config.QUESTIONS_PATH.open(encoding="utf-8-sig")))
    page_hits = section_hits = n_answerable = 0
    correct_refusals = n_unanswerable = false_refusals = invalid_cites = 0
    out_rows = []
    for row in rows:
        result = answer_question(row["question"])
        chunks = result["chunks"]
        answerable = row["answerable"].strip() == "1"
        hit_page = hit_section = None
        if answerable:
            n_answerable += 1
            gold = parse_pages(row["gold_pages"])
            hit_page = any(c["ticker"] == row["ticker"] and gold & set(range(c["page_start"], c["page_end"] + 1))
                           for c in chunks)
            hit_section = any(c["ticker"] == row["ticker"] and c["section_no"] == row["gold_section_no"].strip()
                              for c in chunks)
            page_hits += hit_page
            section_hits += hit_section
            false_refusals += result["refused"]
        else:
            n_unanswerable += 1
            correct_refusals += result["refused"]
        invalid_cites += len(result["invalid"])
        out_rows.append({
            "question": row["question"], "ticker": row["ticker"], "answerable": row["answerable"],
            "expected_answer": row["expected_answer"], "answer": result["answer"],
            "hit_gold_page": hit_page, "hit_gold_section": hit_section, "refused": result["refused"],
            "invalid_citations": " ".join(result["invalid"]),
            "sources": " ".join(source_label(c) for c in chunks), "grade": ""})
        mark = "-" if hit_page is None else ("trúng" if hit_page else "TRƯỢT")
        print(f"[{mark:>5}] {'từ chối' if result['refused'] else 'trả lời':<7} {row['question'][:70]}")

    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = config.RESULTS_DIR / "answers_to_grade.csv"
    with out_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(out_rows[0]))
        writer.writeheader()
        writer.writerows(out_rows)

    print(f"\nRecall@5 (trúng trang đáp án): {page_hits}/{n_answerable}")
    print(f"Trúng đúng mục (tham khảo):    {section_hits}/{n_answerable}")
    print(f"Từ chối đúng câu ngoài tài liệu: {correct_refusals}/{n_unanswerable}")
    print(f"Từ chối nhầm câu có trong tài liệu: {false_refusals}/{n_answerable}")
    print(f"Trích dẫn không khớp nguồn: {invalid_cites}")
    print(f"File để chấm tay: {out_path.relative_to(config.ROOT)} ({time.time() - start:.0f} giây)")


if __name__ == "__main__":
    main()

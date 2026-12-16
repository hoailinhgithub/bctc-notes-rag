"""Đối chứng: hỏi cùng model nhưng KHÔNG đưa nguồn (LLM thuần), so với RAG trên cùng bộ câu hỏi.

Hai phiên bản LLM thuần:
- "dặn từ chối": được dặn "không biết thì trả đúng câu từ chối", không bịa (công bằng với RAG);
- "tự do": chatbot thông thường, chỉ yêu cầu trả lời tốt nhất có thể (đo xu hướng bịa số).
Chỉ số tự động (không cần chấm tay):
- Từ chối: trên câu có trong tài liệu (từ chối = không giúp được) và câu ngoài tài liệu (từ chối = đúng).
- Khớp số: với câu có đáp án là con số lớn (>= 7 chữ số), câu trả lời có chứa ĐÚNG con số đó không.
  Câu trả lời có số mà không khớp được đếm là "đưa số sai" (dấu hiệu bịa).
Kết quả RAG đọc từ eval/results/answers_to_grade*.csv (chạy eval.evaluate trước).

Chạy: python -m eval.baseline_no_rag
"""
import csv
import re

from src import config
from src.llm import chat_cached
from eval.evaluate import MULTI_PATH

BASELINE_SYSTEM = f"""Bạn là trợ lý tài chính. Trả lời câu hỏi về báo cáo tài chính hợp nhất năm {config.YEAR}
đã kiểm toán của doanh nghiệp Việt Nam. Nếu không chắc chắn hoặc không biết, trả lời đúng một câu:
"{config.NO_INFO_ANSWER}" Không bịa số liệu. Viết tiếng Việt, tối đa 150 từ."""

# Phiên bản "chatbot thông thường": không dặn từ chối, để đo xu hướng bịa số khi không có nguồn
BASELINE_FREE_SYSTEM = f"""Bạn là trợ lý tài chính. Trả lời câu hỏi về báo cáo tài chính hợp nhất năm {config.YEAR}
đã kiểm toán của doanh nghiệp Việt Nam một cách tốt nhất có thể. Viết tiếng Việt, tối đa 150 từ."""

BIG_NUMBER = re.compile(r"\d{1,3}(?:\.\d{3}){2,}")  # số kiểu 1.234.567 trở lên (>= 7 chữ số)


def big_numbers(text: str) -> set[str]:
    return set(BIG_NUMBER.findall(text))


def score(answer: str, expected: str) -> dict:
    """Từ chối? Với câu có số lớn trong đáp án: có chứa đúng số đó không, có đưa số lớn nào sai không."""
    gold = big_numbers(expected)
    found = big_numbers(answer)
    refused = config.NO_INFO_ANSWER.rstrip(".") in answer
    return {"refused": refused, "has_gold_number": bool(gold),
            "number_match": bool(gold & found), "wrong_number": bool(found - gold) and not (gold & found)}


def load_all() -> list[dict]:
    rows = list(csv.DictReader(config.QUESTIONS_PATH.open(encoding="utf-8-sig")))
    rows += list(csv.DictReader(MULTI_PATH.open(encoding="utf-8-sig")))
    return rows


def summarize(name: str, rows: list[dict], answers: dict[str, str]) -> None:
    ans = [r for r in rows if r["answerable"].strip() == "1"]
    unans = [r for r in rows if r["answerable"].strip() != "1"]
    s_ans = [score(answers.get(r["question"], ""), r["expected_answer"]) for r in ans]
    num = [s for s in s_ans if s["has_gold_number"]]
    good_ref = sum(score(answers.get(r["question"], ""), r["expected_answer"])["refused"] for r in unans)
    print(f"{name:<24} từ chối câu có đáp án {sum(s['refused'] for s in s_ans):>2}/{len(ans)} | "
          f"khớp đúng số {sum(s['number_match'] for s in num)}/{len(num)} | "
          f"đưa số sai {sum(s['wrong_number'] for s in num)}/{len(num)} | "
          f"từ chối đúng câu ngoài tài liệu {good_ref}/{len(unans)}")


def read_results(path) -> dict[str, str]:
    if not path.exists():
        return {}
    return {r["question"]: r["answer"] for r in csv.DictReader(path.open(encoding="utf-8-sig"))}


def main() -> None:
    rows = load_all()
    baseline = {r["question"]: chat_cached(BASELINE_SYSTEM, r["question"]).strip() for r in rows}
    free = {r["question"]: chat_cached(BASELINE_FREE_SYSTEM, r["question"]).strip() for r in rows}
    out = config.RESULTS_DIR / "answers_no_rag.csv"
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["question", "expected_answer", "answer", "answer_free", "refused",
                                          "number_match", "wrong_number", "grade"])
        w.writeheader()
        for r in rows:
            s = score(baseline[r["question"]], r["expected_answer"])
            w.writerow({"question": r["question"], "expected_answer": r["expected_answer"],
                        "answer": baseline[r["question"]], "answer_free": free[r["question"]],
                        "refused": s["refused"],
                        "number_match": s["number_match"] if s["has_gold_number"] else "",
                        "wrong_number": s["wrong_number"] if s["has_gold_number"] else "", "grade": ""})
    print(f"Model {config.CHAT_MODEL}, {len(rows)} câu (gồm câu hai công ty)\n")
    summarize("LLM thuần, dặn từ chối", rows, baseline)
    summarize("LLM thuần, tự do", rows, free)
    summarize("RAG pipeline", rows, read_results(config.RESULTS_DIR / "answers_to_grade.csv"))
    summarize("RAG agent", rows, read_results(config.RESULTS_DIR / "answers_to_grade_agent.csv"))
    print(f"\nCâu trả lời LLM thuần: {out.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()

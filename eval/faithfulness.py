"""Kiểm tra độ trung thực (faithfulness) từng ý của câu trả lời, theo ý tưởng của RAGAS nhưng tự viết.

Kiểm tra trích dẫn bằng code (answer.check_citations) chỉ biết trích dẫn trỏ tới một đoạn có thật.
Script này kiểm tra NỘI DUNG: mỗi câu (ý) trong câu trả lời có được đoạn nó trích dẫn ủng hộ không.
- Tách câu trả lời thành câu; mỗi câu lấy các đoạn khớp với trích dẫn trong câu đó.
  Câu không có trích dẫn riêng thì dùng trích dẫn gần nhất phía sau nó (thường câu cuối đoạn mới ghi nguồn).
- Model chấm là model KHÁC model trả lời (JUDGE_MODEL), trả JSON: supported = yes | partial | no.
- Câu trả lời từ chối hoặc hỏi lại thì bỏ qua.
Kết quả: tỷ lệ ý được ủng hộ hoàn toàn, danh sách ý không được ủng hộ để người đọc xem lại.
Lưu ý: model chấm cũng có thể sai; đây là công cụ khoanh vùng để kiểm tra tay, không phải sự thật tuyệt đối.

Chạy: python -m eval.faithfulness            (pipeline)
      python -m eval.faithfulness --mode agent
"""
import argparse
import csv
import json
import re

from src import config
from src.agent import agent_answer
from src.answer import CITATION, answer_question
from src.llm import chat_cached
from eval.evaluate import load_questions

JUDGE_MODEL = "gpt-5.4"  # có trong danh sách model của key (python -m src.list_models)

JUDGE_SYSTEM = """Bạn kiểm tra một Ý trong câu trả lời có được NGUỒN ủng hộ hay không.
- "yes": mọi thông tin trong Ý (tên, số, ngày, phương pháp, năm áp dụng) đều có trong NGUỒN và đúng ngữ cảnh.
- "partial": phần chính đúng nhưng có chi tiết không có trong NGUỒN hoặc lấy từ ngữ cảnh khác (ví dụ năm khác).
- "no": NGUỒN không ủng hộ hoặc mâu thuẫn với Ý.
Chỉ dựa vào NGUỒN. Trả về JSON: {"supported": "yes|partial|no", "reason": "<tối đa 25 từ>"}"""


def split_claims(answer: str) -> list[tuple[str, list[tuple[str, str, int, int]]]]:
    """Tách thành [(câu, [(mã, mục, trang đầu, trang cuối)])]; câu chưa có trích dẫn mượn trích dẫn sau nó."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?\]])\s+(?=[A-ZÀ-Ỹ\-•*])", answer) if s.strip()]
    claims, pending = [], []
    for s in sentences:
        cites = [(m.group(1), m.group(2), int(m.group(3)), int(m.group(4) or m.group(3)))
                 for m in CITATION.finditer(s)]
        text = CITATION.sub("", s).strip()
        if not cites:
            if len(text) > 15:
                pending.append(text)  # chờ trích dẫn của câu phía sau
            continue
        for p in pending:
            claims.append((p, cites))
        pending = []
        if len(text) > 15:
            claims.append((text, cites))
    claims.extend((p, []) for p in pending)
    return claims


def cited_chunks(cites: list[tuple[str, str, int, int]], chunks: list[dict]) -> list[dict]:
    return [c for c in chunks if any(c["ticker"] == t and c["section_no"] == s and c["page_start"] <= p1
                                     and p2 <= c["page_end"] for t, s, p1, p2 in cites)]


def judge(claim: str, sources: list[dict]) -> dict:
    prompt = "NGUỒN:\n" + "\n\n".join(s["text"] for s in sources) + f"\n\nÝ: {claim}"
    raw = chat_cached(JUDGE_SYSTEM, prompt, model=JUDGE_MODEL)
    try:
        return json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
    except ValueError:
        return {"supported": "no", "reason": f"không đọc được kết quả chấm: {raw[:60]}"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["pipeline", "agent"], default="pipeline")
    args = parser.parse_args()
    ask = agent_answer if args.mode == "agent" else answer_question

    counts = {"yes": 0, "partial": 0, "no": 0, "no_citation": 0}
    rows = []
    for q in load_questions():
        result = ask(q["question"])
        if result["status"] != "ok" or result["refused"]:
            continue
        for claim, cites in split_claims(result["answer"]):
            if not cites:
                counts["no_citation"] += 1
                rows.append({"question": q["question"], "claim": claim, "supported": "no_citation", "reason": ""})
                continue
            verdict = judge(claim, cited_chunks(cites, result["chunks"]))
            label = verdict.get("supported", "no")
            counts[label if label in counts else "no"] += 1
            rows.append({"question": q["question"], "claim": claim, "supported": label,
                         "reason": verdict.get("reason", "")})

    out = config.RESULTS_DIR / f"faithfulness_{args.mode}.csv"
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["question", "claim", "supported", "reason"])
        w.writeheader()
        w.writerows(rows)
    total = sum(counts.values())
    print(f"Chế độ {args.mode}, model chấm {JUDGE_MODEL}: {total} ý")
    print(f"  ủng hộ hoàn toàn {counts['yes']}/{total} ({counts['yes'] / max(total, 1):.0%}), "
          f"một phần {counts['partial']}, không ủng hộ {counts['no']}, không có trích dẫn {counts['no_citation']}")
    for r in rows:
        if r["supported"] != "yes":
            print(f"  [{r['supported']}] {r['claim'][:110]} -- {r['reason']}")
    print(f"Chi tiết: {out.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()

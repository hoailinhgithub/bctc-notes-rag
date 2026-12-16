"""Truy hồi lai (hybrid): vector (ChromaDB) + BM25, lọc theo công ty, gộp bằng RRF.

1. Nhận diện công ty trong câu hỏi bằng từ điển tickers.json (mã, tên, tên gọi tắt).
2. Lấy 10 đoạn gần nhất theo vector và 10 đoạn điểm BM25 cao nhất, chỉ trong công ty đó.
3. Gộp bằng Reciprocal Rank Fusion: điểm = tổng 1 / (k + thứ hạng), k = 60; giữ 5 đoạn.

Thử: python -m src.retrieve "Ý kiến kiểm toán của FPT là gì?"
"""
import re
import sys
import unicodedata
from functools import lru_cache

import chromadb
from rank_bm25 import BM25Okapi

from src import config
from src.build_index import get_collection, load_chunks
from src.llm import embed


def strip_accents(text: str) -> str:
    """Bỏ dấu tiếng Việt để khớp cả khi người dùng gõ không dấu ('hoa phat')."""
    text = text.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def detect_ticker(question: str) -> list[str]:
    """Trả về danh sách mã công ty nhắc tới trong câu hỏi (rỗng nếu không nhận ra)."""
    q = strip_accents(question).lower()
    found = []
    for ticker, info in config.TICKERS.items():
        names = [ticker, info["name"], *info["aliases"]]
        if any(re.search(rf"\b{re.escape(strip_accents(n).lower())}\b", q) for n in names):
            found.append(ticker)
    return found


def strip_company(question: str, ticker: str) -> str:
    """Bỏ tên/mã công ty khỏi câu truy vấn: đã lọc theo công ty bằng metadata nên tên chỉ là nhiễu.

    Ví dụ 'Tiền ... của Hòa Phát' làm vector ưu tiên các đoạn nhắc nhiều tên công ty (danh sách công ty con).
    Giữ nguyên câu hỏi nếu bỏ đi thì không còn gì."""
    info = config.TICKERS[ticker]
    text = question
    names = [ticker, info["name"], *info["aliases"]]
    names += [strip_accents(n) for n in names]  # người dùng gõ không dấu: 'hoa phat'
    for name in sorted(set(names), key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(name)}\b", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip()
    return text or question


def tokenize(text: str) -> list[str]:
    """Chữ thường, tách khoảng trắng, bỏ dấu câu bám ở hai đầu; thêm cặp âm tiết liền kề.

    Tiếng Việt viết theo âm tiết ('chính sách', 'khấu hao'), nên cặp liền kề giúp BM25 khớp cụm từ."""
    words = [w.strip(".,;:()[]\"'*|") for w in text.lower().split()]
    words = [w for w in words if w]
    return words + [f"{a}_{b}" for a, b in zip(words, words[1:])]


@lru_cache(maxsize=1)
def _load() -> tuple[dict[str, list[dict]], dict[str, BM25Okapi], object]:
    """Nạp một lần: đoạn theo công ty, chỉ mục BM25 theo công ty, collection ChromaDB."""
    by_ticker: dict[str, list[dict]] = {}
    for c in load_chunks():
        by_ticker.setdefault(c["ticker"], []).append(c)
    bm25 = {t: BM25Okapi([tokenize(c["text"]) for c in cs]) for t, cs in by_ticker.items()}
    collection = get_collection(chromadb.PersistentClient(path=str(config.INDEX_DIR)))
    return by_ticker, bm25, collection


def rrf(rankings: list[list[str]], k: int = config.RRF_K) -> list[tuple[str, float]]:
    """Gộp nhiều danh sách xếp hạng: mỗi id được cộng 1/(k + hạng), hạng tính từ 1."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, cid in enumerate(ranking, start=1):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda x: -x[1])


# Phân luồng câu hỏi bằng từ khóa: câu rõ ràng về kiểm toán / chính sách kế toán chỉ tìm trong mục tương ứng
AUDIT_KEYWORDS = ("ý kiến kiểm toán", "kiểm toán viên", "công ty kiểm toán", "đơn vị kiểm toán",
                  "báo cáo kiểm toán", "vấn đề cần nhấn mạnh", "ý kiến ngoại trừ", "chấp nhận toàn phần")
POLICY_KEYWORDS = ("chính sách kế toán", "thời gian hữu dụng", "phương pháp", "nguyên tắc ghi nhận",
                   "ghi nhận doanh thu", "phân bổ")


def route(question: str) -> str:
    """'audit' | 'policy' | 'all'. Ưu tiên audit vì câu về kiểm toán hay chứa cả chữ 'phương pháp'."""
    q = question.lower()
    if any(k in q for k in AUDIT_KEYWORDS):
        return "audit"
    if any(k in q for k in POLICY_KEYWORDS):
        return "policy"
    return "all"


def route_sections(route_name: str, chunks: list[dict]) -> set[str] | None:
    """Tập số mục được phép tìm (None = mọi mục).

    Mục chính sách nhận ra bằng tên mục có 'CHÍNH SÁCH KẾ TOÁN'; với mẫu La Mã (VNM, phần IV) lấy cả mục con."""
    if route_name == "audit":
        return {"0"}
    if route_name == "policy":
        parts = {c["section_no"] for c in chunks if "CHÍNH SÁCH KẾ TOÁN" in c["section_title"].upper()}
        return {c["section_no"] for c in chunks
                if c["section_no"] in parts or c["section_no"].split(".")[0] in parts} or None
    return None


def retrieve(question: str, ticker: str, routing: bool = config.USE_ROUTING) -> list[dict]:
    """Trả về TOP_K_FINAL đoạn (dict của chunks.jsonl + 'score', 'vec_rank', 'bm25_rank', 'route')."""
    by_ticker, bm25, collection = _load()
    chunks = by_ticker.get(ticker, [])
    if not chunks:
        return []
    route_name = route(question) if routing else "all"
    allowed = route_sections(route_name, chunks)
    question = strip_company(question, ticker)
    # Vector: chỉ tìm trong đoạn của công ty (lọc bằng metadata), và trong các mục được phân luồng nếu có
    where = {"ticker": ticker} if allowed is None else \
        {"$and": [{"ticker": ticker}, {"section_no": {"$in": sorted(allowed)}}]}
    try:
        res = collection.query(query_embeddings=embed([question]), n_results=config.TOP_K_EACH, where=where)
        vec_ids = res["ids"][0]
        fallback = False
    except Exception:  # API embedding lỗi: vẫn trả lời được bằng BM25 (chạy hoàn toàn trên máy)
        vec_ids, fallback = [], True
    # BM25: điểm cho từng đoạn của công ty (trong các mục được phép), lấy 10 cao nhất
    scores = bm25[ticker].get_scores(tokenize(question))
    candidates = [i for i in range(len(chunks)) if allowed is None or chunks[i]["section_no"] in allowed]
    top = sorted(candidates, key=lambda i: -scores[i])[:config.TOP_K_EACH]
    bm25_ids = [chunks[i]["id"] for i in top]

    by_id = {c["id"]: c for c in chunks}
    results = []
    for cid, score in rrf([vec_ids, bm25_ids])[:config.TOP_K_FINAL]:
        results.append({**by_id[cid], "score": round(score, 5),
                        "vec_rank": vec_ids.index(cid) + 1 if cid in vec_ids else None,
                        "bm25_rank": bm25_ids.index(cid) + 1 if cid in bm25_ids else None,
                        "route": route_name, "bm25_only": fallback})
    return results


def main() -> None:
    question = " ".join(sys.argv[1:]) or "Ý kiến kiểm toán của FPT là gì?"
    tickers = detect_ticker(question)
    print(f"Câu hỏi: {question}\nCông ty nhận ra: {tickers}")
    if len(tickers) != 1:
        return
    print("Phân luồng:", route(question))
    for r in retrieve(question, tickers[0]):
        print(f"  {r['id']:<12} RRF={r['score']} vector#{r['vec_rank']} bm25#{r['bm25_rank']} "
              f"| Mục {r['section_no']}: {r['section_title'][:50]} | tr. {r['page_start']}-{r['page_end']}")


if __name__ == "__main__":
    main()

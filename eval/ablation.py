"""Ablation: đo đóng góp của từng thành phần truy hồi trên 12 câu một công ty có đáp án.

Biến thể (đều lọc theo công ty, giữ 5 đoạn):
- chỉ vector, chỉ BM25, lai RRF (cấu hình đang dùng);
- lai RRF nhưng KHÔNG bỏ tên công ty khỏi câu truy vấn;
- lai RRF nhưng đoạn KHÔNG có tiêu đề ngữ cảnh (tạo lại embedding và BM25 cho phần thân đoạn);
- BM25 không thêm cặp âm tiết liền kề;
- lai RRF CÓ phân luồng câu hỏi (kiểm toán -> Mục 0, chính sách -> mục chính sách kế toán).
Chỉ số: Recall@5 (trúng trang đáp án trong 5 đoạn) và MRR (1 / hạng của đoạn trúng đầu tiên, 0 nếu trượt).
Vector tính bằng numpy (cosine) trên cùng embedding đã lưu trong ChromaDB, để mọi biến thể so trên một nền.

Chạy: python -m eval.ablation   (tạo embedding cho bản không tiêu đề: ~466 đoạn, chi phí rất nhỏ)
"""
import csv

import chromadb
import numpy as np
from rank_bm25 import BM25Okapi

from src import config
from src.build_index import get_collection, load_chunks
from src.llm import embed
from src.retrieve import route, route_sections, rrf, strip_company, tokenize
from eval.evaluate import parse_pages


def tokenize_no_pairs(text: str) -> list[str]:
    return [w for w in (w.strip(".,;:()[]\"'*|") for w in text.lower().split()) if w]


def body(chunk: dict) -> str:
    """Phần thân đoạn, bỏ dòng tiêu đề ngữ cảnh đầu tiên."""
    return chunk["text"].split("\n", 1)[1] if "\n" in chunk["text"] else chunk["text"]


def normalize(m: np.ndarray) -> np.ndarray:
    return m / np.linalg.norm(m, axis=1, keepdims=True)


def rank_vector(qvec: np.ndarray, mat: np.ndarray, idx: list[int]) -> list[int]:
    sims = mat[idx] @ qvec
    return [idx[i] for i in np.argsort(-sims)[:config.TOP_K_EACH]]


def rank_bm25(bm25: BM25Okapi, tokens: list[str], idx: list[int], local: dict[int, int]) -> list[int]:
    scores = bm25.get_scores(tokens)
    return sorted(idx, key=lambda i: -scores[local[i]])[:config.TOP_K_EACH]


def main() -> None:
    chunks = load_chunks()
    ids = [c["id"] for c in chunks]
    stored = get_collection(chromadb.PersistentClient(path=str(config.INDEX_DIR))).get(
        ids=ids, include=["embeddings"])
    pos = {cid: i for i, cid in enumerate(stored["ids"])}
    mat_header = normalize(np.array([stored["embeddings"][pos[cid]] for cid in ids]))
    mat_body = normalize(np.array(embed([body(c) for c in chunks])))

    by_ticker = {t: [i for i, c in enumerate(chunks) if c["ticker"] == t] for t in config.TICKERS}
    local = {t: {i: k for k, i in enumerate(idx)} for t, idx in by_ticker.items()}
    bm25_header = {t: BM25Okapi([tokenize(chunks[i]["text"]) for i in idx]) for t, idx in by_ticker.items()}
    bm25_body = {t: BM25Okapi([tokenize(body(chunks[i])) for i in idx]) for t, idx in by_ticker.items()}
    bm25_nopair = {t: BM25Okapi([tokenize_no_pairs(chunks[i]["text"]) for i in idx]) for t, idx in by_ticker.items()}

    questions = [r for r in csv.DictReader(config.QUESTIONS_PATH.open(encoding="utf-8-sig"))
                 if r["answerable"].strip() == "1"]
    stripped = [strip_company(r["question"], r["ticker"]) for r in questions]
    qv_strip = normalize(np.array(embed(stripped)))
    qv_raw = normalize(np.array(embed([r["question"] for r in questions])))

    def variants(k: int, r: dict) -> dict[str, list[int]]:
        t, idx, loc = r["ticker"], by_ticker[r["ticker"]], local[r["ticker"]]
        allowed = route_sections(route(r["question"]), [chunks[i] for i in idx])
        routed = [i for i in idx if allowed is None or chunks[i]["section_no"] in allowed]
        vec = rank_vector(qv_strip[k], mat_header, idx)
        bm = rank_bm25(bm25_header[t], tokenize(stripped[k]), idx, loc)
        fuse = lambda a, b: [int(i) for i, _ in rrf([[str(x) for x in a], [str(x) for x in b]])]
        return {
            "Chỉ vector": vec,
            "Chỉ BM25": bm,
            "Lai RRF": fuse(vec, bm),
            "Lai, giữ tên công ty": fuse(rank_vector(qv_raw[k], mat_header, idx),
                                         rank_bm25(bm25_header[t], tokenize(r["question"]), idx, loc)),
            "Lai, không tiêu đề ngữ cảnh": fuse(rank_vector(qv_strip[k], mat_body, idx),
                                                rank_bm25(bm25_body[t], tokenize(stripped[k]), idx, loc)),
            "Lai, BM25 không cặp âm tiết": fuse(vec, rank_bm25(bm25_nopair[t], tokenize_no_pairs(stripped[k]),
                                                               idx, loc)),
            "Lai + phân luồng (đang dùng)": fuse(rank_vector(qv_strip[k], mat_header, routed),
                                                 rank_bm25(bm25_header[t], tokenize(stripped[k]), routed, loc)),
        }

    results: dict[str, list[float]] = {}
    misses: dict[str, list[str]] = {}
    for k, r in enumerate(questions):
        gold = parse_pages(r["gold_pages"])
        for name, ranking in variants(k, r).items():
            top = ranking[:config.TOP_K_FINAL]
            rank = next((n for n, i in enumerate(top, 1)
                         if gold & set(range(chunks[i]["page_start"], chunks[i]["page_end"] + 1))), None)
            results.setdefault(name, []).append(1 / rank if rank else 0.0)
            if not rank:
                misses.setdefault(name, []).append(f"{r['ticker']}: {r['question'][:45]}")

    print(f"{len(questions)} câu một công ty có đáp án; giữ {config.TOP_K_FINAL} đoạn\n")
    print(f"{'Biến thể':<30} {'Recall@5':>9} {'MRR':>6}")
    for name, rr in results.items():
        print(f"{name:<30} {sum(x > 0 for x in rr):>6}/{len(rr)} {sum(rr) / len(rr):>6.2f}")
    print()
    for name, items in misses.items():
        print(f"Trượt ({name}): " + "; ".join(items))


if __name__ == "__main__":
    main()

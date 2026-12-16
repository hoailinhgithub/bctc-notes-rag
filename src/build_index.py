"""Dựng chỉ mục từ data/chunks.jsonl: ChromaDB (vector, lưu đĩa tại data/index/).

BM25 không cần lưu: retrieve.py dựng lại từ chunks.jsonl khi khởi động (vài nghìn đoạn, < 1 giây).
Chạy: python -m src.build_index   (xóa collection cũ rồi dựng lại)
"""
import json
import time

import chromadb

from src import config
from src.llm import embed

COLLECTION = "bctc_notes"


def load_chunks() -> list[dict]:
    return [json.loads(ln) for ln in config.CHUNKS_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()]


def get_collection(client: chromadb.ClientAPI):
    # Khoảng cách cosine: phù hợp với vector embedding của OpenAI
    return client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})


def main() -> None:
    start = time.time()
    chunks = load_chunks()
    client = chromadb.PersistentClient(path=str(config.INDEX_DIR))
    if COLLECTION in [c.name for c in client.list_collections()]:
        client.delete_collection(COLLECTION)
    collection = get_collection(client)

    # Tạo vector từ toàn bộ văn bản đoạn (đã có tiêu đề ngữ cảnh ở dòng đầu)
    vectors = embed([c["text"] for c in chunks])
    metadatas = [{k: c[k] for k in ("ticker", "year", "section_no", "section_title", "page_start", "page_end")}
                 for c in chunks]
    for i in range(0, len(chunks), 500):  # ChromaDB giới hạn số bản ghi mỗi lần thêm
        collection.add(ids=[c["id"] for c in chunks[i:i + 500]], embeddings=vectors[i:i + 500],
                       documents=[c["text"] for c in chunks[i:i + 500]], metadatas=metadatas[i:i + 500])
    print(f"Đã đưa {collection.count()} đoạn vào ChromaDB ({config.EMBED_MODEL}, "
          f"{len(vectors[0])} chiều) tại {config.INDEX_DIR.relative_to(config.ROOT)} "
          f"trong {time.time() - start:.0f} giây")


if __name__ == "__main__":
    main()

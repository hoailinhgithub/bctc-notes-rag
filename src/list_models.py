"""Liệt kê model mà key OpenAI dùng được, để điền OPENAI_MODEL và OPENAI_EMBED_MODEL.

Chạy: python -m src.list_models
"""
from src.llm import get_client


def main() -> None:
    names = sorted(m.id for m in get_client().models.list())
    embed_names = [n for n in names if "embed" in n]
    print(f"Key dùng được {len(names)} model; {len(embed_names)} model embedding:")
    for name in embed_names:
        print(" ", name)
    print("Model gpt-5*:", ", ".join(n for n in names if n.startswith("gpt-5")))


if __name__ == "__main__":
    main()

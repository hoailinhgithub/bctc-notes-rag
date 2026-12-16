"""Chia văn bản OCR thành đoạn (chunk) theo cấu trúc mục thuyết minh, ghi data/chunks.jsonl.

Quy tắc (theo đề cương):
- Báo cáo kiểm toán độc lập là một mục riêng (section_no = "0").
- Thuyết minh: mục mới bắt đầu bằng dòng "số. CHỮ IN HOA" (ví dụ "5. TIỀN").
- Mỗi đoạn tối đa ~1.500 ký tự, ghép theo đoạn văn; bảng markdown không bao giờ bị cắt đôi.
- Bỏ dòng lặp ở đầu/cuối trang (xuất hiện trên nhiều trang), số trang đứng một mình.
- Mỗi đoạn có tiêu đề ngữ cảnh [MÃ – BCTC hợp nhất 2025 – Mục N: Tên mục – trang X].

Chạy: python -m src.chunk         (sau đó đọc tay 20 đoạn: python -m src.chunk --sample 20)
"""
import argparse
import json
import random
import re
from collections import Counter
from dataclasses import asdict, dataclass

from src import config

PAGE_MARK = re.compile(r"^=+\s*TRANG\s*\d+\s*=+$")
# "5. TIỀN ..." / "## 5. TIỀN" / "**5. TIỀN**" / "5     TIỀN" (mẫu PwC không có dấu chấm):
# số 1-2 chữ số, dấu chấm tùy chọn, khoảng trắng, rồi tên mục (kiểm tra IN HOA ở is_heading_title)
HEADING = re.compile(r"^[#*\s]*(\d{1,2})\.?[*\s]+(.+?)[*\s]*$")
# Mẫu VNM: phần lớn đánh số La Mã "V. THÔNG TIN BỔ SUNG ...", bên trong "15. Vay"
ROMAN_HEADING = re.compile(r"^[#*\s]*([IVX]{1,4})\.\s+(.+?)[*\s]*$")


def clean_title(title: str) -> str:
    """Bỏ phần thừa sau tên mục: dấu ** của markdown, cột đơn vị 'VND' cách xa nhiều khoảng trắng."""
    return re.split(r"\*\*|\s{3,}", title.strip(" *#\t"))[0].strip()


ROMANS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
REPEAT_SHARE = 0.3  # dòng xuất hiện trên >= 30% số trang của công ty thì coi là đầu/cuối trang


@dataclass
class Chunk:
    id: str
    ticker: str
    year: int
    section_no: str
    section_title: str
    page_start: int
    page_end: int
    text: str  # đã gồm tiêu đề ngữ cảnh ở dòng đầu


def is_heading_title(title: str) -> bool:
    """Tên mục phải viết IN HOA và có ít nhất 3 chữ cái (loại số liệu kiểu '1. 234')."""
    letters = [c for c in title if c.isalpha()]
    return len(letters) >= 3 and title.upper() == title


def normalize_line(line: str) -> str:
    """Dạng chuẩn để đếm dòng lặp: bỏ chữ số (số trang thay đổi), gộp khoảng trắng."""
    return re.sub(r"\s+", " ", re.sub(r"\d+", "#", line)).strip().lower()


def load_pages(ticker: str) -> list[tuple[int, list[str]]]:
    """Đọc các file page_NNN.md của một công ty: [(số trang, các dòng)] theo thứ tự trang."""
    pages = []
    for path in sorted((config.OCR_DIR / ticker).glob("page_*.md")):
        page_no = int(path.stem.split("_")[1])
        lines = [ln.rstrip() for ln in path.read_text(encoding="utf-8").splitlines()]
        pages.append((page_no, [ln for ln in lines if not PAGE_MARK.match(ln.strip())]))
    return pages


def remove_repeated_lines(pages: list[tuple[int, list[str]]]) -> list[tuple[int, list[str]]]:
    """Bỏ dòng đầu/cuối trang lặp lại (tên công ty, mẫu số B09-DN/HN, số trang...)."""
    counts = Counter()
    for _, lines in pages:
        counts.update({normalize_line(ln) for ln in lines if ln.strip() and not ln.lstrip().startswith("|")})
    threshold = max(3, REPEAT_SHARE * len(pages))
    repeated = {k for k, v in counts.items() if v >= threshold}
    cleaned = []
    for page_no, lines in pages:
        keep = [ln for ln in lines
                if normalize_line(ln) not in repeated and not re.fullmatch(r"\s*[-–]?\s*\d{1,3}\s*[-–]?\s*", ln)]
        cleaned.append((page_no, keep))
    return cleaned


def find_audit_report_start(pages: list[tuple[int, list[str]]], first_main_page: int) -> int | None:
    """Trang đầu của báo cáo kiểm toán: trước bảng CĐKT, có 'kiểm toán độc lập' và 'đã kiểm toán'.

    Yêu cầu cả hai cụm để không nhầm với trang mục lục (chỉ có tên báo cáo)."""
    for page_no, lines in pages:
        text = " ".join(lines).lower()
        if page_no < first_main_page and "kiểm toán độc lập" in text and "đã kiểm toán" in text:
            return page_no
    return None


def split_sections(ticker: str, pages: list[tuple[int, list[str]]]) -> list[dict]:
    """Chia thành các mục: [{no, title, lines: [(trang, dòng)]}]."""
    main = config.MAIN_STATEMENT_PAGES[ticker]
    audit_start = find_audit_report_start(pages, main.start)
    sections: list[dict] = []
    if audit_start is not None:
        sections.append({"no": "0", "title": "BÁO CÁO KIỂM TOÁN ĐỘC LẬP", "lines": []})
    current_no = 0
    part = ""  # phần La Mã hiện tại (chỉ có ở mẫu dùng I, II, ... V như VNM), rỗng nếu không có
    started = False  # đã gặp tiêu đề mục đầu tiên của thuyết minh chưa
    for page_no, lines in pages:
        if page_no < main.start:
            if audit_start is None or page_no < audit_start:
                continue  # bìa, mục lục, báo cáo Ban Giám đốc: ngoài phạm vi
            sections[0]["lines"].extend((page_no, ln) for ln in lines)
            continue
        # Phần thuyết minh (sau 3 bảng chính)
        for ln in lines:
            if ln.lstrip().startswith("|"):  # dòng bảng không bao giờ là tiêu đề
                if started:
                    sections[-1]["lines"].append((page_no, ln))
                continue
            r = ROMAN_HEADING.match(ln)
            if r and r.group(1) in ROMANS and is_heading_title(r.group(2)) \
                    and ROMANS.index(r.group(1)) > (ROMANS.index(part) if part else -1):
                # Phần mới "V. THÔNG TIN BỔ SUNG ...": các mục con bên trong đánh số lại từ 1
                part, current_no, started = r.group(1), 0, True
                sections.append({"no": part, "title": clean_title(r.group(2)), "lines": []})
                continue
            m = HEADING.match(ln)
            if m:
                no, title = int(m.group(1)), clean_title(m.group(2))
                # Mẫu thường: tên mục IN HOA. Trong phần La Mã (VNM): tên mục viết thường, ngắn
                looks_like = is_heading_title(title) or (
                    part and title[:1].isupper() and len(title) <= 120 and not title.endswith((".", ":", ";")))
                if looks_like and no == current_no and "TIẾP THEO" in title.upper():
                    continue  # tiêu đề lặp lại ở trang sau "5. TIỀN (TIẾP THEO)": bỏ
                # Số mục phải tăng dần (cho phép nhảy tối đa 3) để tránh nhận nhầm danh sách đánh số
                if looks_like and current_no < no <= current_no + 3:
                    current_no, started = no, True
                    sections.append({"no": f"{part}.{no}" if part else str(no), "title": title, "lines": []})
                    continue
            if started:
                sections[-1]["lines"].append((page_no, ln))
    return sections


def to_blocks(lines: list[tuple[int, str]]) -> list[tuple[int, int, str]]:
    """Gộp dòng thành khối: đoạn văn (ngăn bởi dòng trống) hoặc nguyên một bảng markdown.

    Trả về [(trang đầu, trang cuối, văn bản)]."""
    blocks: list[tuple[int, int, str]] = []
    buf: list[tuple[int, str]] = []
    in_table = False

    def flush():
        if buf and any(t.strip() for _, t in buf):
            blocks.append((buf[0][0], buf[-1][0], "\n".join(t for _, t in buf).strip()))
        buf.clear()

    for page_no, ln in lines:
        is_row = ln.lstrip().startswith("|")
        if is_row != in_table:  # chuyển giữa bảng và văn bản thì kết thúc khối
            flush()
            in_table = is_row
        if not ln.strip() and not in_table:
            flush()
            continue
        if ln.strip():
            buf.append((page_no, ln))
    flush()
    return blocks


def context_header(ticker: str, no: str, title: str, p1: int, p2: int) -> str:
    pages = f"trang {p1}" if p1 == p2 else f"trang {p1}–{p2}"
    return f"[{ticker} – BCTC hợp nhất {config.YEAR} – Mục {no}: {title} – {pages}]"


def chunk_section(ticker: str, section: dict) -> list[Chunk]:
    """Ghép các khối liền nhau đến khi vượt MAX_CHUNK_CHARS; một bảng lớn đứng riêng một đoạn."""
    chunks: list[Chunk] = []
    group: list[tuple[int, int, str]] = []

    def emit():
        if not group:
            return
        p1, p2 = group[0][0], group[-1][1]
        body = "\n\n".join(b[2] for b in group)
        cid = f"{ticker}-{section['no']}-{len(chunks) + 1:02d}"
        header = context_header(ticker, section["no"], section["title"], p1, p2)
        chunks.append(Chunk(cid, ticker, config.YEAR, section["no"], section["title"], p1, p2,
                            header + "\n" + body))
        group.clear()

    for block in to_blocks(section["lines"]):
        size = sum(len(b[2]) for b in group)
        if group and size + len(block[2]) > config.MAX_CHUNK_CHARS:
            emit()
        group.append(block)
    emit()
    return chunks


def chunk_company(ticker: str) -> list[Chunk]:
    pages = remove_repeated_lines(load_pages(ticker))
    return [c for s in split_sections(ticker, pages) for c in chunk_section(ticker, s)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=int, help="in ngẫu nhiên N đoạn để đọc tay")
    args = parser.parse_args()
    if args.sample:
        chunks = [json.loads(ln) for ln in config.CHUNKS_PATH.read_text(encoding="utf-8").splitlines()]
        for c in random.Random(0).sample(chunks, args.sample):
            print("=" * 80, f"\n{c['id']} ({len(c['text'])} ký tự)\n{c['text']}\n")
        return

    all_chunks: list[Chunk] = []
    for ticker in config.TICKERS:
        chunks = chunk_company(ticker)
        sections = list(dict.fromkeys(c.section_no for c in chunks))  # giữ thứ tự xuất hiện
        sizes = [len(c.text) for c in chunks]
        print(f"{ticker}: {len(chunks)} đoạn, {len(sections)} mục ({sections[0]}..{sections[-1]}), "
              f"dài TB {sum(sizes) // max(len(sizes), 1)}, dài nhất {max(sizes, default=0)} ký tự")
        all_chunks.extend(chunks)
    with config.CHUNKS_PATH.open("w", encoding="utf-8") as f:
        for c in all_chunks:
            f.write(json.dumps(asdict(c), ensure_ascii=False) + "\n")
    print(f"Tổng {len(all_chunks)} đoạn -> {config.CHUNKS_PATH.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()

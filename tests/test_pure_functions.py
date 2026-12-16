"""Test các hàm thuần (không gọi API). Nhiều case lấy từ lỗi thật đã gặp khi xây dựng dự án.

Chạy: python -m pytest -q
"""
from src.answer import check_citations
from src.chunk import HEADING, chunk_section, clean_title, is_heading_title, split_sections, to_blocks
from src.retrieve import detect_ticker, rrf, strip_company, tokenize


# ---------- Nhận diện công ty ----------
def test_detect_ticker_by_alias_with_and_without_accents():
    assert detect_ticker("Chính sách khấu hao của Vinamilk?") == ["VNM"]
    assert detect_ticker("vay ngan hang cua hoa phat") == ["HPG"]


def test_detect_ticker_multiple_and_none():
    assert detect_ticker("So sánh FPT và Khang Điền") == ["FPT", "KDH"]
    assert detect_ticker("Ý kiến kiểm toán là gì?") == []


def test_ticker_code_needs_word_boundary():
    # "FPT" bên trong từ khác không được tính
    assert detect_ticker("Công ty XFPTY") == []


# ---------- Câu truy vấn ----------
def test_strip_company_removes_names_including_unaccented():
    # Lỗi thật: tên "Hòa Phát" kéo vector về đoạn danh sách công ty con (đoạn đúng tụt hạng 1 -> 12)
    assert "Hòa Phát" not in strip_company("Tiền của Hòa Phát cuối năm?", "HPG")
    assert strip_company("hoa phat vay?", "HPG") == "vay?"


def test_strip_company_keeps_question_if_nothing_left():
    assert strip_company("FPT", "FPT") == "FPT"


def test_tokenize_lowercase_and_syllable_pairs():
    assert tokenize("Khấu hao.") == ["khấu", "hao", "khấu_hao"]


# ---------- RRF ----------
def test_rrf_rewards_items_in_both_lists():
    ranked = rrf([["a", "b"], ["b", "c"]], k=60)
    assert ranked[0][0] == "b"
    assert abs(ranked[0][1] - (1 / 62 + 1 / 61)) < 1e-12


# ---------- Kiểm tra trích dẫn ----------
CHUNKS = [{"ticker": "MWG", "section_no": "24", "page_start": 33, "page_end": 34},
          {"ticker": "VNM", "section_no": "V.15", "page_start": 47, "page_end": 47}]


def test_citation_single_page_and_roman_section():
    valid, invalid = check_citations("x [VNM, Mục V.15, tr. 47]", CHUNKS)
    assert valid == ["[VNM, Mục V.15, tr. 47]"] and invalid == []


def test_citation_page_range_inside_chunk_is_valid():
    # Lỗi thật: model trích "tr. 33-34" (chép từ nhãn nguồn), bản đầu không nhận ra
    valid, _ = check_citations("x [MWG, Mục 24, tr. 33-34]", CHUNKS)
    assert valid == ["[MWG, Mục 24, tr. 33-34]"]


def test_citation_wrong_section_or_page_is_invalid():
    _, invalid = check_citations("a [MWG, Mục 23, tr. 33] b [MWG, Mục 24, tr. 33–35] c [VNM, Mục V.15, tr. 48]",
                                 CHUNKS)
    assert len(invalid) == 3


# ---------- Nhận diện tiêu đề mục ----------
def heading(line: str) -> tuple[int, str] | None:
    m = HEADING.match(line)
    if m and is_heading_title(clean_title(m.group(2))):
        return int(m.group(1)), clean_title(m.group(2))
    return None


def test_heading_formats_seen_in_real_reports():
    assert heading("5. TIỀN VÀ CÁC KHOẢN TƯƠNG ĐƯƠNG TIỀN") == (5, "TIỀN VÀ CÁC KHOẢN TƯƠNG ĐƯƠNG TIỀN")
    assert heading("2     CÁC CHÍNH SÁCH KẾ TOÁN CHỦ YẾU") == (2, "CÁC CHÍNH SÁCH KẾ TOÁN CHỦ YẾU")  # FPT, KDH
    # Lỗi thật (MWG): cột đơn vị "VND" nằm cùng dòng tiêu đề
    assert heading("**15. TÀI SẢN CỐ ĐỊNH VÔ HÌNH**                     VND") == (15, "TÀI SẢN CỐ ĐỊNH VÔ HÌNH")


def test_not_headings():
    assert heading("1. 234.567") is None               # số liệu
    assert heading("2.22 Phân chia lợi nhuận") is None  # tiểu mục
    assert heading("3. Cơ sở lập") is None              # chữ thường (ngoài mẫu La Mã)


def test_vnm_roman_parts_and_sentence_case_items():
    # Lỗi thật (VNM): phần La Mã, mục con chữ thường đánh số lại, dạng "**2.** **Tên**"
    pages = [(14, ["**V. THÔNG TIN BỔ SUNG CHO CÁC KHOẢN MỤC**", "**1. Tiền và các khoản tương đương tiền**",
                   "nội dung 1", "**2.** **Dự phòng phải thu khó đòi**", "nội dung 2"])]
    sections = split_sections("VNM", pages)
    assert [s["no"] for s in sections] == ["V", "V.1", "V.2"]
    assert sections[2]["title"] == "Dự phòng phải thu khó đòi"


def test_continued_heading_is_not_a_new_section():
    # Mục thuyết minh đầu tiên luôn là 1 (số mục chỉ được tăng tối đa 3 so với mục trước)
    pages = [(20, ["1. THÔNG TIN CHUNG", "a"]), (21, ["1. THÔNG TIN CHUNG (TIẾP THEO)", "b", "2. CƠ SỞ LẬP", "c"])]
    sections = split_sections("HPG", pages)
    assert [s["no"] for s in sections] == ["1", "2"]
    assert [ln for _, ln in sections[0]["lines"]] == ["a", "b"]


# ---------- Chia đoạn ----------
def test_table_is_one_block_across_pages():
    blocks = to_blocks([(1, "Đoạn a"), (1, ""), (1, "| x | y |"), (2, "| 1 | 2 |"), (2, "Sau bảng")])
    assert blocks == [(1, 1, "Đoạn a"), (1, 2, "| x | y |\n| 1 | 2 |"), (2, 2, "Sau bảng")]


def test_big_table_is_never_split():
    table = [(30, f"| dòng {i} | {'9' * 40} |") for i in range(80)]  # bảng ~4.000 ký tự
    section = {"no": "9", "title": "HÀNG TỒN KHO", "lines": [(30, "Mở đầu."), (30, "")] + table}
    chunks = chunk_section("KDH", section)
    table_chunks = [c for c in chunks if "| dòng 0 |" in c.text]
    assert len(table_chunks) == 1 and "| dòng 79 |" in table_chunks[0].text
    assert all(c.text.startswith("[KDH – BCTC hợp nhất 2025 – Mục 9: HÀNG TỒN KHO") for c in chunks)


# ---------- Phân luồng câu hỏi ----------
def test_route_by_keywords():
    from src.retrieve import route, route_sections
    assert route("Ý kiến kiểm toán của FPT là gì?") == "audit"
    assert route("Báo cáo kiểm toán dùng phương pháp nào?") == "audit"  # audit ưu tiên hơn policy
    assert route("Thời gian hữu dụng của máy móc tại VNM?") == "policy"
    assert route("Tiền cuối năm của HPG?") == "all"
    chunks = [{"section_no": "IV", "section_title": "CÁC CHÍNH SÁCH KẾ TOÁN CHỦ YẾU"},
              {"section_no": "IV.7", "section_title": "Tài sản cố định hữu hình"},
              {"section_no": "V.1", "section_title": "Tiền"}]
    assert route_sections("policy", chunks) == {"IV", "IV.7"}
    assert route_sections("audit", chunks) == {"0"}
    assert route_sections("all", chunks) is None

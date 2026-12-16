"""OCR các trang báo cáo kiểm toán + thuyết minh bằng model đọc ảnh của OpenAI.

Mỗi trang lưu thành data/ocr/<MÃ>/page_NNN.md. Trang đã có file thì bỏ qua, nên bị ngắt giữa
chừng chỉ cần chạy lại. Bỏ các trang 3 bảng chính (config.MAIN_STATEMENT_PAGES).

Chạy: python -m src.ocr_pages                 (cả 5 công ty)
      python -m src.ocr_pages FPT --pages 3-5  (thử vài trang)
"""
import argparse
import io
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import pypdfium2 as pdfium

from src import config
from src.llm import QuotaExceededError, read_image

DPI = 200
WORKERS = 4  # số trang gửi song song

OCR_PROMPT = """Bạn là công cụ chép chữ (OCR) cho một trang báo cáo tài chính tiếng Việt đã scan.
Quy tắc:
1. Dòng đầu tiên ghi đúng: === TRANG {page} ===
2. Chép NGUYÊN VĂN mọi chữ và số theo thứ tự đọc, đúng dấu tiếng Việt, đúng dấu chấm/phẩy trong số.
   Không tóm tắt, không sửa lỗi, không thêm nhận xét, không tự suy đoán nội dung bị thiếu.
3. Bảng chép thành bảng markdown, giữ đủ hàng, cột và tiêu đề cột; ô trống để trống.
4. Tiêu đề mục giữ nguyên cách đánh số và chữ in hoa như trên trang (ví dụ "5. TIỀN ...").
5. Chữ hoặc số không đọc được thì ghi [?], tuyệt đối không đoán.
6. Bỏ qua chữ ký, con dấu, hình vẽ; không mô tả chúng.
Chỉ trả về nội dung markdown của trang."""


def render_page(pdf: pdfium.PdfDocument, page_no: int, rotated: bool = False) -> bytes:
    """Chuyển trang (đánh số từ 1) thành ảnh PNG ~200 dpi; trang scan nằm ngang thì xoay về đúng chiều."""
    image = pdf[page_no - 1].render(scale=DPI / 72).to_pil()
    if rotated:
        image = image.rotate(-90, expand=True)  # -90 = xoay theo chiều kim đồng hồ
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def pages_to_ocr(ticker: str, n_pages: int) -> list[int]:
    skip = set(config.MAIN_STATEMENT_PAGES[ticker])
    return [p for p in range(1, n_pages + 1) if p not in skip]


def parse_range(text: str) -> list[int]:
    start, _, end = text.partition("-")
    return list(range(int(start), int(end or start) + 1))


def ocr_company(ticker: str, only_pages: list[int] | None = None) -> tuple[int, int, int]:
    """OCR một công ty. Trả về (số trang mới, số trang bỏ qua vì đã có, số trang lỗi)."""
    pdf_path = config.PDF_DIR / f"{ticker}_{config.YEAR}.pdf"
    out_dir = config.OCR_DIR / ticker
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf = pdfium.PdfDocument(str(pdf_path))
    pages = only_pages or pages_to_ocr(ticker, len(pdf))
    todo = [p for p in pages if not (out_dir / f"page_{p:03d}.md").exists()]
    # Ảnh được render tuần tự (pdfium không an toàn khi dùng nhiều luồng), rồi gửi API song song
    rotated = config.ROTATED_PAGES.get(ticker, set())
    images = {p: render_page(pdf, p, p in rotated) for p in todo}
    pdf.close()

    done, failed = 0, 0
    with ThreadPoolExecutor(WORKERS) as pool:
        futures = {pool.submit(read_image, images[p], OCR_PROMPT.format(page=p)): p for p in todo}
        for fut in as_completed(futures):
            p = futures[fut]
            try:
                text = fut.result()
            except QuotaExceededError:
                pool.shutdown(cancel_futures=True)
                raise
            except Exception as exc:  # lỗi một trang không dừng cả công ty; chạy lại sẽ làm tiếp
                print(f"  {ticker} trang {p}: LỖI {str(exc)[:120]}")
                failed += 1
                continue
            # Ghi file chỉ khi có kết quả, nên không bao giờ có file dở dang
            (out_dir / f"page_{p:03d}.md").write_text(text.strip() + "\n", encoding="utf-8")
            done += 1
    return done, len(pages) - len(todo), failed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("tickers", nargs="*", default=list(config.TICKERS))
    parser.add_argument("--pages", help="ví dụ 3-5, chỉ dùng khi thử một công ty")
    args = parser.parse_args()
    only = parse_range(args.pages) if args.pages else None
    start = time.time()
    total_new = total_fail = 0
    for ticker in args.tickers:
        new, skipped, failed = ocr_company(ticker, only)
        total_new += new
        total_fail += failed
        print(f"{ticker}: {new} trang mới, {skipped} trang đã có, {failed} trang lỗi")
    print(f"Tổng: {total_new} trang mới, {total_fail} lỗi, {time.time() - start:.0f} giây")


if __name__ == "__main__":
    main()

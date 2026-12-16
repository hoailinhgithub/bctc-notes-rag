"""Gợi ý các trang scan nằm ngang để ghi vào config.ROTATED_PAGES (cần xem ảnh để xác nhận).

Dòng chữ nằm ngang tạo vạch mực theo HÀNG, nên độ dao động lượng mực giữa các hàng lớn hơn giữa các cột.
Tỷ số (dao động theo cột / theo hàng) > 1 thì trang có thể đang nằm ngang. Ngưỡng không tách bạch
hoàn toàn (có trang đúng chiều tỷ số ~1,5), nên script chỉ xếp hạng, người xem ảnh quyết định.

Chạy: python -m src.find_rotated_pages
"""
import numpy as np
import pypdfium2 as pdfium

from src import config
from src.ocr_pages import pages_to_ocr


def sideways_ratio(page: pdfium.PdfPage) -> float:
    ink = np.asarray(page.render(scale=50 / 72).to_pil().convert("L")) < 128  # điểm ảnh tối = mực
    return float(ink.mean(axis=0).std() / ink.mean(axis=1).std())


def main() -> None:
    rows = []
    for ticker in config.TICKERS:
        pdf = pdfium.PdfDocument(str(config.PDF_DIR / f"{ticker}_{config.YEAR}.pdf"))
        for p in pages_to_ocr(ticker, len(pdf)):
            rows.append((sideways_ratio(pdf[p - 1]), ticker, p))
    rows.sort(reverse=True)
    print("Tỷ số > 1 (xếp giảm dần); dấu * = đã có trong config.ROTATED_PAGES")
    for ratio, ticker, p in rows:
        if ratio > 1:
            mark = "*" if p in config.ROTATED_PAGES.get(ticker, set()) else " "
            print(f"  {mark} {ticker} tr. {p:<3} {ratio:.2f}")


if __name__ == "__main__":
    main()

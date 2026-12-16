# 📑 Hỏi đáp thuyết minh và ý kiến kiểm toán BCTC (RAG)

**Hỏi bằng tiếng Việt về thuyết minh và báo cáo kiểm toán của báo cáo tài chính hợp nhất 2025, nhận câu trả lời có trích dẫn mục và trang.**

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![OCR](https://img.shields.io/badge/OCR-OpenAI%20vision-412991)
![Vector](https://img.shields.io/badge/Vector-ChromaDB-orange)
![Search](https://img.shields.io/badge/Keyword-BM25-yellow)
![UI](https://img.shields.io/badge/UI-Streamlit-red)

```
Bạn:  Tổng số dư vay ngắn hạn của Thế Giới Di Động tại ngày 31/12/2025 là bao nhiêu?
Bot:  Tổng số dư vay ngắn hạn của Thế Giới Di Động tại ngày 31/12/2025 là 29.930.942.961.668 VND. [MWG, Mục 24, tr. 33]
```

Câu trả lời chỉ được viết từ 5 đoạn văn bản lấy ra từ chính BCTC. Mỗi trích dẫn được **code kiểm tra lại** với các
đoạn nguồn; khi tài liệu không có thông tin, hệ thống trả lời đúng một câu: *"Tài liệu được cung cấp không có thông tin này."*

---

## 📑 Mục lục

- [Giới thiệu](#-giới-thiệu)
- [Tính năng](#-tính-năng)
- [Kiến trúc](#️-kiến-trúc)
- [Quá trình xây dựng](#-quá-trình-xây-dựng)
- [Kết quả](#-kết-quả)
- [Cài đặt và sử dụng](#-cài-đặt-và-sử-dụng)
- [Cấu trúc thư mục](#-cấu-trúc-thư-mục)
- [Giới hạn](#️-giới-hạn)

---

## 🎯 Giới thiệu

**Bài toán.** Ba bảng chính của BCTC (cân đối kế toán, kết quả kinh doanh, lưu chuyển tiền tệ) chỉ cho biết con số
tổng. Những gì người đọc cần để hiểu con số (chính sách kế toán, chi tiết từng khoản mục, khoản vay với ngân hàng nào,
kiểm toán viên có lưu ý gì) nằm trong phần **thuyết minh** và **báo cáo kiểm toán độc lập**: hàng chục trang văn bản
và bảng, phần lớn là bản scan không có lớp chữ.

**Giải pháp.** Hệ thống chuyển các trang đó thành văn bản, chia theo đúng cấu trúc mục của thuyết minh, rồi dùng truy
hồi lai (vector + từ khóa) để tìm 5 đoạn liên quan nhất và để mô hình ngôn ngữ trả lời **chỉ dựa trên 5 đoạn đó**,
kèm trích dẫn `[MÃ, Mục N, tr. X]`.

**Phạm vi.** BCTC hợp nhất năm 2025 đã kiểm toán của 5 doanh nghiệp thuộc 5 ngành khác nhau:

| Mã | Doanh nghiệp | Ngành | Công ty kiểm toán |
|---|---|---|---|
| FPT | CTCP FPT | Công nghệ thông tin | Công ty TNHH PwC (Việt Nam) |
| HPG | CTCP Tập đoàn Hòa Phát | Thép | Công ty TNHH Kiểm toán Deloitte Việt Nam |
| VNM | CTCP Sữa Việt Nam (Vinamilk) | Thực phẩm và đồ uống | Công ty TNHH KPMG |
| MWG | CTCP Đầu tư Thế Giới Di Động | Bán lẻ | Công ty TNHH Ernst & Young Việt Nam |
| KDH | CTCP Đầu tư và Kinh doanh Nhà Khang Điền | Bất động sản | Công ty TNHH PwC (Việt Nam) |

Chỉ mục gồm báo cáo kiểm toán độc lập và thuyết minh; ba bảng chính không đưa vào.

## ✨ Tính năng

- **Trích dẫn kiểm chứng được.** Mỗi câu khẳng định kết thúc bằng `[MÃ, Mục N, tr. X]`. Code đối chiếu từng trích dẫn với
  5 đoạn nguồn (cùng mã, cùng mục, trang nằm trong khoảng trang của đoạn); trích dẫn không khớp thì giao diện cảnh báo.
- **Biết từ chối.** Câu hỏi ngoài tài liệu (giá cổ phiếu, kế hoạch tương lai...) nhận câu từ chối cố định thay vì câu bịa.
- **Hỏi lại khi không rõ công ty.** Công ty được nhận diện bằng từ điển mã, tên và tên gọi tắt (gõ có dấu hay không dấu
  đều được); không nhận ra thì hệ thống hỏi lại.
- **Giữ nguyên số.** Mô hình được yêu cầu chép số đúng như tài liệu, không tự cộng trừ hay quy đổi.
- **Xem được nguồn.** Giao diện hiện các đoạn nguồn, mở rộng từng đoạn để đọc nguyên văn.
- **Hai chế độ.** *Pipeline cố định* (mặc định, nhanh, lặp lại được) và *Agent*: mô hình tự gọi công cụ tìm kiếm,
  đọc nguyên một mục hoặc xem mục lục, nên hỏi được câu so sánh hai công ty. Giao diện hiện các bước agent đã làm.

## 🏗️ Kiến trúc

```
                ┌──────────────────── Dựng dữ liệu (chạy một lần) ────────────────────┐
  PDF scan ──► ocr_pages.py ──► data/ocr/<MÃ>/page_NNN.md ──► chunk.py ──► chunks.jsonl ──► build_index.py ──► ChromaDB
  (5 công ty)  ảnh 200 dpi,      markdown từng trang          chia theo mục                    embedding        (data/index)
               OpenAI vision                                   ≤ ~1.500 ký tự
                └──────────────────────────────────────────────────────────────────────┘

  Câu hỏi ──► nhận diện công ty ──┬─► vector (ChromaDB, lọc theo mã)  : 10 đoạn ─┐
              (tickers.json)      └─► BM25 (rank_bm25, lọc theo mã)   : 10 đoạn ─┴─► RRF (k = 60) ──► 5 đoạn
                                                                                                        │
                       Streamlit ◄── kiểm tra trích dẫn bằng code ◄── LLM trả lời theo 5 quy tắc ◄──────┘
```

| Thành phần | Lựa chọn |
|---|---|
| OCR | `gpt-5.4-mini` đọc ảnh trang (pypdfium2, ~200 dpi), chép nguyên văn ra markdown, bảng thành bảng markdown |
| Chia đoạn | Theo mục thuyết minh; báo cáo kiểm toán là Mục 0; tối đa ~1.500 ký tự, không cắt đôi bảng |
| Tiêu đề ngữ cảnh | `[MÃ – BCTC hợp nhất 2025 – Mục N: Tên mục – trang X]` ở đầu mỗi đoạn |
| Embedding | `text-embedding-3-large` (3.072 chiều), khoảng cách cosine |
| Từ khóa | BM25: chữ thường, tách khoảng trắng, thêm cặp âm tiết liền kề (`khấu_hao`) |
| Gộp | Reciprocal Rank Fusion, k = 60, giữ 5 đoạn |
| Sinh câu trả lời | `gpt-5.4-mini`, prompt 5 quy tắc, tối đa 150 từ |

### Chế độ agent

```
Câu hỏi ──► nhận diện công ty ──► vòng lặp tối đa 4 lượt:  LLM chọn công cụ ──► code chạy ──► trả kết quả cho LLM
                                     search_notes(mã, truy vấn)   = truy hồi lai ở trên (5 đoạn)
                                     get_section(mã, số mục)      = đọc nguyên một mục (tối đa ~8.000 ký tự)
                                     list_sections(mã)            = mục lục thuyết minh
                                  ──► trả lời theo cùng 5 quy tắc ──► kiểm tra trích dẫn với MỌI đoạn agent đã đọc
```

Vòng lặp viết tay bằng function calling của API OpenAI (`src/agent.py`); lượt thứ 5 không cho gọi công cụ nữa để
buộc mô hình trả lời. Không dùng reranker, GraphRAG hay LangChain: mỗi bước là một hàm Python ngắn có thể đọc và
kiểm tra.

## 🔨 Quá trình xây dựng

### 1. OCR các trang thuyết minh

Phần lớn các file BCTC là bản scan. Mỗi trang (trừ các trang ba bảng chính) được chuyển thành ảnh ~200 dpi và gửi cho
mô hình đọc ảnh với prompt yêu cầu chép nguyên văn, giữ bảng, ghi `[?]` cho chữ không đọc được và không suy đoán.
Mỗi trang lưu thành một file `page_NNN.md`; trang đã có thì bỏ qua, nên bị ngắt giữa chừng chỉ cần chạy lại.
Kết quả: 258 trang trong khoảng 5 phút, không trang nào lỗi.

**Trang scan nằm ngang.** Khi đối chiếu đáp án với ảnh gốc, bảng "Vay" của MWG (tr. 33) bị OCR lệch nhãn dòng: số của
dòng *UPAS Letter Credit* bị gắn cho dòng *Vay ngân hàng ngắn hạn*. Nguyên nhân là trang được scan nằm ngang. Script
`find_rotated_pages.py` xếp hạng các trang theo tỷ số dao động lượng mực theo cột / theo hàng; sau khi xem ảnh để xác
nhận, 20 trang (14 của HPG, 6 của MWG) được xoay về đúng chiều trước khi OCR lại. Bảng MWG sau đó khớp với ảnh gốc.

### 2. Chia đoạn theo cấu trúc mục

Thuyết minh được tách thành mục tại các dòng tiêu đề "số + TÊN IN HOA" (số mục phải tăng dần để tránh nhầm với danh
sách đánh số). Mỗi công ty trình bày hơi khác nhau, nên bộ chia đoạn xử lý thêm:

- tiêu đề không có dấu chấm sau số (`2     CÁC CHÍNH SÁCH KẾ TOÁN`, mẫu của FPT, KDH);
- mẫu của VNM: phần lớn đánh số La Mã (`V. THÔNG TIN BỔ SUNG...`), bên trong là mục viết thường đánh số lại từ 1, nên
  mã mục có dạng `V.15`;
- tiêu đề lặp lại ở trang sau (`(TIẾP THEO)`), dòng đầu/cuối trang lặp trên nhiều trang, số trang đứng riêng.

Trong mỗi mục, đoạn văn được ghép đến khoảng 1.500 ký tự; một bảng markdown luôn nằm trọn trong một đoạn (bảng lớn có
thể dài hơn giới hạn). Kết quả: 466 đoạn, 239 mục. 20 đoạn ngẫu nhiên được đọc tay trước khi tạo embedding.

### 3. Truy hồi lai và trả lời

Vector bắt được câu hỏi diễn đạt khác tài liệu; BM25 bắt được thuật ngữ và tên riêng chính xác. Hai danh sách được gộp
bằng RRF: mỗi đoạn được cộng `1 / (60 + thứ hạng)` từ mỗi danh sách chứa nó.

**Bỏ tên công ty khỏi câu truy vấn.** Khi đánh giá, câu "Tiền và các khoản tương đương tiền của Hòa Phát..." bị từ
chối dù tài liệu có đáp án. Đoạn đúng đứng hạng 1 ở BM25 nhưng hạng 12 ở vector: tên "Hòa Phát" kéo vector về các đoạn
nhắc nhiều tên công ty (danh sách công ty con). Vì việc lọc theo công ty đã do metadata đảm nhận, tên công ty được bỏ
khỏi câu dùng để truy hồi (câu gửi cho LLM giữ nguyên); đoạn đúng lên hạng 1 ở cả hai nhánh.

**Thêm agent.** Pipeline cố định chỉ trả lời được câu về một công ty. Agent dùng lại đúng hàm truy hồi của
pipeline làm công cụ, nên mọi khác biệt giữa hai chế độ đến từ việc mô hình tự quyết định gọi công cụ nào, bao nhiêu
lần, với câu truy vấn nào.

**Kiểm tra trích dẫn.** Mô hình đôi khi trích khoảng trang (`tr. 33-34`) thay vì một trang; bộ kiểm tra chấp nhận khoảng
trang khi cả hai đầu nằm trong một đoạn nguồn.

## 📈 Kết quả

Bộ đánh giá `eval/questions.csv` gồm 15 câu: 3 về ý kiến kiểm toán, 3 về chính sách kế toán, 6 về chi tiết khoản mục,
3 câu tài liệu không có. **Đáp án được lấy bằng cách đọc ảnh trang PDF gốc**, không lấy từ câu trả lời của hệ thống.

Thêm 3 câu so sánh hai công ty (`eval/questions_multi.csv`), đáp án cũng đọc từ ảnh trang gốc.

| Chỉ số | Pipeline cố định | Agent |
|---|---|---|
| Câu một công ty: đoạn đã đọc chứa trang đáp án | 12/12 (5 đoạn/câu) | 12/12 (5 đoạn/câu) |
| Câu hai công ty: đọc được trang đáp án của cả hai | 0/3 (hỏi lại từng công ty) | 3/3 (10 đoạn/câu) |
| Từ chối đúng câu ngoài tài liệu | 3/3 | 3/3 |
| Từ chối nhầm câu có trong tài liệu | 0/15 | 0/15 |
| Trích dẫn không khớp đoạn nguồn | 0 | 0 |
| Độ chính xác câu trả lời (chấm tay) | `answers_to_grade.csv` | `answers_to_grade_agent.csv` |

Quan sát khi đọc câu trả lời của agent (chưa phải kết quả chấm tay):

- Với câu một công ty, agent luôn chỉ tìm một lần và chưa lần nào tự dùng `get_section`. Ở câu về lợi thế thương mại
  của FPT, agent tự viết câu truy vấn gọn hơn nên lấy đúng đoạn trang 22 và trả lời đủ ý "không quá 10 năm", ý mà
  pipeline bỏ sót.
- Câu so sánh vay ngắn hạn MWG – VNM: kết luận đúng nhưng agent dùng dòng vay ngân hàng của MWG thay cho dòng tổng.
- Khi báo cáo kiểm toán dẫn chiếu "Thuyết minh 1", agent có lúc gọi `list_sections` rồi dừng, nói rằng nguồn chưa
  có nội dung đó, thay vì đọc mục 1: hành vi nhiều bước chưa ổn định.
- Agent tốn 2–4 lượt gọi mô hình mỗi câu (pipeline: 1) và đường đi có thể khác nhau giữa các lần chạy.

Cần đọc các con số trên một cách thận trọng:

- 15 câu là mẫu nhỏ, chỉ đủ để phát hiện lỗi lớn, không đủ để so sánh các cấu hình.
- Lỗi "bỏ tên công ty" được phát hiện **trên chính bộ câu này** (trước khi sửa: Recall@5 11/12, từ chối nhầm 1/12), nên
  12/12 là kết quả sau khi đã sửa theo bộ đánh giá, không phải trên câu hỏi mới.
- Truy hồi trúng trang chưa có nghĩa câu trả lời đủ ý. Ví dụ câu về cách FPT phân bổ lợi thế thương mại: đoạn đúng có
  trong 5 nguồn, nhưng câu trả lời lại dựa vào đoạn khác và bỏ sót ý "không quá 10 năm".

## 🚀 Cài đặt và sử dụng

### Yêu cầu

- Python 3.10+ (đã chạy với 3.13)
- Key OpenAI có quyền dùng một model đọc ảnh và một model embedding

### Chạy ứng dụng hỏi đáp

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -r requirements.txt
copy .env.example .env            # rồi điền OPENAI_API_KEY
python -m src.list_models         # xem tên model key dùng được, điền OPENAI_MODEL, OPENAI_EMBED_MODEL
python -m src.build_index         # tạo embedding từ data/chunks.jsonl (đã có sẵn trong repo)
streamlit run app.py
```

### Chạy lại pipeline dữ liệu

File PDF không có trong repo. Đặt `<MÃ>_2025.pdf` vào một thư mục rồi chỉ đường dẫn bằng biến môi trường `PDF_DIR`.

```bash
python -m src.find_rotated_pages  # gợi ý trang scan nằm ngang (xem ảnh rồi ghi vào config.ROTATED_PAGES)
python -m src.ocr_pages           # OCR -> data/ocr/<MÃ>/page_NNN.md (bỏ qua trang đã có)
python -m src.chunk               # -> data/chunks.jsonl
python -m src.chunk --sample 20   # in 20 đoạn ngẫu nhiên để đọc tay
python -m src.build_index
```

### Đánh giá

```bash
python -m eval.evaluate           # pipeline: Recall@5, tỷ lệ từ chối, ghi eval/results/answers_to_grade.csv
python -m eval.evaluate --mode agent
python -m src.answer "Công ty kiểm toán của Hòa Phát là ai?"
python -m src.agent "Vay ngắn hạn của Vinamilk và Thế Giới Di Động, bên nào lớn hơn?"
python -m src.retrieve "Chính sách khấu hao của Vinamilk"   # xem hạng vector / BM25 / RRF
```

Câu trả lời của LLM được lưu cache (`data/cache/`), nên chạy lại đánh giá không tốn thêm lượt gọi API.

## 📁 Cấu trúc thư mục

```
bctc-notes-rag/
├── app.py                    # giao diện Streamlit
├── tickers.json              # từ điển mã, tên, tên gọi tắt
├── src/
│   ├── config.py             # đường dẫn, trang ba bảng chính, trang xoay, tham số truy hồi
│   ├── llm.py                # nơi duy nhất gọi OpenAI (OCR, trả lời, embedding), cache
│   ├── list_models.py        # liệt kê model key dùng được
│   ├── find_rotated_pages.py # gợi ý trang scan nằm ngang
│   ├── ocr_pages.py          # PDF -> markdown từng trang
│   ├── chunk.py              # chia đoạn theo mục
│   ├── build_index.py        # embedding -> ChromaDB
│   ├── retrieve.py           # nhận diện công ty, vector + BM25, RRF
│   ├── answer.py             # prompt, sinh câu trả lời, kiểm tra trích dẫn
│   └── agent.py              # chế độ agent: 3 công cụ, vòng lặp function calling
├── eval/
│   ├── questions.csv         # 15 câu hỏi một công ty, đáp án đọc từ PDF
│   ├── questions_multi.csv   # 3 câu so sánh hai công ty
│   ├── evaluate.py
│   └── results/              # answers_to_grade.csv, answers_to_grade_agent.csv
└── data/
    ├── ocr/<MÃ>/page_NNN.md  # văn bản OCR từng trang
    ├── ocr_check.csv         # so tay OCR với ảnh gốc, 3 trang mỗi công ty
    └── chunks.jsonl          # 466 đoạn kèm metadata
```

## ⚠️ Giới hạn

- **OCR bằng mô hình ngôn ngữ** có thể đọc sai hoặc "sửa" chữ mà không đánh dấu `[?]` (cả 258 trang không có dấu `[?]`
  nào, điều đó không chứng minh là chép đúng hết). Lỗi lệch dòng trên trang nằm ngang chỉ được phát hiện nhờ đối chiếu
  với ảnh gốc.
- **Số trang trong trích dẫn là số thứ tự trang trong file PDF**, có thể lệch với số in ở chân trang (ví dụ trang file
  27 của VNM in số "26").
- Danh sách trang ba bảng chính và trang nằm ngang được xác định riêng cho 5 file này; thêm công ty mới cần xác định lại.
- Pipeline cố định chỉ trả lời câu về một công ty; câu nhiều công ty cần chế độ agent, chậm và tốn hơn.
- Bộ câu hai công ty chỉ có 3 câu, chưa đủ để kết luận agent tốt hơn pipeline nói chung.
- Bảng rất lớn được giữ nguyên trong một đoạn nên có đoạn dài ~3.700 ký tự, vượt giới hạn ~1.500.
- Câu trả lời chỉ dựa trên tài liệu, không phải tư vấn đầu tư.

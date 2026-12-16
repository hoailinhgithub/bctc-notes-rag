# 📑 Hỏi đáp thuyết minh và ý kiến kiểm toán BCTC (RAG)

**Hỏi bằng tiếng Việt về phần thuyết minh và báo cáo kiểm toán của BCTC hợp nhất 2025, nhận câu trả lời có trích dẫn
mục và trang.**

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![OCR](https://img.shields.io/badge/OCR-OpenAI%20vision-412991)
![Vector](https://img.shields.io/badge/Vector-ChromaDB-orange)
![Search](https://img.shields.io/badge/Keyword-BM25-yellow)
![UI](https://img.shields.io/badge/UI-Streamlit-red)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED)

<p align="center">
  <img src="assets/demo.png" alt="Giao diện chatbot trả lời câu hỏi về hàng tồn kho của Khang Điền, kèm trích dẫn và đoạn nguồn" width="100%">
</p>

*Hỏi: "Hàng tồn kho của Khang Điền cuối năm 2025 gồm những gì, giá trị bao nhiêu?" Câu trả lời lấy từ thuyết minh số 9
(trang 32), thẻ trích dẫn `KDH, Mục 9, tr. 32` cho biết số liệu nằm ở đâu, và đoạn nguồn được mở ngay bên dưới để đối
chiếu.*

Câu trả lời chỉ được viết từ những đoạn văn bản lấy ra từ chính BCTC. Mỗi trích dẫn được **code kiểm tra lại** với
các đoạn nguồn; khi tài liệu không có thông tin, hệ thống trả lời đúng một câu: *"Tài liệu được cung cấp không có thông
tin này."*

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
- [Hướng phát triển](#️-hướng-phát-triển)

---

## 🎯 Giới thiệu

**Bài toán.** Ba bảng chính của BCTC (cân đối kế toán, kết quả kinh doanh, lưu chuyển tiền tệ) chỉ cho biết con số
tổng. Những gì người đọc cần để hiểu con số (chính sách kế toán, chi tiết từng khoản mục, khoản vay có tài sản đảm bảo
không, kiểm toán viên có lưu ý gì) nằm trong phần **thuyết minh** và **báo cáo kiểm toán độc lập**: hàng chục trang văn
bản và bảng, phần lớn là bản scan không có lớp chữ. Hỏi chatbot tổng quát thì dễ nhận câu trả lời bịa.

**Giải pháp.** Hệ thống chuyển các trang đó thành văn bản, chia theo đúng cấu trúc mục của thuyết minh, rồi dùng
**truy hồi lai** (tìm theo nghĩa bằng vector + tìm theo từ khóa bằng BM25) để lấy 5 đoạn liên quan nhất. Mô hình ngôn
ngữ (LLM) chỉ được trả lời dựa trên 5 đoạn đó, kèm trích dẫn `[MÃ, Mục N, tr. X]`.

**Phạm vi phiên bản hiện tại.** BCTC hợp nhất năm 2025 đã kiểm toán của 5 doanh nghiệp thuộc 5 ngành khác nhau; chỉ
mục gồm báo cáo kiểm toán độc lập và thuyết minh (ba bảng chính không đưa vào).

| Mã | Doanh nghiệp | Ngành | Công ty kiểm toán |
|---|---|---|---|
| FPT | CTCP FPT | Công nghệ thông tin | Công ty TNHH PwC (Việt Nam) |
| HPG | CTCP Tập đoàn Hòa Phát | Thép | Công ty TNHH Kiểm toán Deloitte Việt Nam |
| VNM | CTCP Sữa Việt Nam (Vinamilk) | Thực phẩm và đồ uống | Công ty TNHH KPMG |
| MWG | CTCP Đầu tư Thế Giới Di Động | Bán lẻ | Công ty TNHH Ernst & Young Việt Nam |
| KDH | CTCP Đầu tư và Kinh doanh Nhà Khang Điền | Bất động sản | Công ty TNHH PwC (Việt Nam) |

**Có thể hỏi gì**

| Loại câu hỏi | Ví dụ |
|---|---|
| Ý kiến kiểm toán | *Báo cáo kiểm toán của FPT có đoạn "vấn đề cần nhấn mạnh" không?* |
| Chính sách kế toán | *Thời gian hữu dụng của máy móc thiết bị tại Vinamilk?* |
| Chi tiết khoản mục | *Hàng tồn kho của Khang Điền cuối năm 2025 gồm những gì?* |
| Hỏi nối tiếp | *Tiền của Hòa Phát cuối năm 2025?* → *còn đầu năm thì sao?* |
| So sánh hai công ty (chế độ agent) | *Vay ngắn hạn của Vinamilk và Thế Giới Di Động, bên nào lớn hơn?* |
| Câu thiếu thông tin | Không nhắc công ty nào: hệ thống hỏi lại |
| Ngoài tài liệu | Giá cổ phiếu, kế hoạch tương lai: *"Tài liệu được cung cấp không có thông tin này."* |

---

## ✨ Tính năng

- 🔎 **OCR bản scan bằng mô hình đọc ảnh**, chép nguyên văn ra markdown và giữ bảng; tự xoay các trang scan nằm ngang.
- 🧩 **Chia đoạn theo cấu trúc mục thuyết minh**, mỗi đoạn có tiêu đề ngữ cảnh `[MÃ – BCTC hợp nhất 2025 – Mục N: Tên
  mục – trang X]`; không bao giờ cắt đôi một bảng.
- 🔀 **Truy hồi lai**: vector (ChromaDB) + BM25, gộp bằng Reciprocal Rank Fusion; lọc theo công ty và **phân luồng
  câu hỏi** (câu về kiểm toán chỉ tìm trong báo cáo kiểm toán, câu về chính sách chỉ tìm trong mục chính sách).
- 📎 **Trích dẫn kiểm chứng được**: code đối chiếu từng trích dẫn với đoạn nguồn (cùng mã, cùng mục, trang nằm trong
  đoạn); trích dẫn không khớp thì giao diện cảnh báo. Các đoạn nguồn mở xem nguyên văn được.
- 🛡️ **Biết từ chối và biết hỏi lại**: câu ngoài tài liệu nhận câu từ chối cố định; không nhận ra công ty thì hỏi lại.
  Số liệu được chép nguyên văn, không tự cộng trừ hay quy đổi.
- 🤖 **Hai chế độ**: *pipeline cố định* (nhanh, lặp lại được) và *agent* (LLM tự gọi công cụ tìm kiếm, đọc nguyên một
  mục, xem mục lục; hỏi được câu so sánh hai công ty).
- 💬 **Giao diện chat**: hỏi nối tiếp, phản hồi 👍/👎 ghi vào file, giới hạn số câu mỗi phiên để bảo vệ API key.
- 🔁 **Chọn nhà cung cấp LLM qua cấu hình** (OpenAI hoặc Gemini) cho phần trả lời; vẫn dùng được khi API lỗi (tìm
  bằng BM25 hoặc hiện đoạn nguồn để tự đọc).
- 🐳 **Đóng gói Docker** cho phần hỏi đáp.

---

## 🏗️ Kiến trúc

Hệ thống gồm hai phần tách biệt: **dựng dữ liệu** chạy một lần trên máy phát triển để tạo `data/chunks.jsonl`, và
**ứng dụng hỏi đáp** chỉ cần file đó (chỉ mục ChromaDB dựng lại từ nó trong vài giây; đây là phần được đóng gói Docker).

<p align="center">
  <img src="assets/architecture.svg" alt="Sơ đồ kiến trúc hệ thống" width="100%">
</p>

**Chế độ agent.** Thay cho dòng "Phân luồng → Vector/BM25 → RRF → LLM trả lời" của pipeline cố định, LLM tự quyết
định gọi công cụ nào, bao nhiêu lần; công cụ `search_notes` chính là nhánh truy hồi lai ở trên.

<p align="center">
  <img src="assets/agent.svg" alt="Sơ đồ chế độ agent" width="100%">
</p>

**Các thành phần chính**

| Thành phần | Vai trò |
|---|---|
| `src/find_rotated_pages.py` | Gợi ý trang scan nằm ngang (xếp hạng theo phân bố mực) để người xem xác nhận |
| `src/ocr_pages.py` | PDF → ảnh trang → markdown từng trang; chạy lại được giữa chừng |
| `src/chunk.py` | Tách mục thuyết minh, bỏ dòng lặp đầu/cuối trang, chia đoạn, gắn tiêu đề ngữ cảnh |
| `src/build_index.py` | Tạo embedding, nạp ChromaDB |
| `src/retrieve.py` | Nhận diện công ty, phân luồng, bỏ tên công ty khỏi truy vấn, vector + BM25, RRF |
| `src/answer.py` | Prompt 5 quy tắc, sinh câu trả lời, kiểm tra trích dẫn |
| `src/agent.py` | Chế độ agent: 3 công cụ, vòng lặp function calling viết tay |
| `src/llm.py` | Nơi duy nhất gọi API mô hình (OpenAI; Gemini cho phần trả lời), cache, xử lý lỗi hạn mức |
| `app.py` | Giao diện Streamlit |
| `eval/` | Bộ câu hỏi và các script đánh giá |

**Dữ liệu của một đoạn** (`data/chunks.jsonl`)

| Trường | Nội dung |
|---|---|
| `id` | Mã đoạn |
| `ticker`, `year` | Mã công ty, năm BCTC |
| `section_no`, `section_title` | Số mục (`0` = báo cáo kiểm toán; mẫu La Mã của VNM dạng `V.15`) và tên mục |
| `page_start`, `page_end` | Trang đầu, trang cuối trong file PDF |
| `text` | Tiêu đề ngữ cảnh + nội dung (đoạn văn hoặc bảng markdown) |

Không dùng LangChain, reranker hay GraphRAG: mỗi bước là một hàm Python ngắn có thể đọc và kiểm tra.

---

## 🔨 Quá trình xây dựng

### 1. Chọn dữ liệu
Dùng lại BCTC hợp nhất 2025 đã tải ở dự án Text-to-SQL trước, chọn 5 doanh nghiệp thuộc 5 ngành khác nhau với số trang
vừa phải. Ba bảng chính được bỏ qua (đã có ở dự án trước), còn lại 258 trang báo cáo kiểm toán và thuyết minh.

### 2. OCR
Phần lớn các file là bản scan. Mỗi trang được chuyển thành ảnh ~200 dpi và gửi cho `gpt-5.4-mini` đọc, với prompt yêu
cầu chép nguyên văn, giữ bảng dạng markdown, ghi `[?]` cho chữ không đọc được và không suy đoán. Mỗi trang lưu thành một
file `page_NNN.md`; trang đã có thì bỏ qua. Kết quả: 258 trang trong khoảng 5 phút, không trang nào lỗi.

Chọn mô hình đọc ảnh thay vì PaddleOCR (dùng ở dự án trước) vì phần thuyết minh chủ yếu là văn bản và bảng nhiều cột,
cần giữ cấu trúc bảng; PaddleOCR trên CPU mất khoảng 36–40 giây mỗi trang và trả về dòng chữ rời. Đổi lại, mô hình
ngôn ngữ có thể "sửa" chữ mà không đánh dấu, nên cần kiểm tra bằng ảnh gốc (xem Giới hạn).

**Trang scan nằm ngang.** Khi đối chiếu đáp án với ảnh gốc, bảng "Vay" của MWG (tr. 33) bị OCR lệch nhãn dòng: số của
dòng *UPAS Letter Credit* bị gắn cho dòng *Vay ngân hàng ngắn hạn*. Nguyên nhân là trang được scan nằm ngang.
`find_rotated_pages.py` xếp hạng các trang theo tỷ số dao động lượng mực theo cột / theo hàng; sau khi xem ảnh để xác
nhận, 20 trang (14 của HPG, 6 của MWG) được xoay về đúng chiều rồi OCR lại. Bảng MWG sau đó khớp với ảnh gốc.

### 3. Chia đoạn theo cấu trúc mục
Thuyết minh được tách thành mục tại các dòng tiêu đề "số + TÊN IN HOA"; số mục phải tăng dần để tránh nhầm với danh
sách đánh số. Báo cáo kiểm toán độc lập thành Mục 0. Mỗi công ty trình bày hơi khác nhau:

| Khó khăn | Cách xử lý |
|---|---|
| Tiêu đề không có dấu chấm sau số (`2     CÁC CHÍNH SÁCH KẾ TOÁN`, mẫu của FPT, KDH) | Dấu chấm là tùy chọn trong mẫu nhận diện |
| VNM đánh số La Mã (`V. THÔNG TIN BỔ SUNG…`), bên trong là mục viết thường đánh số lại từ 1 | Chế độ La Mã: mã mục dạng `V.15`, nhận tiêu đề viết thường |
| Tiêu đề in đậm tách đôi (`**2.** **Dự phòng…**`) | Cho phép dấu `*` và khoảng trắng giữa số và tên |
| Cột đơn vị "VND" dính vào dòng tiêu đề (MWG) | Cắt tên mục tại dấu `**` hoặc chuỗi khoảng trắng dài |
| Tiêu đề lặp ở trang sau `(TIẾP THEO)` | Không tính là mục mới |
| Tên công ty, mã mẫu B09 lặp ở đầu/cuối mọi trang | Bỏ dòng xuất hiện trên ≥ 30% số trang |

Trong mỗi mục, đoạn văn được ghép đến khoảng 1.500 ký tự; một bảng markdown luôn nằm trọn trong một đoạn. Kết quả: 466
đoạn, 239 mục. 20 đoạn ngẫu nhiên được đọc tay trước khi tạo embedding.

### 4. Truy hồi lai
Vector bắt được câu hỏi diễn đạt khác tài liệu ("ai kiểm toán" ↔ "Công ty TNHH Kiểm toán Deloitte Việt Nam"); BM25 bắt
được thuật ngữ và tên riêng chính xác. BM25 tách theo khoảng trắng và thêm cặp âm tiết liền kề (`khấu_hao`) vì tiếng
Việt viết theo âm tiết. Hai danh sách 10 đoạn được gộp bằng RRF: mỗi đoạn được cộng `1 / (60 + thứ hạng)` từ mỗi danh
sách chứa nó, giữ 5 đoạn.

**Bỏ tên công ty khỏi câu truy vấn.** Câu "Tiền và các khoản tương đương tiền của Hòa Phát…" bị từ chối dù tài liệu có
đáp án. Đoạn đúng đứng hạng 1 ở BM25 nhưng hạng 12 ở vector: tên "Hòa Phát" kéo vector về các đoạn nhắc nhiều tên công
ty (danh sách công ty con). Vì việc lọc theo công ty đã do metadata đảm nhận, tên công ty được bỏ khỏi câu dùng để truy
hồi (câu gửi cho LLM giữ nguyên).

**Phân luồng câu hỏi.** Câu "ý kiến kiểm toán của Hòa Phát" từng được trả lời bằng cụm "chấp nhận toàn phần" lấy từ đoạn
nói về báo cáo **năm 2024**. Câu có từ khóa về kiểm toán giờ chỉ tìm trong Mục 0, câu về chính sách kế toán chỉ tìm
trong mục chính sách.

### 5. Sinh và kiểm tra câu trả lời
Prompt có 5 quy tắc: chỉ dùng nguồn; mỗi câu khẳng định có trích dẫn; không có thông tin thì trả đúng câu từ chối; chép
số nguyên văn, không tự tính; tiếng Việt, tối đa 150 từ, không tư vấn đầu tư. Sau khi sinh, code tìm mọi trích dẫn
`[MÃ, Mục N, tr. X]` (cả dạng khoảng trang `tr. 33-34`) và kiểm tra từng trích dẫn với các đoạn nguồn.

Lỗi API được xử lý rõ ràng: hết hạn mức thì báo ngay, chỉ thử lại khi máy chủ tạm quá tải; câu trả lời được cache để
chạy lại đánh giá không tốn lượt gọi.

### 6. Chế độ agent
Pipeline cố định chỉ trả lời được câu về một công ty. Agent dùng function calling của API: LLM được 3 công cụ
(`search_notes` = đúng hàm truy hồi lai của pipeline, `get_section` = đọc nguyên một mục, `list_sections` = mục lục),
tối đa 4 lượt gọi; lượt cuối không cho gọi công cụ để buộc trả lời. Vẫn cùng 5 quy tắc và cùng bước kiểm tra trích dẫn
(đối chiếu với mọi đoạn agent đã đọc). Vì công cụ tìm kiếm là cùng một hàm, khác biệt giữa hai chế độ chỉ đến từ việc
mô hình tự quyết định gọi gì, bao nhiêu lần.

### 7. Đánh giá
- **Bộ câu hỏi**: 15 câu một công ty (3 ý kiến kiểm toán, 3 chính sách kế toán, 6 chi tiết khoản mục, 3 câu tài liệu
  không có) và 3 câu so sánh hai công ty. **Đáp án được lấy bằng cách đọc ảnh trang PDF gốc**, không lấy từ câu trả lời
  của hệ thống.
- **Đối chứng**: cùng câu hỏi, cùng model nhưng không đưa nguồn (LLM thuần).
- **Ablation**: đo Recall@5 và MRR khi bỏ từng thành phần truy hồi.
- **Độ trung thực từng ý**: tách câu trả lời thành từng ý, hỏi một model khác (`gpt-5.4`) xem đoạn được trích có ủng hộ
  ý đó không (tự viết theo ý tưởng của RAGAS, không cài thư viện).
- **Test tự động**: 17 test pytest cho các hàm không gọi API; nhiều case lấy từ lỗi thật ở trên (mẫu La Mã của VNM, cột
  "VND" của MWG, tiêu đề không dấu chấm của FPT, trích dẫn khoảng trang).

---

## 📈 Kết quả

### Dữ liệu

| Chỉ số | Kết quả |
|---|---|
| Trang OCR (báo cáo kiểm toán + thuyết minh) | **258** (FPT 66, HPG 47, VNM 56, MWG 41, KDH 50), 0 trang lỗi |
| Trang scan nằm ngang phát hiện và xoay lại | 20 |
| Số mục / số đoạn | 239 / **466** |
| Mục thuyết minh nhận được so với PDF | FPT 1–39, HPG 1–42, MWG 1–37, KDH 1–41; VNM theo phần La Mã |
| Trang đáp án đối chiếu với ảnh gốc | 12/12 khớp, sau khi sửa trang nằm ngang |

### Hỏi đáp (mô hình trả lời `gpt-5.4-mini`)

| Chỉ số | Pipeline cố định | Agent |
|---|---|---|
| Câu một công ty: đoạn đã đọc chứa trang đáp án (Recall@5) | **12/12** | **12/12** |
| Câu hai công ty: đọc được trang đáp án của cả hai | 0/3 (hỏi lại từng công ty) | 3/3 (~8 đoạn/câu) |
| Từ chối đúng câu ngoài tài liệu | 3/3 | 3/3 |
| Từ chối nhầm câu có trong tài liệu | 0/15 | 0/15 |
| Câu có đáp án là số lớn: chứa đúng con số | 6/7 | 7/7 |
| Trích dẫn không khớp đoạn nguồn | 0 | 1 |
| Ý được đoạn trích dẫn ủng hộ hoàn toàn (model chấm) | 14/14 | 18/22 |
| Độ chính xác câu trả lời (chấm tay) | `answers_to_grade.csv` | `answers_to_grade_agent.csv` |

> Lỗi "bỏ tên công ty" và lỗi "năm 2024" được phát hiện **trên chính bộ câu này** (trước khi sửa: Recall@5 11/12, từ
> chối nhầm 1/12), nên các con số trên là sau khi đã sửa theo bộ đánh giá, không phải trên câu hỏi mới.

### So với LLM không dùng RAG

Cùng model `gpt-5.4-mini`, cùng 18 câu, nhưng không đưa nguồn, thử hai cách dặn:

| | Từ chối câu có đáp án | Chứa đúng con số (7 câu) | Từ chối đúng câu ngoài tài liệu |
|---|---|---|---|
| LLM thuần, dặn "không biết thì từ chối" | 15/15 | 0/7 | 3/3 |
| LLM thuần, không dặn | 0/15 | 0/7 | 0/3 |
| **RAG, pipeline** | **0/15** | **6/7** | **3/3** |
| **RAG, agent** | **0/15** | **7/7** | **3/3** |

Khi được dặn, LLM thuần từ chối mọi câu: an toàn nhưng vô dụng. Khi không dặn, nó không đưa con số lớn (đều nói chưa
có báo cáo để tra) nhưng **bịa các thông tin khác**: nói Hòa Phát và Khang Điền do EY kiểm toán (thực tế là Deloitte và
PwC), máy móc của Vinamilk khấu hao 5–10 năm (thực tế 2–20 năm), và "theo báo cáo" Thế Giới Di Động sẽ mở khoảng 200
cửa hàng Bách Hóa Xanh năm 2026 (báo cáo không có thông tin này). Cùng một model, có nguồn thì trả lời đúng và từ chối
đúng chỗ.

### Đóng góp của từng thành phần truy hồi (ablation)

Trên 12 câu một công ty có đáp án; MRR = trung bình 1 / hạng của đoạn đúng đầu tiên trong 5 đoạn.

| Biến thể | Recall@5 | MRR |
|---|---|---|
| Chỉ vector | 12/12 | 0,96 |
| Chỉ BM25 | 12/12 | 0,94 |
| Lai RRF | 12/12 | 1,00 |
| Lai, **giữ** tên công ty trong câu truy vấn | 11/12 | 0,79 |
| Lai, đoạn **không có** tiêu đề ngữ cảnh | 11/12 | 0,92 |
| Lai, BM25 không thêm cặp âm tiết | 12/12 | 0,96 |
| **Lai + phân luồng (đang dùng)** | **12/12** | **1,00** |

Hai thay đổi có tác dụng rõ nhất là bỏ tên công ty khỏi câu truy vấn và thêm tiêu đề ngữ cảnh. Lai RRF đưa đoạn đúng
lên hạng 1 ở mọi câu, nhưng từng nhánh riêng lẻ cũng tìm đủ 12/12: với 12 câu, chưa thể nói lai tốt hơn hẳn từng nhánh.
Phân luồng không đổi Recall@5/MRR trên bộ này; tác dụng của nó nằm ở nội dung 5 đoạn (bớt đoạn sai ngữ cảnh): sau khi
thêm, câu trả lời của pipeline không còn mượn cụm "chấp nhận toàn phần" của năm 2024.

### Phân tích lỗi còn lại

| Lỗi | Chế độ | Nguyên nhân |
|---|---|---|
| "Chấp nhận toàn phần" lấy từ đoạn về BCTC 2024 | Agent | Đoạn năm 2024 cũng nằm trong Mục 0, phân luồng không loại được |
| Trích dẫn `tr. 20-22` không hợp lệ | Agent | Khoảng trang trải qua hai đoạn; nội dung câu trả lời vẫn đúng |
| Không đọc tiếp "Thuyết minh 1" mà báo cáo kiểm toán FPT dẫn chiếu | Agent | Agent xem mục lục rồi dừng: hành vi nhiều bước chưa ổn định |
| 2 ý bị chấm "không ủng hộ" | Agent | Lỗi của cách chấm: câu kết luận mượn trích dẫn của câu sau; model chấm hiểu nhầm "vay ngắn hạn" |

Model chấm độ trung thực cũng có thể sai, nên nó là công cụ khoanh vùng để đọc lại, không phải điểm số tuyệt đối.

### Đổi mô hình trả lời sang Gemini

Pipeline với `gemini-3.5-flash` (OCR, embedding và chỉ mục giữ nguyên): Recall@5 12/12, 6/7 chứa đúng con số, 2/2 từ
chối đúng, 0 trích dẫn không hợp lệ. 1 câu không chạy được vì gói miễn phí hết hạn mức (lỗi 429) nên không tính. Chế độ
agent với Gemini chưa được thử.

Kết quả từng câu: `eval/results/`.

---

## 🚀 Cài đặt và sử dụng

### Yêu cầu
- Python 3.10+ (đã chạy trên 3.13), hoặc Docker
- API key OpenAI có quyền dùng một model đọc ảnh và một model embedding; tùy chọn: key Gemini cho phần trả lời

### Chạy ứng dụng hỏi đáp

```bash
git clone <địa chỉ repo>
cd <thư mục repo>
python -m venv .venv
.venv\Scripts\activate              # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

Tạo file `.env` từ `.env.example`:

```env
OPENAI_API_KEY=...
OPENAI_MODEL=gpt-5.4-mini
OPENAI_EMBED_MODEL=text-embedding-3-large
LLM_PROVIDER=openai                 # hoặc gemini (chỉ cho phần trả lời)
GEMINI_API_KEY=...
GEMINI_MODEL=gemini-3.5-flash
MAX_QUESTIONS_PER_SESSION=20
```

```bash
python -m src.list_models           # xem tên model key dùng được
python -m src.build_index           # tạo chỉ mục từ data/chunks.jsonl (vài giây)
streamlit run app.py                # mở http://localhost:8501
```

`data/chunks.jsonl` đã có sẵn trong repo nên không cần chạy lại OCR.

### Chạy bằng Docker

```bash
docker compose up --build           # mở http://localhost:8501
APP_PORT=8502 docker compose up -d  # nếu cổng 8501 đang bận (ví dụ đang chạy dự án khác)
```

Image chỉ chứa ứng dụng hỏi đáp và `data/chunks.jsonl` (không có PDF, kết quả OCR hay key). Lần chạy đầu dựng chỉ mục
vào một volume (gọi API embedding một lần), các lần sau dùng lại. API key được truyền lúc chạy từ `.env`.

### Chạy lại pipeline dữ liệu

File PDF không có trong repo. Đặt `<MÃ>_2025.pdf` vào một thư mục rồi chỉ đường dẫn bằng biến môi trường `PDF_DIR`.

```bash
python -m src.find_rotated_pages    # gợi ý trang nằm ngang (xem ảnh rồi ghi vào config.ROTATED_PAGES)
python -m src.ocr_pages             # OCR -> data/ocr/<MÃ>/page_NNN.md (bỏ qua trang đã có)
python -m src.chunk                 # -> data/chunks.jsonl
python -m src.chunk --sample 20     # in 20 đoạn ngẫu nhiên để đọc tay
python -m src.build_index
```

### Đánh giá

```bash
python -m eval.evaluate             # pipeline: Recall@5, từ chối, file để chấm tay
python -m eval.evaluate --mode agent
python -m eval.baseline_no_rag      # so với LLM không dùng RAG
python -m eval.ablation             # đóng góp của từng thành phần truy hồi
python -m eval.faithfulness         # độ trung thực từng ý (--mode agent cho agent)
pip install -r requirements-dev.txt
pytest -q                           # 17 test
```

Thử từng câu từ dòng lệnh:

```bash
python -m src.answer "Công ty kiểm toán của Hòa Phát là ai?"
python -m src.agent "Vay ngắn hạn của Vinamilk và Thế Giới Di Động, bên nào lớn hơn?"
python -m src.retrieve "Chính sách khấu hao của Vinamilk"   # xem hạng vector / BM25 / RRF
```

---

## 📁 Cấu trúc thư mục

```
├── app.py                    # giao diện Streamlit (chat, 👍/👎, giới hạn câu hỏi)
├── tickers.json              # 5 doanh nghiệp, ngành, tên gọi thường dùng
├── Dockerfile, docker-compose.yml, docker-entrypoint.sh
├── assets/                   # sơ đồ kiến trúc, sơ đồ agent
├── src/                      # dựng dữ liệu, truy hồi, trả lời, agent
├── data/
│   ├── ocr/<MÃ>/page_NNN.md  # văn bản OCR từng trang
│   ├── ocr_check.csv         # so tay OCR với ảnh gốc, 3 trang mỗi công ty
│   └── chunks.jsonl          # 466 đoạn kèm metadata
├── eval/
│   ├── questions.csv         # 15 câu một công ty, đáp án đọc từ PDF
│   ├── questions_multi.csv   # 3 câu so sánh hai công ty
│   ├── evaluate.py, baseline_no_rag.py, ablation.py, faithfulness.py
│   └── results/              # kết quả đánh giá
└── tests/                    # pytest
```

---

## ⚠️ Giới hạn

- **Bộ đánh giá nhỏ** (15 + 3 câu): chỉ đủ phát hiện lỗi lớn, không đủ so sánh các cấu hình. Hai lỗi đã sửa được phát
  hiện trên chính bộ này; cần một bộ câu hỏi mới, chưa xem, để đo lại. Bộ câu hai công ty chỉ có 3 câu, chưa đủ để kết
  luận agent tốt hơn pipeline nói chung.
- **OCR bằng mô hình ngôn ngữ** có thể đọc sai hoặc "sửa" chữ mà không đánh dấu `[?]` (cả 258 trang không có dấu `[?]`
  nào, điều đó không chứng minh là chép đúng hết). Lỗi lệch dòng trên trang nằm ngang chỉ được phát hiện nhờ đối chiếu
  với ảnh gốc.
- **Kiểm tra trích dẫn bằng code chỉ là kiểm tra hình thức** (trích dẫn trỏ tới đoạn có thật); kiểm tra nội dung dựa vào
  một model chấm, cũng có thể sai.
- **Số trang trong trích dẫn là số thứ tự trang trong file PDF**, có thể lệch với số in ở chân trang.
- Danh sách trang ba bảng chính và trang nằm ngang được xác định riêng cho 5 file này; bộ chia đoạn có xử lý riêng cho
  từng mẫu trình bày. Thêm công ty mới cần kiểm tra lại.
- Pipeline cố định chỉ trả lời câu về một công ty; agent chậm và tốn hơn (2–4 lượt gọi mô hình mỗi câu), đường đi có
  thể khác giữa các lần chạy.
- Phân luồng bằng từ khóa; hỏi nối tiếp chỉ ghép với một câu hỏi trước.
- Bảng rất lớn được giữ nguyên trong một đoạn nên có đoạn dài ~3.700 ký tự.
- OCR và embedding phụ thuộc API OpenAI.
- Đây là công cụ tra cứu, **không phải tư vấn đầu tư**.

---

## 🗺️ Hướng phát triển

- Đo lại trên một bộ câu hỏi mới, lớn hơn, chưa dùng để sửa hệ thống; dùng phản hồi 👍/👎 làm nguồn câu hỏi thật.
- Thử model embedding chạy trên máy và so Recall@5 với bản hiện tại.
- Kiểm tra cộng dồn bảng tự động (tổng các dòng con = dòng tổng) để phát hiện lỗi OCR mà không cần đọc tay.
- Chia đoạn theo tiểu mục (2.6, 2.8…) để trích dẫn chính xác hơn trong các mục chính sách dài.
- Mở rộng sang BCTC 2024 để so sánh giữa các năm, và thêm các doanh nghiệp của dự án Text-to-SQL.
- Kết hợp với dự án Text-to-SQL: số liệu ba bảng chính từ SQL, giải thích từ thuyết minh.

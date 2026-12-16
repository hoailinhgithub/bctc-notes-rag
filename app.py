"""Giao diện hỏi đáp thuyết minh và ý kiến kiểm toán BCTC (dạng chat). Chạy: streamlit run app.py

Màu chủ đạo nằm trong .streamlit/config.toml; phần CSS bên dưới chỉ chỉnh hình dáng (bo góc, bóng, thẻ trích dẫn).
"""
import csv
import html
import re
from datetime import datetime

import streamlit as st

from src import config
from src.agent import agent_answer
from src.answer import CITATION, answer_question, source_label
from src.retrieve import detect_ticker

MODES = {
    "Pipeline": (answer_question, "Nhanh, lặp lại được. Mỗi câu hỏi về một công ty."),
    "Agent": (agent_answer, "LLM tự gọi công cụ tìm kiếm; hỏi được câu so sánh hai công ty. Chậm hơn."),
}
EXAMPLES = [
    ("🧾", "Ý kiến kiểm toán", "Báo cáo kiểm toán BCTC hợp nhất 2025 của FPT có đoạn vấn đề cần nhấn mạnh không?"),
    ("📐", "Chính sách kế toán", "Thời gian hữu dụng của máy móc thiết bị tại Vinamilk là bao nhiêu năm?"),
    ("🏦", "Chi tiết khoản mục", "Tổng số dư vay ngắn hạn của Thế Giới Di Động tại 31/12/2025 là bao nhiêu?"),
    ("⚖️", "So sánh (agent)", "Công ty kiểm toán BCTC hợp nhất 2025 của Hòa Phát và của Khang Điền là ai?"),
]

CSS = """
<style>
#MainMenu, footer, [data-testid="stStatusWidget"] {visibility: hidden;}
.block-container {max-width: 860px; padding-top: 2rem; padding-bottom: 6rem;}

/* Khung tiêu đề */
.hero {background: linear-gradient(135deg, #4F46E5 0%, #7C3AED 100%); color: #fff; border-radius: 20px;
       padding: 26px 30px; margin-bottom: 18px; box-shadow: 0 10px 30px rgba(79, 70, 229, .25);}
.hero h1 {color: #fff; font-size: 1.65rem; margin: 0 0 6px 0; padding: 0; line-height: 1.3;}
.hero p {margin: 0; opacity: .92; font-size: .95rem;}
.hero.compact {padding: 14px 22px; border-radius: 16px;}
.hero.compact h1 {font-size: 1.15rem; margin: 0;}
.chips {margin-top: 14px; display: flex; flex-wrap: wrap; gap: 8px;}
.chip {background: rgba(255,255,255,.18); border: 1px solid rgba(255,255,255,.35); border-radius: 999px;
       padding: 3px 12px; font-size: .8rem; color: #fff;}

/* Tin nhắn */
[data-testid="stChatMessage"] {background: #fff; border: 1px solid #ECEEF5; border-radius: 16px;
       padding: 14px 18px; box-shadow: 0 2px 10px rgba(17, 24, 39, .04); margin-bottom: 10px;}
[data-testid="stChatMessage"]:has(.user-msg) {background: #EEF2FF;
       border-color: #E0E7FF;}

/* Thẻ trích dẫn trong câu trả lời */
.cite {display: inline-block; background: #EEF2FF; color: #4338CA; border: 1px solid #C7D2FE;
       border-radius: 8px; padding: 0 7px; font-size: .78rem; font-weight: 600; white-space: nowrap;}
.cite.bad {background: #FEF2F2; color: #B91C1C; border-color: #FECACA;}
.meta {color: #6B7280; font-size: .8rem; margin-bottom: 4px;}
.src-head {font-weight: 600; color: #374151; margin-bottom: 4px;}
[data-testid="stExpander"] table {display: block; overflow-x: auto; max-width: 100%; font-size: .8rem;}
[data-testid="stExpander"] th, [data-testid="stExpander"] td {padding: 4px 8px !important; white-space: nowrap;}

/* Thẻ câu hỏi mẫu */
div[data-testid="stButton"] > button[kind="secondary"] {border-radius: 14px; border: 1px solid #E5E7EB;
       background: #fff; text-align: left; justify-content: flex-start; min-height: 74px;
       box-shadow: 0 2px 8px rgba(17, 24, 39, .04); transition: all .15s;}
div[data-testid="stButton"] > button[kind="secondary"] p {white-space: normal; text-overflow: clip;
       overflow: visible; font-size: .88rem;}
div[data-testid="stButton"] > button[kind="secondary"]:hover {border-color: #A5B4FC;
       box-shadow: 0 6px 18px rgba(79, 70, 229, .12); transform: translateY(-1px);}
section[data-testid="stSidebar"] {border-right: 1px solid #ECEEF5;}
</style>
"""

st.set_page_config(page_title="Hỏi đáp thuyết minh BCTC", page_icon="📑", layout="centered")
st.markdown(CSS, unsafe_allow_html=True)

if "history" not in st.session_state:
    st.session_state.history = []  # mỗi phần tử: dict(question, effective, mode, result)

# ---------- Thanh bên ----------
with st.sidebar:
    st.markdown("### 📑 BCTC Notes RAG")
    mode = st.segmented_control("Chế độ trả lời", list(MODES), default="Pipeline") or "Pipeline"
    st.caption(MODES[mode][1])

    used = len(st.session_state.history)
    st.progress(min(used / config.MAX_QUESTIONS_PER_SESSION, 1.0),
                text=f"Đã hỏi {used}/{config.MAX_QUESTIONS_PER_SESSION} câu trong phiên")
    if st.button("➕  Cuộc hội thoại mới", use_container_width=True, type="primary"):
        st.session_state.history = []
        st.rerun()

    st.markdown("**Doanh nghiệp có dữ liệu**")
    for t, v in config.TICKERS.items():
        st.markdown(f"`{t}` {v['aliases'][0]} · <span style='color:#6B7280'>{v['industry']}</span>",
                    unsafe_allow_html=True)
    st.divider()
    st.caption("Hỏi nối tiếp được: câu không nhắc tên công ty sẽ được hiểu kèm câu hỏi trước "
               "(ví dụ: \"còn đầu năm thì sao?\").")
    st.caption("Câu trả lời chỉ dựa trên tài liệu, không phải tư vấn đầu tư.")


def with_context(question: str) -> str:
    """Hỏi nối tiếp: câu không nhắc công ty nào thì ghép với câu hỏi trước (không gọi thêm LLM).

    Câu hỏi trước mang theo cả công ty lẫn chủ đề, nên truy hồi vẫn tìm đúng mục."""
    if detect_ticker(question) or not st.session_state.history:
        return question
    previous = st.session_state.history[-1]["effective"]
    return f"Câu hỏi trước: {previous} Câu hỏi tiếp: {question}"


def save_feedback(index: int) -> None:
    """Ghi 👍/👎 vào data/feedback.csv: nguồn câu hỏi thật để mở rộng bộ đánh giá."""
    turn = st.session_state.history[index]
    score = st.session_state.get(f"fb_{index}")
    if score is None:
        return
    new_file = not config.FEEDBACK_PATH.exists()
    with config.FEEDBACK_PATH.open("a", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["time", "mode", "question", "effective_question", "answer", "thumbs_up"])
        w.writerow([datetime.now().isoformat(timespec="seconds"), turn["mode"], turn["question"],
                    turn["effective"], turn["result"]["answer"], score])


def render_answer(text: str, invalid: list[str]) -> str:
    """Đổi trích dẫn [MÃ, Mục N, tr. X] thành thẻ màu; trích dẫn không khớp nguồn tô đỏ.

    Văn bản của LLM được escape HTML trước, chỉ thẻ trích dẫn do code tạo ra mới là HTML."""
    def badge(m: re.Match) -> str:
        cls = "cite bad" if m.group(0) in invalid else "cite"
        return f'<span class="{cls}">{m.group(0)[1:-1]}</span>'
    escaped = html.escape(text, quote=False).replace("\n", "  \n")
    return CITATION.sub(badge, escaped)


def show_answer(index: int, turn: dict) -> None:
    result = turn["result"]
    st.markdown(f'<div class="meta">{turn["mode"]}'
                + (" · ↪ nối tiếp câu hỏi trước" if turn["effective"] != turn["question"] else "")
                + "</div>", unsafe_allow_html=True)
    if result["status"] == "ask_company":
        st.info(result["answer"], icon="🏢")
        return
    if result["status"] == "llm_error":
        st.error(result["answer"], icon="⚠️")
    else:
        st.markdown(render_answer(result["answer"], result["invalid"]), unsafe_allow_html=True)
    if any(c.get("bm25_only") for c in result["chunks"]):
        st.caption("Không gọi được API embedding: đoạn nguồn chỉ được tìm bằng từ khóa (BM25).")
    if result["invalid"]:
        st.warning("Trích dẫn tô đỏ không khớp với đoạn nguồn nào; hãy đối chiếu lại với tài liệu.", icon="⚠️")
    elif result["missing_citation"]:
        st.warning("Câu trả lời không có trích dẫn; hãy đối chiếu với các đoạn nguồn.", icon="⚠️")

    if result.get("trace"):
        with st.expander(f"🤖 Agent đã gọi {len(result['trace'])} công cụ"):
            for n, step in enumerate(result["trace"], 1):
                st.markdown(f"**{n}.** `{step}`")
    if result["chunks"]:
        with st.expander(f"📚 {len(result['chunks'])} đoạn nguồn"):
            tabs = st.tabs([f"{c['ticker']} · Mục {c['section_no']} · tr. {c['page_start']}"
                            for c in result["chunks"]])
            for tab, c in zip(tabs, result["chunks"]):
                with tab:
                    st.markdown(f'<div class="src-head">{html.escape(source_label(c))} '
                                f'{html.escape(c["section_title"])}</div>', unsafe_allow_html=True)
                    # Văn bản OCR là markdown nên bảng hiện thành bảng thật; bỏ dòng tiêu đề ngữ cảnh đã hiện ở trên
                    # OCR dùng <br> để xuống dòng trong ô bảng; markdown của Streamlit không nhận HTML nên đổi thành " · "
                    st.markdown(c["text"].split("\n", 1)[-1].replace("<br>", " · "))
    st.feedback("thumbs", key=f"fb_{index}", on_change=save_feedback, args=(index,))


# ---------- Nội dung chính ----------
chips = "".join(f'<span class="chip">{t}' + (f' · {v["aliases"][0]}' if v["aliases"][0] != t else "") + "</span>"
                for t, v in config.TICKERS.items())
if st.session_state.history:  # đang hội thoại: khung tiêu đề gọn để dành chỗ cho câu trả lời
    st.markdown('<div class="hero compact"><h1>📑 Hỏi đáp thuyết minh &amp; ý kiến kiểm toán BCTC</h1></div>',
                unsafe_allow_html=True)
else:
    st.markdown(f"""<div class="hero"><h1>Hỏi đáp thuyết minh &amp; ý kiến kiểm toán BCTC</h1>
<p>BCTC hợp nhất {config.YEAR} đã kiểm toán. Mỗi câu trả lời có trích dẫn mục và trang để bạn tự kiểm tra.</p>
<div class="chips">{chips}</div></div>""", unsafe_allow_html=True)

clicked = None
if not st.session_state.history:
    st.markdown("##### Thử một câu hỏi")
    cols = st.columns(2)
    for i, (icon, label, q) in enumerate(EXAMPLES):
        if cols[i % 2].button(f"{icon} **{label}**  \n{q}", key=f"ex_{i}", use_container_width=True):
            clicked = q

for i, turn in enumerate(st.session_state.history):
    with st.chat_message("user", avatar="🧑‍💼"):
        st.markdown(f'<span class="user-msg"></span>{html.escape(turn["question"])}', unsafe_allow_html=True)
    with st.chat_message("assistant", avatar="📑"):
        show_answer(i, turn)

question = st.chat_input("Hỏi về thuyết minh hoặc báo cáo kiểm toán, ví dụ: Chính sách khấu hao của Vinamilk?")
question = question or clicked
if question and question.strip():
    if len(st.session_state.history) >= config.MAX_QUESTIONS_PER_SESSION:
        st.warning(f"Mỗi phiên được hỏi tối đa {config.MAX_QUESTIONS_PER_SESSION} câu. "
                   "Bấm \"Cuộc hội thoại mới\" hoặc tải lại trang.")
        st.stop()
    question = question.strip()
    # Câu mẫu so sánh hai công ty cần chế độ agent
    if clicked and len(detect_ticker(question)) > 1:
        mode = "Agent"
    effective = with_context(question)
    with st.chat_message("user", avatar="🧑‍💼"):
        st.markdown(f'<span class="user-msg"></span>{html.escape(question)}', unsafe_allow_html=True)
    with st.chat_message("assistant", avatar="📑"):
        status = "Agent đang chọn công cụ và đọc thuyết minh..." if mode == "Agent" else "Đang tìm trong thuyết minh..."
        with st.spinner(status):
            try:
                result = MODES[mode][0](effective)
            except Exception as exc:  # lỗi API: báo cho người dùng thay vì làm sập trang
                st.error(f"Không gọi được mô hình: {exc}", icon="⚠️")
                st.stop()
    st.session_state.history.append({"question": question, "effective": effective, "mode": mode, "result": result})
    st.rerun()  # vẽ lại từ lịch sử để câu trả lời mới có cùng giao diện (thẻ nguồn, 👍/👎)

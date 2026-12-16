"""Giao diện hỏi đáp thuyết minh và ý kiến kiểm toán BCTC (dạng chat). Chạy: streamlit run app.py"""
import csv
from datetime import datetime

import streamlit as st

from src import config
from src.agent import agent_answer
from src.answer import answer_question, source_label
from src.retrieve import detect_ticker

MODES = {"Pipeline cố định": answer_question, "Agent (tự gọi công cụ, hỏi được nhiều công ty)": agent_answer}

st.set_page_config(page_title="Hỏi đáp thuyết minh BCTC", page_icon="📑")
st.title("Hỏi đáp thuyết minh & ý kiến kiểm toán BCTC")
st.caption(f"BCTC hợp nhất {config.YEAR} đã kiểm toán của: "
           + ", ".join(f"{t} ({v['aliases'][0]})" for t, v in config.TICKERS.items())
           + ". Câu trả lời chỉ dựa trên tài liệu, có trích dẫn mục và trang; không phải tư vấn đầu tư.")

with st.sidebar:
    mode = st.radio("Chế độ", list(MODES))
    st.caption("Câu hỏi nối tiếp không nhắc tên công ty sẽ được hiểu kèm câu hỏi trước "
               "(ví dụ: \"còn năm trước thì sao?\").")
    if st.button("Cuộc hội thoại mới"):
        st.session_state.history = []

if "history" not in st.session_state:
    st.session_state.history = []  # mỗi phần tử: dict(question, effective, mode, result)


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


def show_answer(index: int, turn: dict) -> None:
    result = turn["result"]
    if turn["effective"] != turn["question"]:
        st.caption(f"Hiểu là: {turn['effective']}")
    if result["status"] == "ask_company":
        st.info(result["answer"])
        return
    if result["status"] == "llm_error":
        st.error(result["answer"])
    else:
        st.markdown(result["answer"])
    if any(c.get("bm25_only") for c in result["chunks"]):
        st.caption("Không gọi được API embedding: đoạn nguồn chỉ được tìm bằng từ khóa (BM25).")
    if result["invalid"]:
        st.warning("Có trích dẫn không khớp với đoạn nguồn nào: " + ", ".join(result["invalid"])
                   + ". Hãy đối chiếu lại với tài liệu.")
    elif result["missing_citation"]:
        st.warning("Câu trả lời không có trích dẫn; hãy đối chiếu lại với các đoạn nguồn bên dưới.")
    if result.get("trace"):
        with st.expander(f"Các bước agent đã làm ({len(result['trace'])} lượt gọi công cụ)"):
            for step in result["trace"]:
                st.code(step, language=None)
    with st.expander(f"{len(result['chunks'])} đoạn nguồn"):
        for i, c in enumerate(result["chunks"], 1):
            st.markdown(f"**{i}. {source_label(c)} {c['section_title']}**")
            st.text(c["text"])
    st.feedback("thumbs", key=f"fb_{index}", on_change=save_feedback, args=(index,))


for i, turn in enumerate(st.session_state.history):
    with st.chat_message("user"):
        st.markdown(turn["question"])
    with st.chat_message("assistant"):
        show_answer(i, turn)

question = st.chat_input("Ví dụ: Chính sách khấu hao tài sản cố định của Vinamilk?")
if question and question.strip():
    if len(st.session_state.history) >= config.MAX_QUESTIONS_PER_SESSION:
        st.warning(f"Mỗi phiên được hỏi tối đa {config.MAX_QUESTIONS_PER_SESSION} câu. "
                   "Tải lại trang để bắt đầu phiên mới.")
        st.stop()
    question = question.strip()
    effective = with_context(question)
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("Đang tìm trong thuyết minh..."):
            try:
                result = MODES[mode](effective)
            except Exception as exc:  # lỗi API: báo cho người dùng thay vì làm sập trang
                st.error(f"Không gọi được mô hình: {exc}")
                st.stop()
        turn = {"question": question, "effective": effective, "mode": mode, "result": result}
        st.session_state.history.append(turn)
        show_answer(len(st.session_state.history) - 1, turn)

"""Giao diện hỏi đáp thuyết minh và ý kiến kiểm toán BCTC. Chạy: streamlit run app.py"""
import streamlit as st

from src import config
from src.agent import agent_answer
from src.answer import answer_question, source_label

st.set_page_config(page_title="Hỏi đáp thuyết minh BCTC", page_icon="📑")
st.title("Hỏi đáp thuyết minh & ý kiến kiểm toán BCTC")
st.caption(f"BCTC hợp nhất {config.YEAR} đã kiểm toán của: "
           + ", ".join(f"{t} ({v['aliases'][0]})" for t, v in config.TICKERS.items())
           + ". Câu trả lời chỉ dựa trên tài liệu, có trích dẫn mục và trang; không phải tư vấn đầu tư.")

mode = st.radio("Chế độ", ["Pipeline cố định", "Agent (tự gọi công cụ, hỏi được nhiều công ty)"],
                horizontal=True)
question = st.text_input("Câu hỏi", placeholder="Ví dụ: Chính sách khấu hao tài sản cố định của Vinamilk?")
if st.button("Hỏi", type="primary") and question.strip():
    with st.spinner("Đang tìm trong thuyết minh..."):
        try:
            ask = answer_question if mode == "Pipeline cố định" else agent_answer
            result = ask(question.strip())
        except Exception as exc:  # lỗi API: báo cho người dùng thay vì làm sập trang
            st.error(f"Không gọi được mô hình: {exc}")
            st.stop()

    if result["status"] == "ask_company":
        st.info(result["answer"])
        st.stop()

    st.markdown(result["answer"])
    if result["invalid"]:
        st.warning("Có trích dẫn không khớp với đoạn nguồn nào: " + ", ".join(result["invalid"])
                   + ". Hãy đối chiếu lại với tài liệu.")
    elif result["missing_citation"]:
        st.warning("Câu trả lời không có trích dẫn; hãy đối chiếu lại với các đoạn nguồn bên dưới.")

    if result.get("trace"):
        with st.expander(f"Các bước agent đã làm ({len(result['trace'])} lượt gọi công cụ)"):
            for step in result["trace"]:
                st.code(step, language=None)

    st.subheader(f"{len(result['chunks'])} đoạn nguồn")
    for i, c in enumerate(result["chunks"], 1):
        with st.expander(f"{i}. {source_label(c)} {c['section_title']}"):
            st.text(c["text"])

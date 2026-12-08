import streamlit as st

from analyzer import analyze

st.set_page_config(page_title="Text Analyzer (Streamlit POC)")
st.title("Text Analyzer — Streamlit")

text = st.text_area("Enter text", placeholder="I love this great product")
if st.button("Analyze"):
    if not text.strip():
        st.warning("Please enter non-whitespace text.")
    else:
        result = analyze(text)
        col1, col2, col3 = st.columns(3)
        col1.metric("Words", result["words"])
        col2.metric("Characters", result["characters"])
        col3.metric("Sentiment", result["sentiment"])
        st.json(result)

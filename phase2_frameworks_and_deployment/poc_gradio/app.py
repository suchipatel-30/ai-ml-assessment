import gradio as gr

from analyzer import analyze


def run(text: str):
    if not text or not text.strip():
        return {"error": "Please enter some text"}
    return analyze(text)


demo = gr.Interface(
    fn=run,
    inputs=gr.Textbox(lines=5, label="Text", placeholder="I love this great product"),
    outputs=gr.JSON(label="Analysis"),
    title="Text Analyzer — Gradio",
    description="Word stats and simple lexicon-based sentiment.",
    examples=[["I love this great product"], ["This is the worst, most boring thing"]],
    flagging_mode="never",
)

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860)

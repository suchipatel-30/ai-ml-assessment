from flask import Flask, jsonify, render_template_string, request

from analyzer import analyze

app = Flask(__name__)

PAGE = """
<!doctype html><title>Text Analyzer (Flask POC)</title>
<body style="font-family:sans-serif;max-width:640px;margin:40px auto">
<h2>Text Analyzer &mdash; Flask</h2>
<form method="post">
  <textarea name="text" rows="5" style="width:100%" placeholder="Type something...">{{ text }}</textarea><br>
  <button type="submit">Analyze</button>
</form>
{% if error %}<p role="alert" style="color:#b42318">{{ error }}</p>{% endif %}
{% if result %}<h3>Result</h3><pre>{{ result | tojson(indent=2) }}</pre>{% endif %}
<p><small>JSON API: POST /api/analyze {"text": "..."}</small></p>
</body>
"""


@app.route("/", methods=["GET", "POST"])
def index():
    text = request.form.get("text", "")
    result = analyze(text) if text.strip() else None
    error = "Please enter non-whitespace text." if request.method == "POST" and result is None else None
    return render_template_string(PAGE, text=text, result=result, error=error)


@app.post("/api/analyze")
def api_analyze():
    data = request.get_json(silent=True) or {}
    text = data.get("text", "")
    if not isinstance(text, str) or not text.strip():
        return jsonify(error="'text' is required"), 400
    return jsonify(analyze(text))


@app.get("/health")
def health():
    return jsonify(status="ok")


if __name__ == "__main__":
    app.run(debug=True, port=5000)

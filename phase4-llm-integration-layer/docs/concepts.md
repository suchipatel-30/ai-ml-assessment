# Core concepts: tokens, context windows, inference, cost

## Tokens
LLMs do not read characters or words; they read **tokens** - sub-word chunks produced by a tokenizer.
Rule of thumb for English: **1 token ≈ 4 characters ≈ 0.75 words** (100 tokens ≈ 75 words). Code, non-English
text and numbers usually need more tokens per character. Different models use different tokenizers, so the same
text can have different token counts on Gemini vs. Llama.
*Input tokens* are what you send (system prompt + history + question). *Output tokens* are what the model generates.

## Context window
The maximum number of tokens the model can consider at once: **prompt + generated output must fit**.
Examples (verify current values): hosted Gemini Flash-class models: about 1M tokens; small local models via Ollama: commonly 4K-128K
depending on the model and the `num_ctx` setting (Ollama defaults are small, so the layer sets `num_ctx` explicitly).
Exceeding it causes errors or silent truncation. The layer checks `estimated_prompt + max_tokens <= context_window`
before every call and raises `ContextLengthExceeded`.
Long conversations need trimming/summarising because history is re-sent on every call (stateless APIs).

## Inference
*Inference* = running the trained model to produce output. It has two phases:
1. **Prefill** - the whole prompt is processed in parallel (cost grows with input length; drives *time-to-first-token*).
2. **Decode** - tokens are generated **one at a time** (drives total latency; roughly linear in output tokens).
Hence latency ≈ prefill(input) + n_output × per-token-time (+ network for hosted, + model load for local).
Hosted: runs on the vendor's GPUs, you pay per token. Local: runs on your hardware, no per-token fee but you pay in
hardware, electricity and usually lower speed/quality for small models. Temperature controls randomness
(0 = near-deterministic, used for benchmarking).

## Cost calculation
```
cost = input_tokens/1e6 × input_price_per_MTok  +  output_tokens/1e6 × output_price_per_MTok
```
Output tokens are typically 3-5× more expensive than input tokens. Example with $1 / $5 per MTok:
2,000 input + 500 output = 0.002 + 0.0025 = **$0.0045** per call → $4.50 per 1,000 calls.
For local models the marginal token price is $0, so the layer optionally adds an amortised
`hardware_cost_per_hour × latency` estimate to allow a fair comparison. Cost-saving levers: shorter prompts,
`max_tokens` limits, smaller models for easy tasks, caching, batching.

## How this layer uses them
| Concept | Where |
|---|---|
| Token estimate / provider-reported usage | `tokens.py`, `Usage` in every `LLMResponse` |
| Context guard | `tokens.check_context`, called in `LLMProvider.generate` |
| Latency | measured with `time.perf_counter()` around the backend call |
| Cost | `pricing.calculate_cost`, prices from `config.yaml` |
| Per-call log | `client.py` → `logs/llm_calls.jsonl` |

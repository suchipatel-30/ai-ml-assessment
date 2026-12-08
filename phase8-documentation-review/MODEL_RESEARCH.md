# Model Research & Deployment Comparison (Open-Source vs. Hosted)

A comparative study of **5 popular LLMs** (3 open-weight local models + 2 hosted API models, plus a brief benchmark reference to Anthropic Claude Haiku) and an operational analysis of **open-source vs. hosted deployment**.

---

## 1. Five Popular Models Researched

| Model | Deployment | Context Window | License / Pricing | Primary Strengths | Typical Weaknesses |
|---|---|---|---|---|---|
| **Qwen 2.5 (7B)** | Open-source (Ollama / vLLM) | **128K** tokens (8K output) | **Apache 2.0** (free commercial & derivative use) | Strong instruction following, SQL generation, JSON formatting, multilingual | Needs ~6–8 GB RAM/VRAM (Q4); slower on CPU-only laptops |
| **Llama 3.2 (3B)** | Open-source (Ollama / llama.cpp) | **128K** tokens | **Llama 3.2 Community License** (free up to large MAU cap; attribution required) | Very fast on CPU/edge (~2–3 GB RAM); good for simple chat, extraction, and routing | Struggles on multi-step reasoning, complex SQL, and strict judge JSON schemas |
| **Gemma 3 (4B / 12B / 27B)** | Open-weights (Ollama / Hugging Face) | **128K** (4B/12B/27B) · **32K** (270M/1B) | **Gemma Terms of Use** (permissive commercial with acceptable-use rules) | High quality-per-parameter; multimodal vision support on 4B+ | Custom terms (not OSI Apache/MIT); 12B/27B need substantial VRAM |
| **Google Gemini Flash-Lite / Flash** | Hosted API (Google AI Studio / Vertex AI) | **1,000,000** tokens | Free tier (rate-limited) · Paid ~$0.10–$1.50 / 1M in, ~$0.40–$9.00 / 1M out | Massive 1M context, native multimodal (text/image/audio/video), zero local hardware | Data leaves network; free tier has RPM/daily caps and product-improvement terms |
| **OpenAI GPT-4o mini** | Hosted API (OpenAI) | **128K** tokens (16K output) | ~$0.15 / 1M in, ~$0.60 / 1M out (50% cache & batch discounts) | Very reliable structured JSON, tool calling, vision input, low cloud latency | Vendor lock-in, ongoing per-token OpEx, requires external internet |

*(Note: Anthropic's **Claude Haiku 5.5** sits in the same lightweight hosted tier with a **1M token** context window and ~$0.10/1M input, ~$0.50/1M output for prompts under 100K tokens. Pricing figures reflect published vendor tiers at research time and should be verified against vendor pricing pages before budgeting.)*

### Insights Observed Across Phases 4–7
- **SQL & Structured Judge Tasks (Phases 5–6):** `qwen2.5:7b` handled strict JSON schema generation (RAGAS / DeepEval) and PostgreSQL query synthesis noticeably more reliably than 3B-class models.
- **Lightweight Edge & Gift Routing (Phases 4 & 7):** `llama3.2:3b` and `qwen2.5:3b` run comfortably on consumer laptops when paired with deterministic validation layers (e.g., Phase 7 validates every recommended product ID against PostgreSQL rather than trusting raw LLM output).
- **Long-Context & Zero-Hardware Prototyping (Phase 4):** Gemini Flash-Lite provides a 1M-token window without GPU provisioning, making it ideal for bursts and long-document tests when data sensitivity permits.

---

## 2. Open-Source (Self-Hosted / Local) vs. Hosted API Deployment

| Dimension | Open-Source (Ollama / vLLM / Self-Hosted GPU) | Hosted API (Gemini / OpenAI / Anthropic) |
|---|---|---|
| **Cost Model** | **CapEx / Fixed Infra:** $0 per token; pay for GPUs, RAM, electricity, and ops engineering. Cheaper at steady high volume. | **OpEx / Pay-Per-Token:** $0 upfront hardware; scales linearly with usage. Cheaper for spiky, low-to-medium traffic. |
| **Privacy & Compliance** | **Maximum control:** Data never leaves your VPC or laptop (critical for healthcare, finance, internal DBs like Phase 6). | **Third-party processor:** Requires enterprise BAA/zero-retention contracts; free tiers may log prompts. |
| **Latency & Cold Start** | Fast when warm on GPU; first call after idle incurs model load (20–60s on CPU). | Consistent sub-second TTFT, subject to public internet jitter and rate-limit throttling. |
| **Scalability** | Bounded by your GPU count and VRAM; requires autoscaling, load balancing, and quantization tuning. | Instant elastic scaling across millions of tokens per minute (up to quota limits). |
| **Accuracy & Capability** | Strong at 7B–70B+ for focused RAG/SQL/classification; frontier reasoning still trails top hosted models. | Immediate access to frontier reasoning, 1M+ context windows, and native multimodal APIs. |
| **Operational Overhead** | High: manage CUDA/drivers, model pulls, memory limits (`num_ctx`), and upgrades. | Low: HTTP API key + retry/backoff handling (`LLMClient` in Phase 4). |
| **Vendor Lock-in** | Minimal (standard OpenAI-compatible or Ollama REST interfaces; weights are portable). | Moderate to high if tied to proprietary assistants/caching APIs (mitigated by Phase 4's `LLMProvider`). |

---

## 3. Practical Deployment Decision Matrix

| Scenario | Recommended Strategy | Why |
|---|---|---|
| **Internal DB / Confidential Docs (Phase 6)** | **Open-Source Local / VPC** (`qwen2.5:7b` + `nomic-embed-text`) | Sensitive schemas and internal PDFs stay inside the network with zero per-token cost. |
| **High-Volume Routine Triage / Search** | **Classical ML / Small Embeddings** (Phase 3 `LinearSVC`, Phase 7 `MiniLM`/`SigLIP 2`) | Sub-10 ms CPU inference beats *any* generative LLM on latency and cost. |
| **Complex Reasoning, 1M Context, or Spiky Traffic** | **Hosted API** (Gemini Flash / GPT-4o mini) | Avoids GPU provisioning and delivers higher accuracy on hard open-ended tasks. |
| **Production SaaS Avoiding Lock-In (Phase 4)** | **Hybrid via Abstraction Layer** (`LLMClient`) | Route simple/private tasks to local Ollama and complex/burst tasks to hosted APIs—switchable by config without code changes. |

"""Run:  python examples/basic_usage.py            (uses active_provider in config.yaml)
        LLM_PROVIDER=ollama python examples/basic_usage.py   (switch via env, no code change)
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from llm_layer import LLMClient

client = LLMClient.from_config(verbose=True)
resp = client.chat("Explain what a context window is in one sentence.", max_tokens=100)
print(resp.text)
print(f"\n{resp.provider}/{resp.model}: {resp.usage.total_tokens} tokens, "
      f"{resp.latency_s*1000:.0f} ms, ${resp.cost.total_usd:.6f}")

"""Shows how to plug in a NEW provider (e.g. an OpenAI-compatible API) in ~15 lines."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from llm_layer import LLMProvider, register_provider, Usage


@register_provider("echo")
class EchoProvider(LLMProvider):
    def _complete(self, request):
        text = request.messages[-1].content.upper()
        return text, None, {}        # usage=None -> layer estimates tokens automatically


# Then in config.yaml:
#   providers:
#     my_echo: {type: echo, model: echo-1}
# and set active_provider: my_echo

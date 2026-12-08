"""Provider-agnostic exception hierarchy."""


class LLMError(Exception):
    """Base error. `retryable` tells the client whether a retry makes sense."""
    retryable = False


class ConfigError(LLMError):
    pass


class AuthenticationError(LLMError):
    pass


class ContextLengthExceeded(LLMError):
    pass


class RateLimitError(LLMError):
    retryable = True


class ProviderUnavailable(LLMError):
    """Network failure, 5xx, local server not running, etc."""
    retryable = True


class ProviderError(LLMError):
    pass

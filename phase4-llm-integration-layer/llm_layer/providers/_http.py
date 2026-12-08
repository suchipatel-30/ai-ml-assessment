import httpx

from ..errors import (AuthenticationError, ContextLengthExceeded, ProviderError,
                      ProviderUnavailable, RateLimitError)


def raise_for_status(resp: httpx.Response) -> None:
    if resp.status_code < 400:
        return
    body = resp.text[:500]
    code = resp.status_code
    if code in (401, 403):
        raise AuthenticationError(f"{code}: {body}")
    if code == 429:
        raise RateLimitError(f"429: {body}")
    if code >= 500:
        raise ProviderUnavailable(f"{code}: {body}")
    low = body.lower()
    if code in (400, 413) and ("too long" in low or "context" in low):
        raise ContextLengthExceeded(f"{code}: {body}")
    raise ProviderError(f"{code}: {body}")

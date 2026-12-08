"""Dependency injection in one small example.

Without DI the service creates its own sender, so it is welded to SMTP and
cannot be tested without sending real e-mail. With DI the sender is passed in
(*injected*), so production code and tests can supply different ones.
"""

from __future__ import annotations

from typing import Protocol


class MessageSender(Protocol):
    def send(self, to: str, body: str) -> None: ...


# --- Without DI (the problem) -------------------------------------------
class TightlyCoupledWelcomeService:
    def __init__(self) -> None:
        self._sender = SmtpSender()  # hard-wired dependency

    def welcome(self, user: str) -> None:
        self._sender.send(user, f"Welcome, {user}!")


# --- With DI (the fix) -----------------------------------------------------
class SmtpSender:
    def send(self, to: str, body: str) -> None:
        print(f"SMTP -> {to}: {body}")  # imagine a real SMTP call here


class FakeSender:
    """Test double: records messages instead of sending them."""

    def __init__(self) -> None:
        self.outbox: list[tuple[str, str]] = []

    def send(self, to: str, body: str) -> None:
        self.outbox.append((to, body))


class WelcomeService:
    def __init__(self, sender: MessageSender) -> None:  # constructor injection
        self._sender = sender

    def welcome(self, user: str) -> None:
        self._sender.send(user, f"Welcome, {user}!")


if __name__ == "__main__":
    WelcomeService(SmtpSender()).welcome("asha@example.com")  # production wiring
    fake = FakeSender()
    WelcomeService(fake).welcome("test@example.com")  # test wiring
    print("captured:", fake.outbox)

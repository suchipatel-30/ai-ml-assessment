"""OOP in one small example: a notification system.

Encapsulation  - a channel hides how it delivers a message.
Abstraction    - ``Notifier`` defines *what* every channel must do.
Inheritance    - concrete channels extend the abstraction.
Polymorphism   - callers use any channel through the same interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod


class Notifier(ABC):  # abstraction
    def __init__(self, name: str) -> None:
        self._name = name  # encapsulated state (leading underscore = internal)
        self._sent: list[str] = []

    @property
    def sent_count(self) -> int:
        return len(self._sent)

    def send(self, message: str) -> str:
        """Template method: shared behaviour, with a hook for subclasses."""
        formatted = self._format(message)
        self._sent.append(formatted)
        return formatted

    @abstractmethod
    def _format(self, message: str) -> str: ...


class EmailNotifier(Notifier):  # inheritance
    def _format(self, message: str) -> str:
        return f"[EMAIL via {self._name}] Subject: {message}"


class SmsNotifier(Notifier):
    def _format(self, message: str) -> str:
        return f"[SMS via {self._name}] {message[:40]}"


def broadcast(channels: list[Notifier], message: str) -> list[str]:
    """Polymorphism: works with any Notifier, present or future."""
    return [channel.send(message) for channel in channels]


if __name__ == "__main__":
    for line in broadcast(
        [EmailNotifier("smtp"), SmsNotifier("twilio")], "Deployment finished"
    ):
        print(line)

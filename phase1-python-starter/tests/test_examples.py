from dependency_injection_example import FakeSender, WelcomeService
from oop_example import EmailNotifier, SmsNotifier, broadcast


def test_polymorphic_broadcast():
    channels = [EmailNotifier("smtp"), SmsNotifier("twilio")]
    lines = broadcast(channels, "Hello")
    assert lines[0].startswith("[EMAIL") and lines[1].startswith("[SMS")
    assert all(c.sent_count == 1 for c in channels)


def test_injected_fake_captures_message():
    fake = FakeSender()
    WelcomeService(fake).welcome("a@b.c")
    assert fake.outbox == [("a@b.c", "Welcome, a@b.c!")]

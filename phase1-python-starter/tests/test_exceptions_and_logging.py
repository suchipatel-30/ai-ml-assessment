import json
import logging

from fileengine.core.exceptions import FileEngineError, ParseError, ReadError
from fileengine.core.logging_setup import JsonFormatter, setup_logging


def test_exception_hierarchy_and_payload():
    err = ParseError("bad", context={"file": "x.csv"})
    assert isinstance(err, ReadError) and isinstance(err, FileEngineError)
    assert err.to_dict() == {
        "code": "PARSE_ERROR",
        "message": "bad",
        "context": {"file": "x.csv"},
    }


def test_cause_is_chained():
    cause = ValueError("boom")
    assert ReadError("x", cause=cause).__cause__ is cause


def test_json_formatter_includes_extras():
    record = logging.LogRecord(
        "t", logging.INFO, __file__, 1, "hello %s", ("you",), None
    )
    record.input_file = "a.csv"
    data = json.loads(JsonFormatter().format(record))
    assert (
        data["message"] == "hello you"
        and data["input_file"] == "a.csv"
        and data["level"] == "INFO"
    )


def test_setup_logging_creates_rotating_file(tmp_path, settings):
    log_file = tmp_path / "logs" / "app.log"
    setup_logging(settings.model_copy(update={"log_file": log_file}))
    logging.getLogger("fileengine.test").warning("hi", extra={"k": 1})
    for handler in logging.getLogger().handlers:
        handler.flush()
    assert json.loads(log_file.read_text().splitlines()[-1])["k"] == 1
    setup_logging(settings)  # reset handlers so the file can be cleaned up

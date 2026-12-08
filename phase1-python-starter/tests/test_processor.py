import json

import pytest

from fileengine.core.exceptions import (
    FileTooLargeError,
    InputFileError,
    ParseError,
    TransformError,
    UnsupportedFormatError,
)
from fileengine.interfaces import Transformer
from fileengine.processor import FileProcessor
from fileengine.registry import reader_registry, writer_registry


def test_csv_end_to_end(processor, sample_dir):
    result = processor.process(sample_dir / "employees.csv")
    data = json.loads(result.output_path.read_text())
    assert data["schema_version"] == "1.0"
    assert data["source"]["type"] == ".csv"
    assert data["record_count"] == 3 == result.record_count
    first = data["records"][0]
    assert first == {
        "first_name": "Asha",
        "last_name": "Patel",
        "age": 29,
        "salary": 52000.5,
        "is_active": True,
        "employee_id": "007",
    }
    assert data["warnings"] == ["dropped 1 empty record(s)"]


def test_json_end_to_end(processor, sample_dir):
    result = processor.process(sample_dir / "orders.json")
    records = json.loads(result.output_path.read_text())["records"]
    assert records[0]["order_id"] == "A-1001" and records[0]["customer_name"] == "Neha"
    assert len(records) == 2


def test_txt_end_to_end_keeps_text_as_text(processor, sample_dir):
    records = json.loads(
        processor.process(sample_dir / "notes.txt").output_path.read_text()
    )["records"]
    assert [r["line_number"] for r in records] == [1, 3, 4]
    assert all(isinstance(r["text"], str) for r in records)


def test_missing_file(processor, tmp_path):
    with pytest.raises(InputFileError):
        processor.process(tmp_path / "nope.csv")


def test_unsupported_input_and_output(processor, tmp_path):
    f = tmp_path / "a.xyz"
    f.write_text("x")
    with pytest.raises(UnsupportedFormatError, match="Supported"):
        processor.process(f)
    g = tmp_path / "a.txt"
    g.write_text("x")
    with pytest.raises(UnsupportedFormatError):
        processor.process(g, output_format="parquet")


def test_size_limit(settings, tmp_path):
    from fileengine.bootstrap import build_processor

    small = build_processor(settings.model_copy(update={"max_file_size_mb": 1}))
    big = tmp_path / "big.txt"
    big.write_bytes(b"a\n" * 600_000)
    with pytest.raises(FileTooLargeError):
        small.process(big)


def test_parse_error_surfaces(processor, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{")
    with pytest.raises(ParseError):
        processor.process(bad)


def test_failed_write_leaves_no_partial_file(processor, sample_dir, tmp_path):
    target = tmp_path / "blocked"
    target.mkdir()  # a directory where the output file should go
    with pytest.raises(Exception):  # noqa: B017
        processor.process(sample_dir / "notes.txt", output_path=target)
    assert not list(tmp_path.glob("*.tmp")) and not list(target.glob("*.tmp"))


def test_transformer_crash_is_wrapped(settings, sample_dir):
    class Boom(Transformer):
        name = "boom"

        def apply(self, dataset):
            raise RuntimeError("kaput")

    p = FileProcessor(
        readers=reader_registry,
        writers=writer_registry,
        transformers=[Boom()],
        settings=settings,
    )
    with pytest.raises(TransformError, match="boom"):
        p.process(sample_dir / "notes.txt")


def test_logging_records_are_emitted(processor, sample_dir, caplog):
    import logging

    with caplog.at_level(logging.INFO):
        processor.process(sample_dir / "notes.txt")
    assert [r.message for r in caplog.records if r.name == "fileengine.processor"] == [
        "processing started",
        "processing finished",
    ]

from pathlib import Path

from fileengine.models import Dataset, SourceInfo
from fileengine.transformers.drop_empty import DropEmptyRecords
from fileengine.transformers.infer_types import InferTypes, infer_value
from fileengine.transformers.normalize_keys import NormalizeKeys, to_snake_case
from fileengine.transformers.strip_whitespace import StripWhitespace


def ds(records, untyped=False):
    return Dataset(
        source=SourceInfo(path=Path("x.csv"), file_type=".csv", size_bytes=1),
        records=records,
        needs_type_inference=untyped,
    )


def test_strip_whitespace():
    assert StripWhitespace().apply(ds([{"a": "  x ", "b": 1}])).records == [
        {"a": "x", "b": 1}
    ]


def test_snake_case_variants():
    assert [
        to_snake_case(k)
        for k in ["First Name", "firstName", "First-Name", "userID", " "]
    ] == [
        "first_name",
        "first_name",
        "first_name",
        "user_id",
        "field",
    ]


def test_normalize_keys_avoids_collisions():
    out = NormalizeKeys().apply(ds([{"First Name": 1, "first_name": 2}])).records
    assert out == [{"first_name": 1, "first_name_2": 2}]


def test_infer_values():
    assert [
        infer_value(v) for v in ["12", "-3", "1.5", "TRUE", "false", "007", "abc", 5]
    ] == [
        12,
        -3,
        1.5,
        True,
        False,
        "007",
        "abc",
        5,
    ]


def test_infer_types_only_for_untyped_sources():
    assert not InferTypes().supports(ds([], untyped=False))
    assert InferTypes().supports(ds([], untyped=True))


def test_drop_empty_records_adds_warning():
    out = DropEmptyRecords().apply(ds([{"a": ""}, {"a": None, "b": []}, {"a": 0}]))
    assert out.records == [{"a": 0}]
    assert out.warnings == ["dropped 2 empty record(s)"]

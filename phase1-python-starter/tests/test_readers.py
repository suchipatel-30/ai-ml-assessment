import pytest

from fileengine.core.exceptions import ParseError, ReadError
from fileengine.readers.csv_reader import CsvReader
from fileengine.readers.json_reader import JsonReader
from fileengine.readers.txt_reader import TxtReader


def test_csv_reader_handles_bom_and_blank_cells(tmp_path):
    f = tmp_path / "a.csv"
    f.write_bytes("\ufeffname,age\nAsha,30\n,\n".encode("utf-8"))
    assert CsvReader().read(f) == [
        {"name": "Asha", "age": "30"},
        {"name": "", "age": ""},
    ]


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ('[{"a": 1}, {"a": 2}]', [{"a": 1}, {"a": 2}]),
        ('{"a": 1}', [{"a": 1}]),
        ("[1, 2]", [{"value": 1}, {"value": 2}]),
    ],
)
def test_json_reader_shapes(tmp_path, content, expected):
    f = tmp_path / "a.json"
    f.write_text(content)
    assert JsonReader().read(f) == expected


def test_json_reader_reports_location_of_syntax_error(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text('{"a": ')
    with pytest.raises(ParseError, match="line 1"):
        JsonReader().read(f)


def test_txt_reader_skips_blank_lines_but_keeps_numbers(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("one\n\n  two  \n")
    assert TxtReader().read(f) == [
        {"line_number": 1, "text": "one"},
        {"line_number": 3, "text": "  two  "},
    ]


def test_wrong_encoding_gives_read_error(tmp_path):
    f = tmp_path / "a.txt"
    f.write_bytes(b"\xff\xfe\x00bad")
    with pytest.raises(ReadError):
        TxtReader().read(f)

"""The Phase-1 acceptance test: new file type, zero edits to existing code."""

import json

import pytest

from fileengine.core.exceptions import PluginLoadError, RegistryError
from fileengine.interfaces import Reader
from fileengine.plugins import discover_plugins
from fileengine.registry import reader_registry


def test_register_new_reader_with_decorator(processor, tmp_path):
    @reader_registry.register()
    class PipeReader(Reader):
        extensions = (".pipe",)

        def read(self, path):
            return [
                dict(zip(("a", "b"), line.split("|"), strict=False))
                for line in path.read_text().splitlines()
            ]

    try:
        f = tmp_path / "x.pipe"
        f.write_text("1|2\n3|4\n")
        records = json.loads(processor.process(f).output_path.read_text())["records"]
        assert records == [{"a": "1", "b": "2"}, {"a": "3", "b": "4"}]
    finally:
        reader_registry.unregister(".pipe")


def test_register_new_output_format_with_decorator(processor, sample_dir, tmp_path):
    from fileengine.interfaces import Writer
    from fileengine.registry import writer_registry

    @writer_registry.register()
    class LineCountWriter(Writer):
        format_name = "count"
        extension = ".count"

        def write_to(self, dataset, fh):
            fh.write(f"{len(dataset.records)}\n")

    try:
        result = processor.process(sample_dir / "notes.txt", output_format="count")
        assert result.output_path.read_text() == "3\n"
    finally:
        writer_registry.unregister("count")


def test_duplicate_registration_is_rejected():
    with pytest.raises(RegistryError):

        @reader_registry.register(".csv")
        class Impostor(Reader):
            def read(self, path):
                return []


def test_missing_plugin_package_raises():
    with pytest.raises(PluginLoadError):
        discover_plugins(["does_not_exist_pkg"])

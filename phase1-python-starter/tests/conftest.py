from __future__ import annotations

import os
from pathlib import Path

import pytest

from fileengine.bootstrap import build_processor
from fileengine.config.settings import DevSettings, get_settings

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in list(os.environ):
        if key.startswith("FILEENGINE_"):
            monkeypatch.delenv(key)
    get_settings.cache_clear()


@pytest.fixture
def sample_dir() -> Path:
    return SAMPLE_DIR


@pytest.fixture
def settings(tmp_path: Path) -> DevSettings:
    return DevSettings(output_dir=tmp_path / "out")


@pytest.fixture
def processor(settings: DevSettings):  # type: ignore[no-untyped-def]
    return build_processor(settings)

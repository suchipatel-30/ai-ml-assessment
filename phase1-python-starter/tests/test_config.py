import pytest
from pydantic import ValidationError

from fileengine.config.settings import (
    DevSettings,
    Environment,
    ProdSettings,
    StagingSettings,
    get_settings,
)
from fileengine.core.exceptions import ConfigurationError


def test_each_environment_has_its_own_defaults():
    dev = DevSettings()
    staging = StagingSettings()
    prod = ProdSettings()
    assert (dev.environment, staging.environment, prod.environment) == (
        Environment.DEV,
        Environment.STAGING,
        Environment.PROD,
    )
    assert dev.debug and dev.log_level == "DEBUG" and dev.log_format == "console"
    assert staging.log_format == "json" and not staging.debug
    assert prod.log_format == "json" and prod.max_file_size_mb > dev.max_file_size_mb


def test_prod_rejects_debug_mode():
    with pytest.raises(ValidationError):
        ProdSettings(debug=True)
    with pytest.raises(ValidationError):
        ProdSettings(log_level="DEBUG")


def test_env_var_overrides_default(monkeypatch):
    monkeypatch.setenv("FILEENGINE_LOG_LEVEL", "ERROR")
    assert DevSettings().log_level == "ERROR"


def test_get_settings_selects_class_from_env(monkeypatch):
    monkeypatch.setenv("FILEENGINE_ENV", "staging")
    assert isinstance(get_settings(), StagingSettings)
    assert isinstance(get_settings("production"), ProdSettings)


def test_unknown_environment_raises_configuration_error():
    with pytest.raises(ConfigurationError):
        get_settings("moon")


def test_invalid_value_is_wrapped(monkeypatch):
    monkeypatch.setenv("FILEENGINE_MAX_FILE_SIZE_MB", "-5")
    with pytest.raises(ConfigurationError) as info:
        get_settings("dev")
    assert info.value.code == "CONFIG_ERROR"

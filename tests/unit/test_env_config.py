"""env_config 运行时目录覆盖的单测。"""

from pathlib import Path

import pytest

from common.config import env_config

pytestmark = pytest.mark.unit


def test_env_config__log_dir_env_relative__resolves_under_project(monkeypatch):
    """Given .env 指定相对日志目录 When 解析 Then 落到项目根下的 var/logs。"""
    monkeypatch.setenv("OUTPUT_DIR_LOG_DIR", "var/logs")

    resolved = env_config._resolve_var_dir(
        "OUTPUT_DIR_LOG_DIR", env_config.VAR_DIR / "logs"
    )

    assert resolved == env_config.PROJECT_ROOT / "var" / "logs"


def test_env_config__log_dir_env_absolute__kept_as_is(monkeypatch, tmp_path):
    """Given .env 指定绝对日志目录 When 解析 Then 不拼项目根。"""
    absolute = tmp_path / "logs"
    monkeypatch.setenv("OUTPUT_DIR_LOG_DIR", str(absolute))

    resolved = env_config._resolve_var_dir(
        "OUTPUT_DIR_LOG_DIR", env_config.VAR_DIR / "logs"
    )

    assert resolved == Path(absolute)


def test_env_config__log_dir_env_missing__uses_default(monkeypatch):
    """Given 未配置日志目录 When 解析 Then 使用传入的默认目录。"""
    monkeypatch.delenv("OUTPUT_DIR_LOG_DIR", raising=False)
    default = env_config.VAR_DIR / "logs"

    assert env_config._resolve_var_dir("OUTPUT_DIR_LOG_DIR", default) == default

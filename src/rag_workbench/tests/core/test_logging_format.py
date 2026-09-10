import logging

from rag_workbench.core.logger.logging import (
    DATE_FORMAT,
    _AlignedFormatter,
    _ColorFormatter,
    _format_level,
    _should_use_color,
)


def _record(level: int, message: str = "hello") -> logging.LogRecord:
    record = logging.LogRecord(
        name="rag_workbench.tests.core",
        level=level,
        pathname=__file__,
        lineno=1,
        msg=message,
        args=(),
        exc_info=None,
    )
    record.request_id = "abcd1234"
    return record


class TestLevelAlias:
    def test_warning_shortens_to_warn(self):
        assert _format_level("WARNING") == "WARN "

    def test_info_keeps_fixed_width(self):
        assert _format_level("INFO") == "INFO "


class TestAlignedFormatter:
    def test_standard_fields_and_separators(self):
        line = _AlignedFormatter(datefmt=DATE_FORMAT).format(_record(logging.INFO, "启动完成"))
        parts = line.split(" | ")
        assert len(parts) == 5
        assert parts[1] == "INFO "
        assert parts[2] == "abcd1234"
        assert "启动完成" in parts[4]
        assert not line.startswith("\033")


class TestColorFormatter:
    def test_colors_level_when_forced(self, monkeypatch):
        monkeypatch.setenv("FORCE_COLOR", "1")
        monkeypatch.delenv("NO_COLOR", raising=False)
        line = _ColorFormatter(datefmt=DATE_FORMAT).format(_record(logging.ERROR, "失败"))
        assert "\033[31mERROR\033[0m" in line
        assert "\033[2m" in line
        assert "失败" in line

    def test_info_uses_green(self, monkeypatch):
        monkeypatch.setenv("LOG_COLOR", "true")
        monkeypatch.delenv("NO_COLOR", raising=False)
        line = _ColorFormatter(datefmt=DATE_FORMAT).format(_record(logging.INFO, "就绪"))
        assert "\033[32mINFO \033[0m" in line

    def test_no_color_falls_back_to_aligned(self, monkeypatch):
        monkeypatch.setenv("NO_COLOR", "1")
        monkeypatch.setenv("FORCE_COLOR", "1")
        line = _ColorFormatter(datefmt=DATE_FORMAT).format(_record(logging.WARNING, "注意"))
        assert "\033[" not in line
        assert "WARN " in line


class TestShouldUseColor:
    def test_no_color_wins(self, monkeypatch):
        monkeypatch.setenv("NO_COLOR", "1")
        monkeypatch.setenv("FORCE_COLOR", "1")
        assert _should_use_color(None) is False

    def test_force_color_without_tty(self, monkeypatch):
        monkeypatch.delenv("NO_COLOR", raising=False)
        monkeypatch.setenv("FORCE_COLOR", "1")
        assert _should_use_color(object()) is True

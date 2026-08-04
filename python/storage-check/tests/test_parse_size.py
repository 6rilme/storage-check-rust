"""Tests pour parse_size()."""

from __future__ import annotations

import pytest

from storage_check.display import parse_size


class TestParseSize:
    """Tests pour parse_size()."""

    def test_should_parse_bytes(self) -> None:
        assert parse_size("500") == 500
        assert parse_size("0") == 0
        assert parse_size("1024") == 1024

    def test_should_parse_kilobytes(self) -> None:
        assert parse_size("1Ko") == 1024
        assert parse_size("10KO") == 10 * 1024
        assert parse_size("1.5Ko") == int(1.5 * 1024)

    def test_should_parse_megabytes(self) -> None:
        assert parse_size("1Mo") == 1024**2
        assert parse_size("10Mo") == 10 * 1024**2
        assert parse_size("1.5Mo") == int(1.5 * 1024**2)

    def test_should_parse_gigabytes(self) -> None:
        assert parse_size("1Go") == 1024**3
        assert parse_size("2GO") == 2 * 1024**3

    def test_should_parse_terabytes(self) -> None:
        assert parse_size("1To") == 1024**4

    def test_should_raise_on_invalid_format(self) -> None:
        with pytest.raises(ValueError):
            parse_size("abc")
        with pytest.raises(ValueError):
            parse_size("")
        with pytest.raises(ValueError):
            parse_size("10Xo")

    def test_should_accept_octets_unit(self) -> None:
        assert parse_size("512O") == 512
        assert parse_size("1o") == 1

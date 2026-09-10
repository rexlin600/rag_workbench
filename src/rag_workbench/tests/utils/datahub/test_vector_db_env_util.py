import os
from unittest.mock import patch

import pytest

from rag_workbench.utils.datahub.vector_db_env_util import (
    _float_or_none,
    _int_or_none,
    _nonempty,
    build_vector_db_config,
)


class TestIntOrNone:
    def test_valid_integer_string(self):
        assert _int_or_none("42") == 42

    def test_none_returns_none(self):
        assert _int_or_none(None) is None

    def test_empty_string_returns_none(self):
        assert _int_or_none("") is None

    def test_invalid_string_returns_none(self):
        assert _int_or_none("not_a_number") is None

    def test_float_string_returns_none(self):
        assert _int_or_none("3.14") is None

    def test_zero_string(self):
        assert _int_or_none("0") == 0

    def test_negative_integer(self):
        assert _int_or_none("-10") == -10

    @pytest.mark.parametrize("val,expected", [
        ("1", 1),
        ("100", 100),
        ("0", 0),
        (None, None),
        ("abc", None),
    ])
    def test_parametrized(self, val, expected):
        assert _int_or_none(val) == expected


class TestFloatOrNone:
    def test_valid_float_string(self):
        assert _float_or_none("3.14") == 3.14

    def test_integer_string_returns_int(self):
        result = _float_or_none("5")
        assert result == 5
        assert isinstance(result, int)

    def test_none_returns_none(self):
        assert _float_or_none(None) is None

    def test_empty_string_returns_none(self):
        assert _float_or_none("") is None

    def test_invalid_string_returns_none(self):
        assert _float_or_none("abc") is None

    def test_zero_point_five(self):
        result = _float_or_none("0.5")
        assert result == 0.5
        assert isinstance(result, float)

    def test_negative_float(self):
        assert _float_or_none("-1.5") == -1.5

    @pytest.mark.parametrize("val,expected", [
        ("1.0", 1),
        ("2.5", 2.5),
        (None, None),
        ("bad", None),
    ])
    def test_parametrized(self, val, expected):
        assert _float_or_none(val) == expected


class TestNonempty:
    def test_valid_string_returned(self):
        assert _nonempty("milvus_host") == "milvus_host"

    def test_none_returns_none(self):
        assert _nonempty(None) is None

    def test_empty_string_returns_none(self):
        assert _nonempty("") is None

    def test_whitespace_only_returns_whitespace(self):
        result = _nonempty("   ")
        assert result == "   "

    def test_zero_string_is_truthy_and_returned(self):
        assert _nonempty("0") == "0"


class TestBuildVectorDbConfig:
    def test_unsupported_db_returns_empty_dict(self):
        result = build_vector_db_config("unsupported_db")
        assert result == {}

    def test_milvus_host_included_when_set(self):
        with patch.dict(os.environ, {"MILVUS_HOST": "192.168.1.1"}):
            result = build_vector_db_config("Milvus")
        assert result["host"] == "192.168.1.1"

    def test_milvus_port_converted_to_int(self):
        with patch.dict(os.environ, {"MILVUS_PORT": "19530"}):
            result = build_vector_db_config("milvus")
        assert result["port"] == 19530
        assert isinstance(result["port"], int)

    def test_milvus_timeout_converted_to_float(self):
        with patch.dict(os.environ, {"MILVUS_TIMEOUT": "0.5"}):
            result = build_vector_db_config("milvus")
        assert result["timeout"] == 0.5

    def test_milvus_timeout_integer_stays_int(self):
        with patch.dict(os.environ, {"MILVUS_TIMEOUT": "30"}):
            result = build_vector_db_config("milvus")
        assert result["timeout"] == 30
        assert isinstance(result["timeout"], int)

    def test_milvus_unset_keys_not_in_result(self):
        env_without_milvus = {k: v for k, v in os.environ.items() if not k.startswith("MILVUS_")}
        with patch.dict(os.environ, env_without_milvus, clear=True):
            result = build_vector_db_config("milvus")
        assert "host" not in result
        assert "port" not in result

    def test_milvus_empty_host_not_included(self):
        with patch.dict(os.environ, {"MILVUS_HOST": ""}):
            result = build_vector_db_config("milvus")
        assert "host" not in result

    def test_milvus_user_empty_string_included(self):
        with patch.dict(os.environ, {"MILVUS_USER": ""}):
            result = build_vector_db_config("milvus")
        assert "user" in result
        assert result["user"] == ""

    def test_milvus_case_insensitive_name(self):
        with patch.dict(os.environ, {"MILVUS_HOST": "host1"}):
            result_lower = build_vector_db_config("milvus")
            result_upper = build_vector_db_config("Milvus")
            result_mixed = build_vector_db_config("MILVUS")
        assert result_lower == result_upper == result_mixed

    def test_chroma_mode_included(self):
        with patch.dict(os.environ, {"CHROMA_MODE": "http"}):
            result = build_vector_db_config("chroma")
        assert result["mode"] == "http"

    def test_chroma_port_converted_to_int(self):
        with patch.dict(os.environ, {"CHROMA_PORT": "8000"}):
            result = build_vector_db_config("Chroma")
        assert result["port"] == 8000

    def test_chroma_host_empty_not_included(self):
        with patch.dict(os.environ, {"CHROMA_HOST": ""}):
            result = build_vector_db_config("chroma")
        assert "host" not in result

    def test_chroma_unset_returns_empty(self):
        env_without_chroma = {k: v for k, v in os.environ.items() if not k.startswith("CHROMA_")}
        with patch.dict(os.environ, env_without_chroma, clear=True):
            result = build_vector_db_config("chroma")
        assert result == {}

    def test_milvus_db_name_included(self):
        with patch.dict(os.environ, {"MILVUS_DB_NAME": "my_db"}):
            result = build_vector_db_config("milvus")
        assert result["db_name"] == "my_db"

    def test_milvus_index_type_included(self):
        with patch.dict(os.environ, {"MILVUS_INDEX_TYPE": "IVF_FLAT"}):
            result = build_vector_db_config("milvus")
        assert result["index_type"] == "IVF_FLAT"

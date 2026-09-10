import pytest

from rag_workbench.utils.parameter_util import extract_default_values


class TestExtractDefaultValues:
    def test_none_input_returns_empty_dict(self):
        assert extract_default_values(None) == {}

    def test_empty_list_returns_empty_dict(self):
        assert extract_default_values([]) == {}

    def test_param_with_default_extracted(self):
        params = [{"name": "timeout", "default": 30}]
        assert extract_default_values(params) == {"timeout": 30}

    def test_param_without_default_not_included(self):
        params = [{"name": "host"}]
        assert extract_default_values(params) == {}

    def test_param_without_name_skipped(self):
        params = [{"default": "orphan"}]
        assert extract_default_values(params) == {}

    def test_multiple_params_extracted(self):
        params = [
            {"name": "host", "default": "localhost"},
            {"name": "port", "default": 5432},
        ]
        result = extract_default_values(params)
        assert result == {"host": "localhost", "port": 5432}

    def test_nested_children_extracted_recursively(self):
        params = [
            {
                "name": "connection",
                "children": [
                    {"name": "host", "default": "127.0.0.1"},
                    {"name": "port", "default": 6379},
                ],
            }
        ]
        result = extract_default_values(params)
        assert result == {"connection": {"host": "127.0.0.1", "port": 6379}}

    def test_nested_children_without_defaults_not_included(self):
        params = [
            {
                "name": "section",
                "children": [{"name": "key_no_default"}],
            }
        ]
        result = extract_default_values(params)
        assert result == {}

    def test_default_value_none_is_included(self):
        params = [{"name": "optional", "default": None}]
        assert extract_default_values(params) == {"optional": None}

    def test_default_value_false_is_included(self):
        params = [{"name": "flag", "default": False}]
        assert extract_default_values(params) == {"flag": False}

    def test_default_value_zero_is_included(self):
        params = [{"name": "count", "default": 0}]
        assert extract_default_values(params) == {"count": 0}

    @pytest.mark.parametrize("default_val", [42, 3.14, "string", True, ["a"], {"k": "v"}])
    def test_various_default_types_preserved(self, default_val):
        params = [{"name": "key", "default": default_val}]
        assert extract_default_values(params) == {"key": default_val}

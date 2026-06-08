import pytest
from graphrag_app.utils.parameter_util import parameters_to_dict


class TestParametersToDict:
    def test_none_input_returns_empty_dict(self):
        assert parameters_to_dict(None) == {}

    def test_empty_list_returns_empty_dict(self):
        assert parameters_to_dict([]) == {}

    def test_single_param_extracted_correctly(self):
        params = [{"name": "host", "value": "localhost"}]
        assert parameters_to_dict(params) == {"host": "localhost"}

    def test_multiple_params_extracted_correctly(self):
        params = [
            {"name": "host", "value": "localhost"},
            {"name": "port", "value": 8080},
        ]
        result = parameters_to_dict(params)
        assert result == {"host": "localhost", "port": 8080}

    def test_param_without_name_is_skipped(self):
        params = [{"value": "orphan_value"}]
        assert parameters_to_dict(params) == {}

    def test_param_with_none_value_is_included(self):
        params = [{"name": "optional_key", "value": None}]
        assert parameters_to_dict(params) == {"optional_key": None}

    def test_param_with_empty_string_value_is_included(self):
        params = [{"name": "key", "value": ""}]
        assert parameters_to_dict(params) == {"key": ""}

    def test_mixed_valid_and_invalid_params(self):
        params = [
            {"name": "host", "value": "localhost"},
            {"value": "no_name"},
            {"name": "port", "value": 5432},
        ]
        result = parameters_to_dict(params)
        assert result == {"host": "localhost", "port": 5432}

    @pytest.mark.parametrize("value", [42, 3.14, True, ["a", "b"], {"nested": 1}])
    def test_various_value_types_preserved(self, value):
        params = [{"name": "key", "value": value}]
        assert parameters_to_dict(params) == {"key": value}

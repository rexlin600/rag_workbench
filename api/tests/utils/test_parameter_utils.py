"""Unit tests for src.utils.parameter_utils."""


from src.utils.parameter_utils import extract_default_values


# ===================================================================
# extract_default_values
# ===================================================================
class TestExtractDefaultValues:
    # --- Edge cases for input ---
    def test_none_input_returns_empty_dict(self):
        assert extract_default_values(None) == {}

    def test_empty_list_returns_empty_dict(self):
        assert extract_default_values([]) == {}

    # --- Simple parameters with default values ---
    def test_single_param_with_default(self):
        params = [{"name": "temperature", "default": 0.7}]
        assert extract_default_values(params) == {"temperature": 0.7}

    def test_multiple_params_with_defaults(self):
        params = [
            {"name": "temperature", "default": 0.7},
            {"name": "top_p", "default": 0.9},
            {"name": "max_tokens", "default": 1024},
        ]
        result = extract_default_values(params)
        assert result == {
            "temperature": 0.7,
            "top_p": 0.9,
            "max_tokens": 1024,
        }

    # --- Parameters without "default" key ---
    def test_param_without_default_is_skipped(self):
        params = [{"name": "required_field", "type": "string"}]
        assert extract_default_values(params) == {}

    def test_mixed_with_and_without_defaults(self):
        params = [
            {"name": "has_default", "default": 42},
            {"name": "no_default", "type": "int"},
        ]
        result = extract_default_values(params)
        assert result == {"has_default": 42}

    # --- Parameters without "name" key ---
    def test_param_without_name_is_skipped(self):
        params = [{"default": 0.5, "type": "float"}]
        assert extract_default_values(params) == {}

    def test_param_with_empty_name_is_skipped(self):
        params = [{"name": "", "default": 0.5}]
        assert extract_default_values(params) == {}

    def test_param_with_none_name_is_skipped(self):
        params = [{"name": None, "default": 0.5}]
        assert extract_default_values(params) == {}

    # --- Nested children ---
    def test_nested_children(self):
        params = [
            {
                "name": "parent",
                "children": [
                    {"name": "child_a", "default": "a_val"},
                    {"name": "child_b", "default": "b_val"},
                ],
            }
        ]
        result = extract_default_values(params)
        assert result == {
            "parent": {
                "child_a": "a_val",
                "child_b": "b_val",
            }
        }

    def test_nested_children_with_no_defaults_returns_empty(self):
        params = [
            {
                "name": "parent",
                "children": [
                    {"name": "child_a", "type": "string"},
                ],
            }
        ]
        result = extract_default_values(params)
        assert result == {}

    def test_deeply_nested_children(self):
        params = [
            {
                "name": "level1",
                "children": [
                    {
                        "name": "level2",
                        "children": [
                            {"name": "leaf", "default": "deep_value"},
                        ],
                    }
                ],
            }
        ]
        result = extract_default_values(params)
        assert result == {
            "level1": {
                "level2": {
                    "leaf": "deep_value",
                }
            }
        }

    def test_children_not_list_is_treated_as_normal_param(self):
        """If children key exists but is not a list, it falls to else branch."""
        params = [
            {
                "name": "parent",
                "children": "not_a_list",
                "default": 42,
            }
        ]
        result = extract_default_values(params)
        assert result == {"parent": 42}

    # --- Mixed: some with children, some without ---
    def test_mixed_params(self):
        params = [
            {"name": "simple", "default": True},
            {
                "name": "nested",
                "children": [
                    {"name": "inner", "default": "val"},
                ],
            },
            {"name": "no_default", "type": "string"},
            {"name": "another_simple", "default": 99},
        ]
        result = extract_default_values(params)
        assert result == {
            "simple": True,
            "nested": {"inner": "val"},
            "another_simple": 99,
        }

    # --- Default value types ---
    def test_default_none(self):
        params = [{"name": "opt", "default": None}]
        assert extract_default_values(params) == {"opt": None}

    def test_default_zero(self):
        params = [{"name": "count", "default": 0}]
        assert extract_default_values(params) == {"count": 0}

    def test_default_false(self):
        params = [{"name": "flag", "default": False}]
        assert extract_default_values(params) == {"flag": False}

    def test_default_empty_string(self):
        params = [{"name": "label", "default": ""}]
        assert extract_default_values(params) == {"label": ""}

    def test_default_list_value(self):
        params = [{"name": "items", "default": [1, 2, 3]}]
        assert extract_default_values(params) == {"items": [1, 2, 3]}

    def test_default_dict_value(self):
        params = [{"name": "config", "default": {"key": "val"}}]
        assert extract_default_values(params) == {"config": {"key": "val"}}

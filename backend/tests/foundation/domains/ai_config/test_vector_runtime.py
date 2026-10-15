"""build_vector_config 单一装配函数单测（无 DB）。"""

from __future__ import annotations

from types import SimpleNamespace

from foundation.domains.ai_config.services.vector_runtime import build_vector_config


class _Row(SimpleNamespace):
    """VectorDatabase 行的同构替身。"""


def test_list_parameters_with_default_fallback():
    row = _Row(
        parameters=[
            {"name": "host", "value": "h1"},
            {"name": "port", "value": "", "default": 19530},
            {"name": "empty", "value": None, "default": None},
        ],
        credential_id=7,
    )
    config = build_vector_config(row)
    assert config == {"host": "h1", "port": 19530, "empty": None, "credential_id": 7}


def test_dict_parameters_passthrough():
    row = _Row(parameters={"uri": "x", "credential_id": "ignored"}, credential_id=None)
    config = build_vector_config(row)
    assert config == {"uri": "x", "credential_id": "ignored"}


def test_no_credential_id_omitted():
    row = _Row(parameters=[{"name": "host", "value": "h"}], credential_id=None)
    assert build_vector_config(row) == {"host": "h"}


def test_list_without_name_entries_skipped():
    row = _Row(parameters=[{"value": "孤儿"}, "not-a-dict", {"name": "host", "value": "h"}], credential_id=1)
    assert build_vector_config(row) == {"host": "h", "credential_id": 1}

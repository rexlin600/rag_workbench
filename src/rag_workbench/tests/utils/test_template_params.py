import pytest

from rag_workbench.utils.template_params import (
    TEMPLATE_TYPE_SPECS,
    TemplateParam,
    TemplateTypeSpec,
    render_template,
)


class TestTemplateParam:
    def test_frozen_dataclass_immutable(self):
        param = TemplateParam(name="question", description="用户问题")
        with pytest.raises((AttributeError, TypeError)):
            param.name = "other"

    def test_example_defaults_to_empty_string(self):
        param = TemplateParam(name="x", description="desc")
        assert param.example == ""


class TestTemplateTypeSpec:
    def test_param_names_returns_list_of_names(self):
        params = [
            TemplateParam("question", "问题"),
            TemplateParam("context", "上下文"),
        ]
        spec = TemplateTypeSpec(type_id=1, type_name="RAG查询", params=params)
        assert spec.param_names() == ["question", "context"]

    def test_build_data_with_all_params_provided(self):
        params = [TemplateParam("question", "问题"), TemplateParam("context", "上下文")]
        spec = TemplateTypeSpec(1, "RAG查询", params)
        data = spec.build_data(question="Q", context="C")
        assert data == {"question": "Q", "context": "C"}

    def test_build_data_missing_param_defaults_to_empty_string(self):
        params = [TemplateParam("question", "问题"), TemplateParam("context", "上下文")]
        spec = TemplateTypeSpec(1, "RAG查询", params)
        data = spec.build_data(question="Q")
        assert data["context"] == ""

    def test_build_data_extra_kwargs_ignored(self):
        params = [TemplateParam("question", "问题")]
        spec = TemplateTypeSpec(1, "RAG", params)
        data = spec.build_data(question="Q", unknown_param="should_be_ignored")
        assert "unknown_param" not in data


class TestRenderTemplate:
    def test_rag_query_type_renders_context_question_history(self):
        template = "上下文: {{context}}\n问题: {{question}}\n历史: {{history}}"
        result = render_template(1, template, context="C", question="Q", history="H")
        assert result == "上下文: C\n问题: Q\n历史: H"

    def test_hyde_type_only_renders_question(self):
        template = "生成假设文档，基于问题: {{question}}"
        result = render_template(3, template, question="剑来的主角是谁")
        assert "剑来的主角是谁" in result

    def test_unknown_type_id_uses_loose_mode(self):
        template = "参数: {{foo}} {{bar}}"
        result = render_template(999, template, foo="1", bar="2")
        assert result == "参数: 1 2"

    def test_unknown_placeholder_in_registered_type_preserved(self):
        template = "问题: {{question}} 未知: {{unknown_placeholder}}"
        result = render_template(3, template, question="Q")
        assert "Q" in result
        assert "{{unknown_placeholder}}" in result

    def test_summary_type_renders_dialog_and_summary(self):
        template = "对话: {{dialog}}\n已有摘要: {{summary}}"
        result = render_template(5, template, dialog="D", summary="S")
        assert "D" in result
        assert "S" in result

    @pytest.mark.parametrize("type_id,expected_params", [
        (1, ["context", "question", "history"]),
        (2, ["history", "question"]),
        (3, ["question"]),
        (5, ["dialog", "summary"]),
        (6, ["question"]),
    ])
    def test_registered_type_contains_expected_params(self, type_id, expected_params):
        spec = TEMPLATE_TYPE_SPECS[type_id]
        for param in expected_params:
            assert param in spec.param_names()

    def test_all_registered_type_ids_exist(self):
        expected_ids = {1, 2, 3, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15, 16, 19, 20, 21}
        assert expected_ids == set(TEMPLATE_TYPE_SPECS.keys())


class TestStatelessLegacyParams:
    """无状态化：画像/长期记忆占位符转为 legacy，不再必需且渲染为空。"""

    def test_type1_legacy_names_are_memory_placeholders(self):
        spec = TEMPLATE_TYPE_SPECS[1]
        assert set(spec.legacy_names()) == {"profile", "long_term_memory"}

    def test_legacy_params_not_required_but_render_empty(self):
        template = "Q={{question}} C={{context}} H={{history}} P={{profile}} L={{long_term_memory}}"
        result = render_template(1, template, context="C", question="Q", history="H")
        assert result == "Q=Q C=C H=H P= L="

    def test_legacy_values_cannot_leak_into_prompt(self):
        template = "P={{profile}}"
        result = render_template(1, template, context="", question="", history="", profile="should not appear")
        assert result == "P="

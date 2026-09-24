from __future__ import annotations

import ast
import re
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
RUNTIME_ROOTS = (
    PACKAGE_ROOT / "rag" / "services" / "chat",
    PACKAGE_ROOT / "rag" / "services" / "memory",
    PACKAGE_ROOT / "rag" / "services" / "configuration",
    PACKAGE_ROOT / "rag" / "graph",
)
FORBIDDEN_MODULES = {"answer_alignment.py", "history_dependency.py"}
FORBIDDEN_NAMES = re.compile(
    r"(?:PROMPT|INSTRUCTIONS|PLAYBOOK|EVIDENCE_GUARD|REFUSE_(?:EXACT|STARTERS)|custom_instructions)"
)
LLM_CALLS = {
    "build_messages",
    "_build_messages",
    "_call_llm",
    "_call_llm_stream",
}
PROMPT_KEYWORDS = {
    "messages",
    "prompt",
    "system_prompt",
    "user_prompt",
    "custom_instructions",
}


def _assigned_names(node: ast.Assign | ast.AnnAssign) -> list[str]:
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    return [target.id for target in targets if isinstance(target, ast.Name)]


def _is_natural_language_literal(node: ast.AST) -> bool:
    if not isinstance(node, (ast.Constant, ast.JoinedStr)):
        return False
    text = node.value if isinstance(node, ast.Constant) else ast.unparse(node)
    return isinstance(text, str) and bool(re.search(r"[\u4e00-\u9fff]", text))


def _scan_file(path: Path) -> list[str]:
    relative = path.relative_to(PACKAGE_ROOT)
    if path.name in FORBIDDEN_MODULES:
        return [f"{relative}: forbidden semantic patch module"]

    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    violations: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            for name in _assigned_names(node):
                if FORBIDDEN_NAMES.search(name):
                    violations.append(f"{relative}:{node.lineno}: forbidden prompt/semantic constant {name}")
        if isinstance(node, ast.Call):
            func_name = ""
            if isinstance(node.func, ast.Name):
                func_name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                func_name = node.func.attr
            if func_name in LLM_CALLS and any(_is_natural_language_literal(arg) for arg in node.args):
                violations.append(f"{relative}:{node.lineno}: natural-language literal passed to {func_name}")
            if func_name in LLM_CALLS:
                for keyword in node.keywords:
                    if keyword.arg in PROMPT_KEYWORDS and _is_natural_language_literal(keyword.value):
                        violations.append(
                            f"{relative}:{node.lineno}: natural-language literal passed to "
                            f"{func_name} keyword {keyword.arg}"
                        )
    return violations


def test_runtime_llm_behavior_is_template_driven():
    violations = [
        violation
        for root in RUNTIME_ROOTS
        for path in root.rglob("*.py")
        for violation in _scan_file(path)
    ]
    assert violations == []


def test_default_rag_template_keeps_atomic_answers_concise():
    """默认问答模板只在直接反证时纠正前提，并收敛单点事实回答。"""
    seed_sql = (PACKAGE_ROOT.parent.parent / "sql" / "init.sql").read_text(encoding="utf-8")
    assert "直接、明确反证" in seed_sql
    assert "结论一句" in seed_sql


def test_seed_has_no_stateful_memory_template_artifacts():
    """无状态边界：种子中不残留画像/长期记忆占位符与 mem0 场景模板行。"""
    seed_sql = (PACKAGE_ROOT.parent.parent / "sql" / "init.sql").read_text(encoding="utf-8")
    assert "{{profile}}" not in seed_sql
    assert "{{long_term_memory}}" not in seed_sql
    assert "memory_profile_v1" not in seed_sql
    assert "memory_extraction_v1" not in seed_sql

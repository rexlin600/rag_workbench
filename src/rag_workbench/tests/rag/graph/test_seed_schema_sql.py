"""init.sql 中词表种子 DML 的结构校验（P0-12，无需数据库）。"""
import json
import re
from pathlib import Path

PACKS = ("base", "news", "policy", "legal", "novel", "corporate", "tech", "intro")
ROW_RE = re.compile(
    r"^VALUES \(\d+, '', '(entity|relation)', '([^']+)', .*?, (true|false), false, "
    r"'(base|news|policy|legal|novel|corporate|tech|intro)', (true|false), (\d+), .*?\);$",
    re.M,
)


def _init_path() -> Path:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "sql" / "init.sql"
        if candidate.exists():
            return candidate
    raise AssertionError("init.sql not found")


def test_seed_schema_sql_structure():
    text = _init_path().read_text(encoding="utf-8")

    rows = ROW_RE.findall(text)
    assert len(rows) == 108, f"词条数应为 108，实际 {len(rows)}"

    # (kind,label) 不重复
    keys = [(r[0], r[1]) for r in rows]
    assert len(keys) == len(set(keys)), "存在重复词条"

    # base 必填：8 实体 + 7 关系 = 15，且 enabled=true
    base = [r for r in rows if r[3] == "base"]
    assert len(base) == 15 and all(r[2] == "true" for r in base)
    assert len([r for r in base if r[0] == "entity"]) == 8
    assert len([r for r in base if r[0] == "relation"]) == 7

    # 覆盖全部 8 个包；可选包 required=false
    assert {r[3] for r in rows} == set(PACKS)
    assert all(r[4] == "false" for r in rows if r[3] != "base")

    # 所有 jsonb 数组字面量必须可解析
    graph_values = "\n".join(
        line
        for line in text.splitlines()
        if line.startswith("VALUES (") and ", '', " in line and ", 'preset', " in line
    )
    literals = re.findall(r"'(\[.*?\])'", graph_values)
    assert literals
    for literal in literals:
        json.loads(literal)

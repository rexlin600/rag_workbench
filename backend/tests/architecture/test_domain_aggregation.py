"""领域模型聚合完整性：`import foundation.domains` 必须链式导入全部领域模型。

背景：`SQLModel.metadata.create_all` 只建「已 import 的模型」的表，漏掉任一域模型
不会报错、只会静默缺表，直到运行时才炸。本测试把「聚合入口导入全部模型」变成硬约束。
"""
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOMAINS_ROOT = ROOT / "foundation" / "domains"


def _registered_model_modules() -> set[str]:
    importlib.import_module("foundation.domains")
    return {name for name in sys.modules if name.startswith("foundation.domains.")}


def test_domains_imports_every_model_module():
    expected = []
    for models_dir in sorted(DOMAINS_ROOT.glob("*/models")):
        for mod in models_dir.glob("*.py"):
            if mod.name == "__init__.py":
                continue
            expected.append(f"foundation.domains.{mod.parent.parent.name}.models.{mod.stem}")

    registered = _registered_model_modules()
    missing = sorted(set(expected) - registered)
    assert missing == [], (
        "以下领域模型未被 `import foundation.domains` 导入（create_all 将静默漏建表）：\n"
        + "\n".join(f"  - {m}" for m in missing)
    )

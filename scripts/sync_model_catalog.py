#!/usr/bin/env python3
"""模型目录更新通道。

目录数据位于 src/rag_workbench/services/model_catalog/data/：
  providers.json         厂商定义（默认 Base URL / 认证 / 文档地址 / 额外字段）
  models.generated.json  模型目录（上下文窗口 / 最大输出 / 模态 / 维度 / 价格 / 文档出处）
  icons/*.svg            厂商标识

两条更新路径，都不需要去翻各厂商官方文档：

1. 从 WeKnora 再生成（推荐，覆盖面与 WeKnora 一致，已剔除 WeKnora 云服务）：
     WeKnora 自身会跟踪 models.dev 并经人工评审更新其内置目录；
     本脚本从本地 WeKnora 源码精确导出厂商定义与模型目录。
     用法：
       git clone --depth 1 https://github.com/Tencent/WeKnora.git /tmp/WeKnora
       python scripts/sync_model_catalog.py from-weknora /tmp/WeKnora

2. 对比 models.dev（开源模型元数据聚合）快速核对能力数字：
     python scripts/sync_model_catalog.py check-models-dev     # 只报告差异
     python scripts/sync_model_catalog.py check-models-dev --update
         # 把新模型与能力变化合并进 models.generated.json（保留 source/compat）

不加参数时打印帮助。改动后请运行模型目录单测：
  cd src/rag_workbench && PYTHONPATH=.. .venv/bin/python -m pytest tests/services/model_catalog -q
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "src/rag_workbench/services/model_catalog/data"

WEKNORA_EXCLUDED_PROVIDERS = {"weknoracloud"}  # 按需求不引入 WeKnora 云服务

# 本仓库特有：provider -> 默认 API Key 环境变量名（api_key_env 留空时的推断依据，
# 与 src/rag_workbench/engine/llm/factory.py 的 _PROVIDER_ENV_DEFAULTS 保持一致）
API_KEY_ENV_DEFAULTS = {
    "aliyun": "DASHSCOPE_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "azure_openai": "AZURE_OPENAI_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "gpustack": "GPUSTACK_API_KEY",
    "hunyuan": "HUNYUAN_API_KEY",
    "jina": "JINA_API_KEY",
    "litellm": "LITELLM_API_KEY",
    "lkeap": "LKEAP_API_KEY",
    "longcat": "LONGCAT_API_KEY",
    "mimo": "MIMO_API_KEY",
    "minimax": "MINIMAX_API_KEY",
    "modelscope": "MODELSCOPE_API_KEY",
    "moonshot": "MOONSHOT_API_KEY",
    "novita": "NOVITA_API_KEY",
    "nvidia": "NVIDIA_API_KEY",
    "openai": "OPENAI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "qianfan": "QIANFAN_API_KEY",
    "qiniu": "QINIU_API_KEY",
    "requesty": "REQUESTY_API_KEY",
    "siliconflow": "SILICONFLOW_API_KEY",
    "volcengine": "ARK_API_KEY",
    "zhipu": "ZHIPUAI_API_KEY",
}

# WeKnora 的 Extra* 常量对应的真实存储键（internal/models/legacy_keys.go）
EXTRA_KEY_FIXUPS = {
    "ExtraAPIVersion": "api_version",
    "ExtraScoreScale": "score_scale",
    "ExtraTruncatePromptTokens": "truncate_prompt_tokens",
    "ExtraAPI": "api",
}

MODELS_DEV_URL = "https://models.dev/api.json"
# 我们的 provider id -> models.dev provider id
MODELS_DEV_PROVIDER_MAP = {
    "openai": "openai",
    "anthropic": "anthropic",
    "gemini": "google",
    "deepseek": "deepseek",
    "zhipu": "zhipuai",
    "aliyun": "alibaba-cn",
    "volcengine": "volcengine",
    "moonshot": "moonshotai-cn",
    "minimax": "minimax-cn",
    "mimo": "xiaomi",
    "siliconflow": "siliconflow-cn",
    "modelscope": "modelscope",
    "qiniu": "qiniu-ai",
    "longcat": "longcat",
    "novita": "novita-ai",
    "nvidia": "nvidia",
    "openrouter": "openrouter",
    "requesty": "requesty",
}


# ---------------------------------------------------------------- WeKnora 导出
def _strip_go_comments(src: str) -> str:
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c == '"':
            j = i + 1
            while j < n and src[j] != '"':
                if src[j] == "\\":
                    j += 1
                j += 1
            out.append(src[i : j + 1])
            i = j + 1
        elif c == "/" and i + 1 < n and src[i + 1] == "/":
            j = src.find("\n", i)
            i = j if j != -1 else n
        elif c == "/" and i + 1 < n and src[i + 1] == "*":
            j = src.find("*/", i + 2)
            i = j + 2 if j != -1 else n
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _split_top(body: str, sep: str = ",") -> list[str]:
    parts, buf, depth, i, n = [], [], 0, 0, len(body)
    while i < n:
        c = body[i]
        if c == '"':
            j = i + 1
            while j < n and body[j] != '"':
                if body[j] == "\\":
                    j += 1
                j += 1
            buf.append(body[i : j + 1])
            i = j + 1
            continue
        if c in "{[(":
            depth += 1
        elif c in "})]":
            depth -= 1
        if c == sep and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
            i += 1
            continue
        buf.append(c)
        i += 1
    last = "".join(buf).strip()
    if last:
        parts.append(last)
    return parts


_TYPE_MAP = {
    "ModelTypeKnowledgeQA": "chat",
    "ModelTypeEmbedding": "embedding",
    "ModelTypeRerank": "rerank",
    "ModelTypeVLLM": "vllm",
    "ModelTypeASR": "asr",
}


def _norm_go_type(t: str) -> str:
    t = t.strip().split(".")[-1]
    return _TYPE_MAP.get(t, t.replace("ModelType", "").lower())


def _parse_go_value(v: str):
    v = v.strip()
    if not v:
        return None
    if re.fullmatch(r'"(?:[^"\\]|\\.)*"', v):
        return json.loads(v)
    if "+" in v and '"' in v:
        vals = [_parse_go_value(p) for p in _split_top(v, "+")]
        if all(isinstance(x, str) for x in vals):
            return "".join(vals)
    if v.startswith("map["):
        inner = v[v.index("{") + 1 : -1]
        d = {}
        for item in _split_top(inner):
            if ":" not in item:
                continue
            k, _, val = item.partition(":")
            key = _parse_go_value(k)
            if isinstance(key, str):
                key = key.split(".")[-1]
            d[key] = _parse_go_value(val)
        return d
    if v.startswith("[") and "{" in v:
        inner = v[v.index("{") + 1 : -1]
        return [_parse_go_value(x) for x in _split_top(inner)]
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    if v in ("true", "false"):
        return v == "true"
    return v


def sync_from_weknora(weknora_root: Path) -> None:
    """从本地 WeKnora 源码再生成 providers.json / models.generated.json / icons。"""
    providers_dir = weknora_root / "internal/models/providers"
    catalog_data = weknora_root / "internal/models/catalog/data"
    for p in (providers_dir, catalog_data / "models.generated.json"):
        if not p.exists():
            sys.exit(f"不是有效的 WeKnora 源码目录：{weknora_root}")

    providers = {}
    for f in sorted(providers_dir.glob("*.go")):
        if f.name.endswith("_test.go") or f.name in ("builtin.go", "compat.go", "definition.go"):
            continue
        src = _strip_go_comments(f.read_text())
        consts = {m.group(1): json.loads(m.group(2)) for m in re.finditer(r'(\w+)\s*=\s*("(?:[^"\\]|\\.)*")', src)}
        dm = re.search(r"&Definition\{", src)
        if not dm:
            continue
        body = src[dm.end() : src.rindex("\n}", dm.end())]
        fields = {}
        for item in _split_top(body):
            if ":" in item:
                k, _, val = item.partition(":")
                fields[k.strip()] = val.strip()
        idm = re.search(r'(\w+ID)\s*=\s*"([^"]+)"', src)
        pid = idm.group(2) if idm else f.stem
        if pid in WEKNORA_EXCLUDED_PROVIDERS:
            continue

        def resolve(val):
            parsed = _parse_go_value(val)
            if isinstance(parsed, str) and parsed in consts:
                return consts[parsed]
            return parsed

        def field_block(name):
            m = re.search(r"\b" + name + r":", body)
            if not m:
                return None
            rest = body[m.end() :].lstrip()
            if rest.startswith("{"):
                depth, i = 0, 0
                for i, ch in enumerate(rest):
                    if ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        if depth == 0:
                            return rest[: i + 1]
            return (re.match(r"[^\n]+", rest) or re.match(r"", rest)).group(0).strip().rstrip(",")

        labels = {}
        if "Names" in fields:
            for k, v in (_parse_go_value(fields["Names"]) or {}).items():
                vv = resolve(v)
                if isinstance(vv, str):
                    labels[k] = vv
        model_types = []
        if "ModelTypes" in fields:
            raw = fields["ModelTypes"].strip()
            inner = raw[raw.index("{") + 1 : -1] if "{" in raw else raw.replace("[]types.ModelType", "")
            model_types = [_norm_go_type(x) for x in _split_top(inner) if x.strip()]
        urls = {}
        if "DefaultBaseURLs" in fields:
            for k, v in (_parse_go_value(fields["DefaultBaseURLs"]) or {}).items():
                vv = resolve(v) if isinstance(v, str) else v
                if vv:
                    urls[_norm_go_type(k)] = vv
        auth_raw = str(_parse_go_value(fields.get("Auth", '""'))).split(".")[-1]
        auth = {"Bearer": "bearer", "APIKeyHeader": "api-key", "XAPIKey": "x-api-key",
                "GoogleAPIKey": "x-goog-api-key", "None": "none", "Signed": "signed"}.get(auth_raw, "bearer")
        extra_fields = []
        if "ExtraFields" in fields:
            raw = fields["ExtraFields"].strip()
            if raw.startswith("[]ExtraField"):
                inner = raw[raw.index("{") + 1 : -1]
                for item in _split_top(inner):
                    if not item.startswith("{"):
                        continue
                    fd = {}
                    for it2 in _split_top(item[1:-1]):
                        if ":" in it2:
                            k, _, val = it2.partition(":")
                            fd[k.strip()] = val.strip()
                    key = resolve(fd.get("Key", '""'))
                    if isinstance(key, str):
                        key = EXTRA_KEY_FIXUPS.get(key.split(".")[-1],
                                                   key.split(".")[-1].replace("Extra", "").lower())
                    if key:
                        extra_fields.append({
                            "key": key,
                            "label": resolve(fd.get("Label", '""')),
                            "type": resolve(fd.get("Type", '"string"')) or "string",
                            "required": fd.get("Required", "false").strip() == "true",
                            **({"default": resolve(fd["Default"])} if "Default" in fd else {}),
                            **({"placeholder": resolve(fd["Placeholder"])} if "Placeholder" in fd else {}),
                        })

        providers[pid] = {
            "id": pid,
            "label": resolve(fields.get("Name", '""')),
            **({"labels": labels} if labels else {}),
            "description": resolve(fields.get("Description", '""')) or "",
            **({"website": resolve(fields["Website"])} if fields.get("Website") else {}),
            "model_types": model_types,
            "default_base_urls": urls,
            "requires_auth": fields.get("RequiresAuth", "true").strip() != "false",
            "auth": auth,
            "order": int(fields.get("Order", "99") or 99),
        }
        pats = fields.get("URLPatterns", "")
        if pats.startswith("[]string"):
            inner = pats[pats.index("{") + 1 : -1] if "{" in pats else pats.replace("[]string", "")
            vals = [x.strip()[1:-1] for x in _split_top(inner) if x.strip()]
            if vals:
                providers[pid]["url_patterns"] = vals
        if extra_fields:
            providers[pid]["extra_fields"] = extra_fields
        if pid in API_KEY_ENV_DEFAULTS:
            providers[pid]["api_key_env_default"] = API_KEY_ENV_DEFAULTS[pid]

    ordered = {k: providers[k] for k in sorted(providers, key=lambda k: (providers[k]["order"], k))}

    # WeKnora 没有、而本仓库特有的字段（如 api_key_env_default）在再生成时保留
    existing_path = DATA_DIR / "providers.json"
    if existing_path.exists():
        try:
            existing = json.loads(existing_path.read_text()).get("providers", {})
        except json.JSONDecodeError:
            existing = {}
        for pid, entry in ordered.items():
            old = existing.get(pid) or {}
            for key, value in old.items():
                if key not in entry and key not in ("url_patterns", "extra_fields"):
                    entry[key] = value

    out = {
        "version": 1,
        "source": f"Extracted from Tencent/WeKnora internal/models/providers (Apache-2.0); "
                  f"see data/README.md; regenerate via scripts/sync_model_catalog.py from-weknora",
        "providers": ordered,
    }
    (DATA_DIR / "providers.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")

    models = json.loads((catalog_data / "models.generated.json").read_text())
    models["providers"].pop("weknoracloud", None)
    (DATA_DIR / "models.generated.json").write_text(json.dumps(models, ensure_ascii=False, indent=1) + "\n")

    icons_dir = DATA_DIR / "icons"
    icons_dir.mkdir(exist_ok=True)
    assets = providers_dir / "assets"
    if assets.is_dir():
        for svg in assets.glob("*.svg"):
            if svg.stem not in WEKNORA_EXCLUDED_PROVIDERS:
                shutil.copy(svg, icons_dir / svg.name)

    print(f"已再生成：{len(ordered)} 个厂商，"
          f"{sum(len(v) for v in models['providers'].values())} 条模型目录")


# ------------------------------------------------------------- models.dev 对比
def _guess_type(model_id: str) -> str:
    mid = model_id.lower()
    if "rerank" in mid or "ranker" in mid:
        return "rerank"
    if "embed" in mid:
        return "embedding"
    return "chat"


def _type_key(entry_type: str) -> str:
    return "chat" if entry_type in ("", "KnowledgeQA") else entry_type


def check_models_dev(update: bool) -> None:
    """与 models.dev 对比能力数字与新模型；--update 时合并进 models.generated.json。"""
    models_path = DATA_DIR / "models.generated.json"
    doc = json.loads(models_path.read_text())
    req = urllib.request.Request(MODELS_DEV_URL, headers={"User-Agent": "rag-workbench-catalog-sync/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        dev = json.loads(resp.read())

    new_models, changed, missing_providers = [], [], []
    for pid, dev_pid in MODELS_DEV_PROVIDER_MAP.items():
        entries = doc["providers"].get(pid)
        if entries is None:
            continue
        index = {}
        for e in entries:
            index.setdefault((_type_key(e.get("type", "KnowledgeQA")), (e.get("id") or e.get("match") or "").lower()), e)
        provider_dev = dev.get(dev_pid) or {}
        dev_models = provider_dev.get("models") or {}
        if not dev_models:
            missing_providers.append(pid)
            continue
        for mid, m in dev_models.items():
            mtype = _guess_type(mid)
            limit = m.get("limit") or {}
            ctx, out = limit.get("context"), limit.get("output")
            existing = index.get((mtype, mid.lower()))
            if existing is None:
                new_models.append((pid, mid, mtype, ctx, out))
                if update:
                    entry = {"id": mid, "name": m.get("name") or mid, "type": {"chat": "KnowledgeQA", "embedding": "Embedding", "rerank": "Rerank"}[mtype]}
                    if ctx:
                        entry["context_window"] = ctx
                    if out:
                        entry["max_output_tokens"] = out
                    reasoning = m.get("reasoning")
                    if mtype == "chat" and reasoning:
                        entry["reasoning"] = True
                    modalities = (m.get("modalities") or {}).get("input")
                    if modalities and "image" in modalities:
                        entry["input"] = modalities
                    entry["source"] = f"https://models.dev/{dev_pid}"
                    doc["providers"][pid].append(entry)
            else:
                diffs = {}
                if ctx and existing.get("context_window") != ctx:
                    diffs["context_window"] = (existing.get("context_window"), ctx)
                if out and existing.get("max_output_tokens") != out:
                    diffs["max_output_tokens"] = (existing.get("max_output_tokens"), out)
                if diffs:
                    changed.append((pid, mid, diffs))
                    if update:
                        existing.update({k: v[1] for k, v in diffs.items()})

    for pid, mid, mtype, ctx, out in new_models:
        print(f"[新增] {pid}/{mid} ({mtype}) ctx={ctx} out={out}")
    for pid, mid, diffs in changed:
        pretty = ", ".join(f"{k}: {a} -> {b}" for k, (a, b) in diffs.items())
        print(f"[变化] {pid}/{mid}: {pretty}")
    for pid in missing_providers:
        print(f"[跳过] models.dev 无该厂商数据：{pid}")
    if not (new_models or changed):
        print("与 models.dev 一致，无差异。")
    if update and (new_models or changed):
        models_path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
        print(f"已写入 {models_path}（新增 {len(new_models)}，更新 {len(changed)}）")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("from-weknora", help="从本地 WeKnora 源码再生成目录数据")
    p1.add_argument("weknora_root", type=Path, help="WeKnora 仓库路径")

    p2 = sub.add_parser("check-models-dev", help="与 models.dev 对比（只报告或用 --update 合并）")
    p2.add_argument("--update", action="store_true", help="把差异合并进 models.generated.json")

    args = parser.parse_args()
    if args.cmd == "from-weknora":
        sync_from_weknora(args.weknora_root)
    elif args.cmd == "check-models-dev":
        check_models_dev(args.update)


if __name__ == "__main__":
    main()

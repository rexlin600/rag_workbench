#!/usr/bin/env python3
"""存量凭据统一迁移 CLI（幂等可重跑，默认 dry-run）。

「凭据库唯一合法源 + 同一厂商仅一条凭据」口径下的存量数据整备：

1. **按厂商去重**：以 ``foundation.engine.provider.credentials`` 的厂商别名组
   （qwen/dashscope/alibaba/aliyun、zhipu/zhipuai/z.ai、volcano/volcengine）
   归组，同组多条有效凭据只保留一条（软删其余，可恢复）。保留优先级：
   目录规范 provider（aliyun 等）> 创建时间最新；被删凭据与保留凭据的
   明文密钥不一致时打印掩码对照并明确告警。
2. **阿里云百炼改名**：aliyun 组的保留凭据统一为
   ``name=阿里云百炼_2389322``、``provider=aliyun``、``category=model``
   （可使用阿里云百炼提供的所有模型能力）。
3. **DashVector 密钥收编**：``ai_vector_databases.parameters`` 中明文散落的
   api_key/endpoint 迁移为 ``provider=dashvector``、``category=middleware``
   的凭据，并清空 parameters 中的明文值（保留字段结构供 UI 渲染）。

用法::

    backend/.venv/bin/python backend/scripts/migrate_credentials_unify.py           # 预览
    backend/.venv/bin/python backend/scripts/migrate_credentials_unify.py --apply   # 执行
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(BACKEND_DIR.parent))

# 阿里云百炼保留凭据的统一命名（用户指定：唯一百炼凭据，可用全部模型能力）
BAILIAN_NAME = "阿里云百炼_2389322"
BAILIAN_PROVIDER = "aliyun"

# 凭据厂商 → 目录规范值（组内归一时优先采用）
_CANONICAL = {
    frozenset({"qwen", "dashscope", "alibaba", "aliyun"}): "aliyun",
    frozenset({"zhipu", "zhipuai", "z.ai"}): "zhipu",
    frozenset({"volcano", "volcengine"}): "volcengine",
}


def _bootstrap() -> None:
    import os

    os.environ.setdefault("TESTING", "true")


def _group_of(provider: str) -> frozenset[str] | None:
    key = (provider or "").strip().lower()
    for group in _CANONICAL:
        if key in group:
            return group
    return None


async def _ensure_columns(session) -> None:
    """幂等 DDL：扩展 ai_credentials（类别 / endpoint / 账号密码列）。"""
    from sqlalchemy import text

    statements = [
        "ALTER TABLE ai_credentials ADD COLUMN IF NOT EXISTS category VARCHAR(16) NOT NULL DEFAULT 'model'",
        "ALTER TABLE ai_credentials ADD COLUMN IF NOT EXISTS endpoint VARCHAR(512)",
        "ALTER TABLE ai_credentials ADD COLUMN IF NOT EXISTS username_cipher TEXT",
        "ALTER TABLE ai_credentials ADD COLUMN IF NOT EXISTS password_cipher TEXT",
    ]
    for stmt in statements:
        await session.execute(text(stmt))


async def main(apply: bool) -> int:
    from sqlalchemy import text

    from foundation.infra.database import AsyncSessionLocal, init_db
    from foundation.infra.secrets import try_decrypt

    await init_db()

    mode = "[apply] " if apply else "[dry-run] "
    problems: list[str] = []

    mode = "[apply] " if apply else "[dry-run] "
    problems: list[str] = []

    async with AsyncSessionLocal() as session:
        # 列扩展为纯增量 DDL（幂等），两种模式都执行；数据变更与唯一索引仅 --apply
        await _ensure_columns(session)
        await session.commit()
        print(f"{mode}列扩展已就绪（category / endpoint / username_cipher / password_cipher）")

        rows = (
            await session.execute(
                text(
                    "SELECT id, name, provider, credential_type, category, api_key_cipher, "
                    "access_key_cipher, created_at FROM ai_credentials "
                    "WHERE deleted_flag = false ORDER BY id"
                )
            )
        ).mappings().all()

        # ── 1) 按厂商别名组归并 ───────────────────────────────────────────
        groups: dict[frozenset[str] | str, list[dict]] = {}
        for row in rows:
            group = _group_of(row["provider"]) or (row["provider"] or "").strip().lower()
            groups.setdefault(group, []).append(dict(row))

        keep_ids: dict[frozenset[str] | str, dict] = {}
        for group, members in groups.items():
            if len(members) == 1:
                keep_ids[group] = members[0]
                continue
            canonical = _CANONICAL.get(group) if isinstance(group, frozenset) else None
            # 保留优先级：目录规范 provider > created_at 最新 > id 最大
            members.sort(
                key=lambda r: (
                    canonical is not None
                    and (r["provider"] or "").strip().lower() == canonical,
                    r["created_at"],
                    r["id"],
                ),
                reverse=True,
            )
            keep = members[0]
            keep_ids[group] = keep
            keep_plain = try_decrypt(keep.get("api_key_cipher")) or try_decrypt(keep.get("access_key_cipher"))
            print(f"{mode}厂商组 {group} 共 {len(members)} 条 → 保留 id={keep['id']}（{keep['name']} / {keep['provider']}）")
            for drop in members[1:]:
                drop_plain = try_decrypt(drop.get("api_key_cipher")) or try_decrypt(drop.get("access_key_cipher"))
                same = keep_plain is not None and keep_plain == drop_plain
                mark = "密钥一致" if same else "!! 密钥不一致（人工核对） !!"
                if not same:
                    problems.append(
                        f"凭据 id={drop['id']}（{drop['name']}）与保留凭据密钥不一致，已软删但请核对"
                    )
                print(f"{mode}  软删 id={drop['id']}（{drop['name']} / {drop['provider']}）· {mark}")
                if apply:
                    await session.execute(
                        text("UPDATE ai_credentials SET deleted_flag = true WHERE id = :id"),
                        {"id": drop["id"]},
                    )

        # ── 2) 阿里云百炼改名 ────────────────────────────────────────────
        bailian_group = _group_of(BAILIAN_PROVIDER)
        keep = keep_ids.get(bailian_group)  # type: ignore[arg-type]
        if keep is not None:
            if keep["name"] != BAILIAN_NAME or keep["provider"] != BAILIAN_PROVIDER:
                print(
                    f"{mode}阿里云百炼凭据 id={keep['id']}："
                    f"「{keep['name']} / {keep['provider']}」→「{BAILIAN_NAME} / {BAILIAN_PROVIDER}」（category=model）"
                )
                if apply:
                    await session.execute(
                        text(
                            "UPDATE ai_credentials SET name = :name, provider = :provider, "
                            "category = 'model' WHERE id = :id"
                        ),
                        {"name": BAILIAN_NAME, "provider": BAILIAN_PROVIDER, "id": keep["id"]},
                    )
            else:
                print(f"{mode}阿里云百炼凭据 id={keep['id']} 已是目标命名，跳过")
        else:
            print(f"{mode}未找到阿里云百炼（{BAILIAN_PROVIDER} 别名组）凭据，跳过改名")

        # ── 3) DashVector 明文密钥收编（仅限已接入凭据库的策略：
        #        其他向量库（PostgreSQL/Milvus）策略仍读配置行，清空会断连，
        #        只提示不迁移） ────────────────────────────────────────────
        vd_rows = (
            await session.execute(
                text("SELECT id, vector_db_name, parameters FROM ai_vector_databases WHERE deleted_flag = false")
            )
        ).mappings().all()
        for vd in vd_rows:
            params = vd["parameters"] or []
            provider_key = (vd["vector_db_name"] or "").strip().lower()
            sensitive = [
                p for p in params
                if p.get("name") in ("api_key", "token", "password", "api-key")
                and (p.get("value") or "").strip()
            ]
            if not sensitive:
                continue
            if provider_key != "dashvector":
                print(
                    f"{mode}向量库 {vd['vector_db_name']}（id={vd['id']}）含明文密钥字段 "
                    f"{[p['name'] for p in sensitive]}，但该策略尚未接入凭据库 → 保留原值（后续接入时再迁移）"
                )
                continue
            endpoint = next(
                ((p.get("value") or "").strip() for p in params if p.get("name") == "endpoint" and (p.get("value") or "").strip()),
                None,
            )
            print(
                f"{mode}向量库 {vd['vector_db_name']}（id={vd['id']}）发现明文密钥字段 "
                f"{[p['name'] for p in sensitive]} → 收编为凭据 provider={provider_key}（category=middleware）"
            )
            existing_row = (
                await session.execute(
                    text(
                        "SELECT id, api_key_cipher FROM ai_credentials WHERE provider = :p AND deleted_flag = false"
                    ),
                    {"p": provider_key},
                )
            ).mappings().first()
            existing = existing_row["id"] if existing_row else None
            existing_cipher = existing_row["api_key_cipher"] if existing_row else None
            if apply:
                from foundation.infra.secrets import encrypt_secret

                # parameters 中是明文（向量库 UI 直接落明文），入库前必须加密；
                # 上一次运行若误把明文当密文写入（解不开），此处自修复为正确密文
                raw = sensitive[0]["value"].strip()
                if try_decrypt(existing_cipher) is None:
                    cipher = encrypt_secret(raw if existing_cipher is None else existing_cipher)
                else:
                    cipher = existing_cipher
                if existing is None:
                    await session.execute(
                        text(
                            "INSERT INTO ai_credentials (name, provider, category, credential_type, "
                            "endpoint, api_key_cipher, status, created_at, updated_at, deleted_flag) "
                            "VALUES (:name, :provider, 'middleware', 'api_key', :endpoint, :cipher, "
                            "'active', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, false)"
                        ),
                        {
                            "name": f"{vd['vector_db_name']} 接入凭据",
                            "provider": provider_key,
                            "endpoint": endpoint,
                            "cipher": encrypt_secret(raw),
                        },
                    )
                else:
                    await session.execute(
                        text(
                            "UPDATE ai_credentials SET endpoint = COALESCE(:endpoint, endpoint), "
                            "api_key_cipher = :cipher WHERE id = :id"
                        ),
                        {"endpoint": endpoint, "cipher": cipher, "id": existing},
                    )
                new_params = [
                    {**p, "value": ""} if p in sensitive else p for p in params
                ]
                import json as _json

                await session.execute(
                    text("UPDATE ai_vector_databases SET parameters = CAST(:params AS jsonb) WHERE id = :id"),
                    {"params": _json.dumps(new_params, ensure_ascii=False), "id": vd["id"]},
                )

        if apply:
            # 去重完成后才能满足唯一性：最后建「未删除凭据按厂商唯一」部分唯一索引
            await session.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ux_ai_credentials_provider_active "
                    "ON ai_credentials (provider) WHERE (deleted_flag = false)"
                )
            )
            await session.commit()
            print("[apply] 迁移完成并已提交（含厂商唯一索引 ux_ai_credentials_provider_active）")
        else:
            print("[dry-run] 预览结束（--apply 执行写入 + 建厂商唯一索引）")

    for problem in problems:
        print(f"[警告] {problem}")
    return 1 if problems and apply else 0


if __name__ == "__main__":
    _bootstrap()
    parser = argparse.ArgumentParser(description="存量凭据统一迁移（去重 / 百炼改名 / DashVector 收编）")
    parser.add_argument("--apply", action="store_true", help="执行写入（缺省 dry-run 预览）")
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.apply)))

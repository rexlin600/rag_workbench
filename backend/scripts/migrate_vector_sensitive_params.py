#!/usr/bin/env python3
"""存量向量库 parameters 敏感明文 → 凭据库迁移 CLI（幂等可重跑，默认 dry-run）。

敏感字段口径（与类型目录 ``sensitive=true`` 一致）：password / api_key /
与其成对的 username 不允许明文落 ``ai_vector_databases.parameters``，
统一经 ``credential_id`` 托管到凭据库（AES-GCM 加密）。

处理规则：
1. 行内命中敏感字段且 ``credential_id`` 为空 → 建凭据（password 在则
   ``basic`` 型：username+password 成对；否则 ``api_key`` 型）→ 回写绑定；
2. 已绑定凭据的行：仅向凭据**回填空缺**密文列（凭据库是唯一密钥源，
   不覆盖已有值），随后从 parameters 剔除已托管键；
3. 仅剩默认值 username（如 postgres/root，无任何真实密钥）的行不建凭据，
   该键保留原值（非秘密，运行时按厂商默认口径回退）。

用法::

    backend/.venv/bin/python backend/scripts/migrate_vector_sensitive_params.py           # 预览
    backend/.venv/bin/python backend/scripts/migrate_vector_sensitive_params.py --apply   # 执行
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(BACKEND_DIR.parent))


def _bootstrap() -> None:
    import os

    os.environ.setdefault("TESTING", "true")


def _parse_parameters(raw: Any) -> list[dict[str, Any]]:
    """parameters 列表归一为 [{name, value}]；dict 形态转单键列表。"""
    if isinstance(raw, list):
        return [p for p in raw if isinstance(p, dict) and p.get("name")]
    if isinstance(raw, dict):
        return [{"name": k, "value": v} for k, v in raw.items()]
    return []


def _catalog_sensitive_names(provider: str, vector_db_name: str) -> tuple[str | None, set[str], dict[str, str]]:
    """返回 (类型标识, 敏感字段名集合, 字段默认值映射)。"""
    from foundation.domains.ai_config.vector_store_registry.catalog import (
        get_vector_store_catalog_service,
    )

    catalog = get_vector_store_catalog_service()
    entry = catalog.get_type(provider) or catalog.get_type(vector_db_name)
    if entry is None:
        return None, set(), {}
    defaults = {
        str(f.get("name")): str(f.get("default"))
        for group in ("connection_fields", "index_fields")
        for f in entry.get(group) or []
        if isinstance(f, dict) and f.get("name")
    }
    return entry["type"], catalog.sensitive_field_names(entry["type"]), defaults


async def main(apply: bool) -> int:
    from sqlalchemy import text

    from foundation.infra.database import AsyncSessionLocal, init_db
    from foundation.infra.secrets import encrypt_secret

    await init_db()

    mode = "[apply] " if apply else "[dry-run] "
    created_credentials = 0
    backfilled_credentials = 0
    bound_rows = 0
    cleaned_rows = 0

    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(
                text(
                    "SELECT id, provider, vector_db_name, vector_db_display_name, "
                    "parameters, credential_id "
                    "FROM public.ai_vector_databases WHERE deleted_flag = false"
                )
            )
        ).fetchall()
        for row_id, provider, db_name, display, parameters, credential_id in rows:
            params = _parse_parameters(parameters)
            if not params:
                continue
            type_name, sensitive_names, defaults = _catalog_sensitive_names(
                str(provider or ""), str(db_name or "")
            )
            if type_name is None or not sensitive_names:
                continue
            values = {
                str(p["name"]): p.get("value")
                for p in params
                if str(p["name"]) in sensitive_names
                and p.get("value") not in (None, "")
            }
            # 仅默认值 username（无真实密钥）：不建凭据、不剔除，保留原值
            real_keys = {
                k: v
                for k, v in values.items()
                if k != "username" or str(v) != defaults.get(k)
            }
            if not real_keys:
                continue
            # username 与真实密钥成对托管
            if "username" in values and "username" not in real_keys:
                real_keys["username"] = values["username"]
            label = (display or db_name or f"#{row_id}").strip()
            if credential_id is None:
                print(
                    f"{mode}ai_vector_databases#{row_id} {provider} · {label}："
                    f"建凭据并绑定（托管字段：{', '.join(sorted(real_keys))}）"
                )
                created_credentials += 1
                bound_rows += 1
                if apply:
                    cred_type = "basic" if real_keys.get("password") else "api_key"
                    cipher_cols = {
                        "api_key_cipher": encrypt_secret(v)
                        for k, v in real_keys.items()
                        if k == "api_key"
                    }
                    cipher_cols.update(
                        {
                            col: encrypt_secret(str(real_keys[key]))
                            for key, col in (
                                ("username", "username_cipher"),
                                ("password", "password_cipher"),
                            )
                            if real_keys.get(key)
                        }
                    )
                    cols = ", ".join(cipher_cols)
                    cred = (
                        await session.execute(
                            text(
                                "INSERT INTO public.ai_credentials "
                                f"(name, provider, credential_type, {cols}, status, deleted_flag, created_at, updated_at) "
                                f"VALUES (:name, :provider, :ctype, {', '.join(f':{c}' for c in cipher_cols)}, 'active', false, NOW(), NOW()) "
                                "RETURNING id"
                            ),
                            {
                                "name": f"[迁移] {provider} · {label} 向量库凭据",
                                "provider": provider,
                                "ctype": cred_type,
                                **cipher_cols,
                            },
                        )
                    ).scalar_one()
                    await session.execute(
                        text(
                            "UPDATE public.ai_vector_databases SET credential_id = :cid "
                            "WHERE id = :rid"
                        ),
                        {"cid": cred, "rid": row_id},
                    )
            else:
                filled = []
                if apply:
                    cred_row = (
                        await session.execute(
                            text(
                                "SELECT api_key_cipher, username_cipher, password_cipher "
                                "FROM public.ai_credentials WHERE id = :cid "
                                "AND deleted_flag = false AND status = 'active'"
                            ),
                            {"cid": credential_id},
                        )
                    ).fetchone()
                    if cred_row is not None:
                        existing = dict(
                            zip(
                                ("api_key", "username", "password"),
                                [c for c in cred_row],
                            )
                        )
                        updates = {
                            col: encrypt_secret(str(real_keys[key]))
                            for key, col in (
                                ("api_key", "api_key_cipher"),
                                ("username", "username_cipher"),
                                ("password", "password_cipher"),
                            )
                            if real_keys.get(key) and not existing.get(key)
                        }
                        if updates:
                            print(
                                f"{mode}ai_vector_databases#{row_id} {provider} · {label}："
                                f"已绑定 credential_id={credential_id}，回填空缺密文列"
                                f"（{', '.join(sorted(updates))}，不覆盖已有值）"
                            )
                            backfilled_credentials += 1
                            set_clause = ", ".join(f"{c} = :{c}" for c in updates)
                            await session.execute(
                                text(
                                    "UPDATE public.ai_credentials "
                                    f"SET {set_clause}, updated_at = NOW() WHERE id = :cid"
                                ),
                                {**updates, "cid": credential_id},
                            )
            # 剔除已托管键（保留其余键值）
            if apply:
                kept = [p for p in params if str(p["name"]) not in real_keys]
                await session.execute(
                    text(
                        "UPDATE public.ai_vector_databases SET parameters = :params "
                        "WHERE id = :rid"
                    ),
                    {"params": json.dumps(kept, ensure_ascii=False), "rid": row_id},
                )
            cleaned_rows += 1
        if apply:
            await session.commit()

    print(
        f"{mode}完成：新建凭据 {created_credentials}，回填空缺 {backfilled_credentials}，"
        f"绑定 {bound_rows} 行，parameters 剔除敏感键 {cleaned_rows} 行"
    )
    if not apply:
        print("[dry-run] 未写库；确认无误后加 --apply 执行")
    return 0


if __name__ == "__main__":
    _bootstrap()
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="真正写库（缺省只预览）")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main(apply=args.apply)))

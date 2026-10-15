#!/usr/bin/env python3
"""存量配置行密文 → 凭据库迁移 CLI（幂等可重跑，默认 dry-run）。

严格口径：凭据库（ai_credentials）是唯一合法密钥源，配置行自带的
``api_key_cipher``（历史上由 import_env_secrets.py 从 .env 回填）不再被
运行时解析。本脚本把 4 张配置表中的存量行密文迁移为凭据库凭据：

1. 行 ``api_key_cipher`` 非空且 ``credential_id`` 为空 → 原密文直接建
   ``ai_credentials``（同一 MASTER_KEY 加密格式，无需重加密）→ 回写
   ``credential_id`` 完成绑定；
2. 默认清空配置行 ``api_key_cipher``（--keep-cipher 可保留）；
3. 已绑定凭据的行仅清残留行密文。

用法::

    backend/.venv/bin/python backend/scripts/migrate_row_ciphers_to_credentials.py           # 预览
    backend/.venv/bin/python backend/scripts/migrate_row_ciphers_to_credentials.py --apply   # 执行
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(BACKEND_DIR.parent))


def _bootstrap() -> None:
    import os

    os.environ.setdefault("TESTING", "true")


# 表名 → (label 取值列, provider 列)
_TABLES = {
    "ai_llm_configs": "model_display_name",
    "ai_embedding_configs": "model_display_name",
    "ai_rerank_configs": "model_display_name",
    "ai_web_search_configs": "config_name",
}


async def main(apply: bool, keep_cipher: bool) -> int:
    from sqlalchemy import text

    from foundation.infra.database import AsyncSessionLocal, init_db

    await init_db()

    mode = "[apply] " if apply else "[dry-run] "
    created_credentials = 0
    bound_rows = 0
    cleared_rows = 0

    async with AsyncSessionLocal() as session:
        for table, label_col in _TABLES.items():
            rows = (
                await session.execute(
                    text(
                        f"SELECT id, provider, {label_col}, api_key_cipher, credential_id "
                        f"FROM public.{table} WHERE deleted_flag = false "
                        f"AND api_key_cipher IS NOT NULL AND api_key_cipher <> ''"
                    )
                )
            ).fetchall()
            for row_id, provider, label, cipher, credential_id in rows:
                display = (label or "").strip() or f"{table}#{row_id}"
                if credential_id is None:
                    print(
                        f"{mode}{table}#{row_id} {provider} · {display}："
                        f"建凭据并绑定（cipher 前缀 {str(cipher)[:10]}…）"
                    )
                    created_credentials += 1
                    bound_rows += 1
                    if apply:
                        cred = (
                            await session.execute(
                                text(
                                    "INSERT INTO public.ai_credentials "
                                    "(name, provider, credential_type, api_key_cipher, status, deleted_flag, created_at, updated_at) "
                                    "VALUES (:name, :provider, 'api_key', :cipher, 'active', false, NOW(), NOW()) "
                                    "RETURNING id"
                                ),
                                {
                                    "name": f"[迁移] {provider} · {display}",
                                    "provider": provider,
                                    "cipher": cipher,
                                },
                            )
                        ).scalar_one()
                        await session.execute(
                            text(
                                f"UPDATE public.{table} SET credential_id = :cid "
                                f"WHERE id = :rid"
                            ),
                            {"cid": cred, "rid": row_id},
                        )
                else:
                    print(
                        f"{mode}{table}#{row_id} {provider} · {display}："
                        f"已绑定 credential_id={credential_id}，仅清残留行密文"
                    )
                    bound_rows += 1
                if apply and not keep_cipher:
                    await session.execute(
                        text(
                            f"UPDATE public.{table} SET api_key_cipher = NULL "
                            f"WHERE id = :rid"
                        ),
                        {"rid": row_id},
                    )
                    cleared_rows += 1
                elif not apply:
                    cleared_rows += 1
        if apply:
            await session.commit()

    print(
        f"{mode}完成：新建凭据 {created_credentials}，绑定/核对 {bound_rows} 行，"
        f"清空行密文 {cleared_rows} 行"
        + ("（--keep-cipher 保留行密文）" if keep_cipher else "")
    )
    if not apply:
        print("[dry-run] 未写库；确认无误后加 --apply 执行")
    return 0


if __name__ == "__main__":
    _bootstrap()
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="真正写库（缺省只预览）")
    parser.add_argument(
        "--keep-cipher", action="store_true", help="保留配置行 api_key_cipher（默认清空）"
    )
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main(apply=args.apply, keep_cipher=args.keep_cipher)))

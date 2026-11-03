"""数据库迁移独立入口（部署前置步骤）。

用法（backend 目录下）::

    .venv/bin/python -m foundation.migrate

设计：迁移收归单点执行——start-local.sh / 未来发布流水线在拉起任何进程前
先调用本入口完成建表与幂等迁移；随后设置 ``RAGWB_SCHEMA_READY=1``，
API / worker 启动时 init_db 走只读快速路径，不再全量重跑迁移，
从根源上消除多进程并发启动的迁移锁竞争。

进程内 init_db 的咨询锁与退避重试保留作兜底：绕过本入口直接起进程
（或快速路径校验失败回退）仍然安全自愈。
"""

from __future__ import annotations

import asyncio
import os

# 必须在 setup_logger 之前设置：迁移日志独立成文件，避免与 API/worker 日志争抢轮转
os.environ.setdefault("RAGWB_LOG_FILENAME", "migrate.log")

from foundation.infra.bootstrap import prepare_environment  # noqa: E402


def main() -> None:
    prepare_environment()

    import foundation.domains  # noqa: F401  # 注册全部域模型（init_db 需要元数据齐全）
    from foundation.infra.database import init_db
    from foundation.infra.logger import setup_logger

    logger = setup_logger("migrate")
    asyncio.run(init_db())
    logger.info("[数据库] 迁移前置完成，schema 已就绪")


if __name__ == "__main__":
    main()

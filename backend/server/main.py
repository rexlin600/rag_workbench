"""RAG Workbench 服务入口（监听端口见 .env 的 PORT，默认 18080）。

薄壳：装配全部在 ``server.bootstrap.app_factory.create_app``。
支持 ``uvicorn server.main:app``（start-local.sh）与直接 ``python server/main.py``；
后者的 sys.path 注入 + HF 缓存目录预备由本文件前置完成（与 worker 入口共用
``foundation.infra.bootstrap.prepare_environment`` 的语义）。
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

_REPO_DIR = Path(__file__).resolve().parents[1]  # backend/
if str(_REPO_DIR) not in sys.path:
    sys.path.insert(0, str(_REPO_DIR))

from foundation.infra.bootstrap import prepare_environment

prepare_environment()

from server.bootstrap.app_factory import create_app

app = create_app()


if __name__ == "__main__":
    import uvicorn

    from foundation.infra.config import HOST, PORT

    uvicorn.run(app, host=HOST, port=PORT)

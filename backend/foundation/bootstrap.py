"""
进程引导：API 服务与后台 worker 进程共用的环境预备。

main.py 在 import 本模块前已自行完成 sys.path 注入（支持直接
`python main.py` 运行）；worker 入口（ingest/__main__.py、benchmark/__main__.py）
则完全依赖本函数。保持两边的环境变量语义一致，避免漂移。
"""

import os
import sys
from pathlib import Path


def prepare_environment() -> None:
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

    _service_dir = Path(__file__).resolve().parents[1]  # foundation/
    _repo_dir = _service_dir.parent                     # backend/（后端 workspace 根）
    if str(_repo_dir) not in sys.path:
        sys.path.insert(0, str(_repo_dir))

    from foundation.utils.runtime_paths_util import RUNTIME_CACHE_ROOT

    hf_cache_root = RUNTIME_CACHE_ROOT / "huggingface"
    hf_cache_root.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("HF_HOME", str(hf_cache_root))
    os.environ.setdefault("HF_HUB_CACHE", str(hf_cache_root / "hub"))
    os.environ.setdefault("SENTENCE_TRANSFORMERS_HOME", str(hf_cache_root / "sentence-transformers"))


def prewarm_jieba() -> None:
    """同步预热 jieba，避免 DashVector 稀疏编码首次请求卡住。"""
    try:
        import logging

        import jieba

        jieba.setLogLevel(logging.WARNING)
        list(jieba.cut("预热"))
    except ImportError:
        pass
    except Exception:
        pass

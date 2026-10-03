"""eval worker 运维启动器：IPv6 损坏网络环境下的 IPv4 优先兜底。

背景（2026-10-03 事故）：本机代理（HTTPS_PROXY=127.0.0.1:7897）进程退出后，
Python httpx/openai 客户端对双栈域名（如 dashscope.aliyuncs.com）优先走
AAAA 记录，而本机 IPv6 路由不通 → 所有 LLM/Embedding/Rerank 调用
APIConnectionError 超时（curl 正常因其走 IPv4）。评测 QA 逐题失败。

本启动器做三件事（仅影响 worker 进程树，不改系统配置、不改仓库默认行为）：
1. getaddrinfo 过滤为 IPv4 优先（保留无 A 记录时的原结果，localhost 不受影响）；
2. 剥离代理环境变量（代理死亡时宁可直连；需要代理时不要用本启动器）；
3. 把 ``scripts/ipv4_sitecustomize`` 注入 PYTHONPATH —— RAGAS 评分沙箱是
   独立 subprocess（继承 PYTHONPATH），其解释器启动时自动加载同款补丁
   （QA 阶段补丁只救主进程，沙箱 judge 不补丁会全军覆没）。

用法：
    PYTHONPATH=src python scripts/run_eval_worker.py
"""
from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path

for _var in (
    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
    "http_proxy", "https_proxy", "all_proxy",
):
    os.environ.pop(_var, None)

_site_dir = str(Path(__file__).resolve().parent / "ipv4_sitecustomize")
if _site_dir not in sys.path:
    sys.path.insert(0, _site_dir)
os.environ["PYTHONPATH"] = os.pathsep.join(
    [_site_dir, *(p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p and p != _site_dir)]
)

import sitecustomize  # noqa: E402,F401  主进程手动加载（幂等）；子进程经 PYTHONPATH 自动加载

if __name__ == "__main__":
    runpy.run_module("rag_workbench.eval_worker", run_name="__main__")

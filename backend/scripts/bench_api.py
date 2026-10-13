#!/usr/bin/env python3
"""常规接口性能基准：对运行中的 server 实测延迟分位数。

口径（用户目标：常规接口 P99 < 200ms）：
- 只测「常规」同步接口（列表/详情类 GET）；不测流式问答、上传、任务创建等异步入队类
- 每个端点先预热（含连接池与 JIT 路径），再按并发批次测量
- 输出 P50/P95/P99/错误数；任一端点 P99 超阈值即退出码 1

用法::

    # 先启动 server：cd backend && .venv/bin/python -m uvicorn server.main:app --port 8080
    backend/.venv/bin/python backend/scripts/bench_api.py [--base-url http://127.0.0.1:8080]
        [--concurrency 20] [--rounds 200] [--p99-ms 200]
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import sys
import time

import httpx

# 常规接口样本（六域各取代表性只读端点；分页小页避免大响应干扰）
ENDPOINTS = [
    ("GET", "/api/v1/llm/configs?page=1&size=10", "模型配置列表"),
    ("GET", "/api/v1/models?page=1&size=10", "模型目录列表"),
    ("GET", "/api/v1/prompts?page=1&size=10", "提示词列表"),
    ("GET", "/api/v1/credentials?page=1&size=10", "凭据列表"),
    ("GET", "/api/v1/pipeline/documents?page=1&size=10", "文档到达态视图"),
    ("GET", "/api/v1/pipeline/jobs?page=1&size=10", "任务列表"),
    ("GET", "/api/v1/graph/entities?page=1&size=10", "图谱实体列表"),
    ("GET", "/api/v1/qa/presets?page=1&size=10", "问答模版列表"),
    ("GET", "/api/v1/eval/runs?page=1&size=10", "评测任务列表"),
    ("GET", "/api/v1/eval/sets?page=1&size=10", "评测集列表"),
    ("GET", "/api/v1/system/middleware", "中间件状态"),
    ("GET", "/api/health", "探活"),
]


def percentile(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(len(ordered) * p / 100))
    return ordered[idx]


async def bench_one(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    concurrency: int,
    rounds: int,
) -> tuple[list[float], int, int]:
    latencies: list[float] = []
    errors = 0
    non_200 = 0
    sem = asyncio.Semaphore(concurrency)

    async def hit() -> None:
        nonlocal errors, non_200
        async with sem:
            start = time.perf_counter()
            try:
                resp = await client.request(method, path)
                if resp.status_code >= 400:
                    non_200 += 1
            except Exception:  # noqa: BLE001
                errors += 1
            latencies.append((time.perf_counter() - start) * 1000)

    # 预热
    for _ in range(min(5, concurrency)):
        await hit()
    latencies.clear()
    non_200 = 0

    await asyncio.gather(*(hit() for _ in range(rounds)))
    return latencies, errors, non_200


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--rounds", type=int, default=200)
    parser.add_argument("--p99-ms", type=float, default=200.0)
    parser.add_argument("--cooldown", type=float, default=3.0, help="端点间冷却秒数")
    parser.add_argument("--endpoints", help="逗号分隔的子串过滤（调试用）")
    args = parser.parse_args()

    endpoints = [
        (m, p, label)
        for m, p, label in ENDPOINTS
        if not args.endpoints or any(f in p for f in args.endpoints.split(","))
    ]

    failed = False
    first = True
    # 长 keepalive + 连接池 ≥ rounds：默认 5s 过期与连接排队都会污染测量
    limits = httpx.Limits(
        max_connections=max(50, args.rounds),
        max_keepalive_connections=max(50, args.rounds),
        keepalive_expiry=300,
    )
    async with httpx.AsyncClient(base_url=args.base_url, timeout=15.0, limits=limits) as client:
        print(f"基准目标: {args.base_url}  并发={args.concurrency} 每端点请求={args.rounds}\n")
        print(f"{'端点':42} {'P50':>8} {'P95':>8} {'P99':>8} {'max':>9} {'错误':>4} {'≥400':>4}")
        for method, path, label in endpoints:
            if first is not False:
                # 端点间冷却：让上一端点高压后的线程池/连接池/GC 回稳，测稳态而非恢复期
                await asyncio.sleep(args.cooldown)
            first = False
            import gc as _gc
            _gc.collect()  # 清理上一端点 200 个响应对象；客户端 GC 暂停会被计入延迟
            latencies, errors, non_200 = await bench_one(client, method, path, args.concurrency, args.rounds)
            if not latencies:
                print(f"{label:42} {'—':>8} 无成功请求（错误 {errors}）")
                failed = True
                continue
            p50 = percentile(latencies, 50)
            p95 = percentile(latencies, 95)
            p99 = percentile(latencies, 99)
            mx = max(latencies)
            verdict = ""
            if p99 > args.p99_ms or errors or non_200 > len(latencies) * 0.01:
                verdict = "  ❌"
                failed = True
            print(
                f"{label:42} {p50:7.1f}ms {p95:7.1f}ms {p99:7.1f}ms {mx:8.1f}ms {errors:>4} {non_200:>4}{verdict}"
            )

    print(f"\n口径: P99 ≤ {args.p99_ms:.0f}ms 且错误=0 且 ≥400 比例 ≤1%")
    print("结果:", "❌ 存在未达标端点" if failed else "✅ 全部达标")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))

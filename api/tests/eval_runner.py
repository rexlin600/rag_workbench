"""
RAG Workbench 最小评估基线运行器

用法:
    python eval_runner.py \\
        --eval-set eval_sets/sample_eval_set.json \\
        --collection my_collection \\
        --api-url http://localhost:8080 \\
        --email admin@example.com --password mypassword \\
        [--llm-judge]            \\
        [--judge-api-key KEY]    \\
        [--judge-base-url URL]   \\
        [--judge-model MODEL]    \\
        [--output results.json]

指标说明:
    keyword_recall      答案中包含 expected_keywords 的比例（0-1，不需要 LLM）
    context_retrieved   检索到至少 1 条文档 (0/1)
    answer_relevance    LLM-as-Judge 对答案相关性的评分（0-1，需 --llm-judge）
    context_precision   LLM-as-Judge 对上下文精度的评分（0-1，需 --llm-judge）
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from typing import Any, Dict, List, Optional


def _login(api_url: str, email: str, password: str) -> str:
    import requests
    resp = requests.post(
        f"{api_url}/api/v1/auth/login",
        json={"email": email, "password": password},
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    token = data.get("data", {}).get("access_token") or data.get("access_token")
    if not token:
        raise ValueError(f"登录响应中未找到 access_token: {data}")
    return token


def _call_rag(api_url: str, token: str, question: str, rag_config: dict) -> Dict[str, Any]:
    import requests

    payload = {
        "provider": rag_config["provider"],
        "vector_db_name": rag_config["vector_db_name"],
        "collection_name": rag_config["collection_name"],
        "question": question,
        "embedding_provider": rag_config["embedding_provider"],
        "embedding_model": rag_config["embedding_model"],
        "top_k": rag_config.get("top_k", 5),
        "metric_type": rag_config.get("metric_type", "COSINE"),
        "llm_provider": rag_config["llm_provider"],
        "llm_model": rag_config["llm_model"],
    }
    if rag_config.get("dimension"):
        payload["dimension"] = rag_config["dimension"]

    resp = requests.post(
        f"{api_url}/api/v1/document-qa/search",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()


def _keyword_recall(answer: str, expected_keywords: List[str]) -> float:
    if not expected_keywords:
        return 1.0
    hits = sum(1 for kw in expected_keywords if kw.lower() in answer.lower())
    return hits / len(expected_keywords)


def _llm_judge(
    question: str,
    context: str,
    answer: str,
    judge_api_key: str,
    judge_base_url: str,
    judge_model: str,
) -> Dict[str, float]:
    """调用 OpenAI 兼容 API 作为 LLM-as-Judge，返回 answer_relevance 和 context_precision"""
    import requests

    prompt = (
        "你是一个 RAG 系统评估专家。请根据以下信息打分（每项 0-1，保留两位小数）：\n\n"
        f"【问题】{question}\n\n"
        f"【检索到的上下文】\n{context[:2000]}\n\n"
        f"【生成的回答】\n{answer[:1000]}\n\n"
        "评分标准：\n"
        "- answer_relevance：回答是否直接、准确地回答了问题（0=完全无关，1=完全准确）\n"
        "- context_precision：上下文是否包含了回答该问题所需的关键信息（0=无用，1=精准充分）\n\n"
        "严格只返回以下 JSON，不要有其他内容：\n"
        '{"answer_relevance": <float>, "context_precision": <float>, "reasoning": "<brief>"}'
    )

    resp = requests.post(
        f"{judge_base_url.rstrip('/')}/chat/completions",
        json={
            "model": judge_model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.0,
            "max_tokens": 200,
        },
        headers={
            "Authorization": f"Bearer {judge_api_key}",
            "Content-Type": "application/json",
        },
        timeout=30,
    )
    resp.raise_for_status()
    raw_text = resp.json()["choices"][0]["message"]["content"]

    # 从响应中提取 JSON（模型可能会在前后附加解释）
    match = re.search(r'\{[^{}]+\}', raw_text, re.DOTALL)
    if not match:
        raise ValueError(f"无法从 judge 响应中解析 JSON: {raw_text!r}")
    return json.loads(match.group())


def _format_table(rows: List[Dict], fields: List[str]) -> str:
    widths = {f: len(f) for f in fields}
    for row in rows:
        for f in fields:
            widths[f] = max(widths[f], len(str(row.get(f, ""))))
    sep = "+" + "+".join("-" * (w + 2) for w in widths.values()) + "+"
    header = "|" + "|".join(f" {f:<{widths[f]}} " for f in fields) + "|"
    lines = [sep, header, sep]
    for row in rows:
        lines.append("|" + "|".join(f" {str(row.get(f,'')):<{widths[f]}} " for f in fields) + "|")
    lines.append(sep)
    return "\n".join(lines)


def run_eval(args) -> Dict:
    import requests

    with open(args.eval_set, encoding="utf-8") as f:
        eval_set = json.load(f)

    questions = eval_set["questions"]
    rag_cfg = dict(eval_set.get("rag_config", {}))

    # CLI 参数覆盖 eval set 配置
    if args.collection:
        rag_cfg["collection_name"] = args.collection
    if args.embedding_provider:
        rag_cfg["embedding_provider"] = args.embedding_provider
    if args.embedding_model:
        rag_cfg["embedding_model"] = args.embedding_model
    if args.llm_provider:
        rag_cfg["llm_provider"] = args.llm_provider
    if args.llm_model:
        rag_cfg["llm_model"] = args.llm_model

    api_url = args.api_url.rstrip("/")

    # 认证
    token = args.token
    if not token and args.email and args.password:
        print(f"[Auth] 登录 {api_url} ...")
        token = _login(api_url, args.email, args.password)
        print("[Auth] 登录成功")
    if not token:
        print("错误：需要提供 --token 或 --email + --password", file=sys.stderr)
        sys.exit(1)

    results = []
    for q_item in questions:
        q_id = q_item["id"]
        question = q_item["question"]
        expected_kw = q_item.get("expected_keywords", [])

        print(f"[{q_id}] {question[:60]}...", end=" ", flush=True)
        start = time.time()

        result_row: Dict[str, Any] = {
            "id": q_id,
            "category": q_item.get("category", ""),
            "question": question,
            "error": None,
            "latency_s": None,
            "context_retrieved": 0,
            "context_count": 0,
            "keyword_recall": None,
            "answer_relevance": None,
            "context_precision": None,
            "answer_preview": "",
        }

        try:
            resp_data = _call_rag(api_url, token, question, rag_cfg)
            elapsed = time.time() - start
            result_row["latency_s"] = round(elapsed, 2)

            if not resp_data.get("success"):
                result_row["error"] = resp_data.get("message", "API returned success=false")
                print(f"ERROR: {result_row['error']}")
                results.append(result_row)
                continue

            data = resp_data.get("data", {})
            answer = data.get("answer", "")
            result_row["answer_preview"] = answer[:120].replace("\n", " ")

            # 检索结果
            sr = data.get("search_results", {})
            sr_list = sr.get("results", []) if isinstance(sr, dict) else []
            result_row["context_retrieved"] = int(len(sr_list) > 0)
            result_row["context_count"] = len(sr_list)

            # 关键词召回率
            result_row["keyword_recall"] = round(_keyword_recall(answer, expected_kw), 3)

            # LLM 评估（可选）
            if args.llm_judge:
                context_text = "\n".join(
                    f"[doc:{i+1}] {r.get('content', r.get('text', ''))[:400]}"
                    for i, r in enumerate(sr_list[:5])
                )
                try:
                    judge_scores = _llm_judge(
                        question=question,
                        context=context_text,
                        answer=answer,
                        judge_api_key=args.judge_api_key or os.getenv("JUDGE_API_KEY", ""),
                        judge_base_url=args.judge_base_url or os.getenv("JUDGE_BASE_URL", "https://api.openai.com/v1"),
                        judge_model=args.judge_model or os.getenv("JUDGE_MODEL", "gpt-4o-mini"),
                    )
                    result_row["answer_relevance"] = round(judge_scores.get("answer_relevance", 0), 3)
                    result_row["context_precision"] = round(judge_scores.get("context_precision", 0), 3)
                except Exception as e:
                    result_row["error"] = f"judge_error: {e}"

            print(
                f"OK  kw_recall={result_row['keyword_recall']:.2f}  "
                f"ctx={result_row['context_count']}  {elapsed:.1f}s"
            )

        except requests.exceptions.RequestException as e:
            result_row["error"] = str(e)
            print(f"HTTP ERROR: {e}")

        results.append(result_row)

    # 汇总
    valid = [r for r in results if r["error"] is None]
    n = len(valid) or 1
    summary = {
        "eval_set": args.eval_set,
        "collection": rag_cfg.get("collection_name"),
        "timestamp": datetime.now().isoformat(),
        "total_questions": len(results),
        "success_count": len(valid),
        "avg_latency_s": round(sum(r["latency_s"] or 0 for r in valid) / n, 2),
        "avg_keyword_recall": round(sum(r["keyword_recall"] or 0 for r in valid) / n, 3),
        "avg_context_retrieved": round(sum(r["context_retrieved"] for r in valid) / n, 3),
    }
    if args.llm_judge:
        judged = [r for r in valid if r["answer_relevance"] is not None]
        nj = len(judged) or 1
        summary["avg_answer_relevance"] = round(sum(r["answer_relevance"] for r in judged) / nj, 3)
        summary["avg_context_precision"] = round(sum(r["context_precision"] for r in judged) / nj, 3)

    print("\n" + "=" * 60)
    print("评估摘要")
    print("=" * 60)
    for k, v in summary.items():
        print(f"  {k}: {v}")

    table_fields = ["id", "category", "keyword_recall", "context_count", "latency_s"]
    if args.llm_judge:
        table_fields += ["answer_relevance", "context_precision"]
    table_fields.append("error")
    print("\n" + _format_table(results, table_fields))

    output = {"summary": summary, "results": results}
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(output, f, ensure_ascii=False, indent=2)
        print(f"\n详细结果已保存到: {args.output}")

    return output


def main():
    parser = argparse.ArgumentParser(
        description="RAG Workbench 评估运行器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--eval-set", default="eval_sets/sample_eval_set.json", help="评估集 JSON 路径")
    parser.add_argument("--api-url", default="http://localhost:8080", help="RAG API 地址")
    parser.add_argument("--collection", help="知识库集合名称（覆盖 eval set 配置）")
    parser.add_argument("--embedding-provider", help="嵌入模型提供商（覆盖）")
    parser.add_argument("--embedding-model", help="嵌入模型名称（覆盖）")
    parser.add_argument("--llm-provider", help="LLM 提供商（覆盖）")
    parser.add_argument("--llm-model", help="LLM 模型名称（覆盖）")
    parser.add_argument("--email", help="登录邮箱（认证）")
    parser.add_argument("--password", help="登录密码（认证）")
    parser.add_argument("--token", help="JWT Bearer 令牌（直接提供，跳过登录）")
    parser.add_argument("--llm-judge", action="store_true", help="启用 LLM-as-Judge 评估")
    parser.add_argument("--judge-api-key", help="Judge LLM API Key（或 env JUDGE_API_KEY）")
    parser.add_argument("--judge-base-url", help="Judge LLM base URL（或 env JUDGE_BASE_URL）")
    parser.add_argument("--judge-model", default="gpt-4o-mini", help="Judge LLM 模型名称（或 env JUDGE_MODEL）")
    parser.add_argument("--output", help="保存详细结果的 JSON 文件路径")
    args = parser.parse_args()
    run_eval(args)


if __name__ == "__main__":
    main()

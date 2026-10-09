"""RAGAS 沙箱子解释器入口：stdin 接收 JSON，stdout 只返回一个 JSON 结果。"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
import warnings

from foundation.domains.eval.services.ragas.ragas_sandbox import _evaluate_payload


def main() -> None:
    logging.disable(logging.CRITICAL)
    warnings.simplefilter("ignore")
    try:
        payload = json.load(sys.stdin)
        scores = asyncio.run(_evaluate_payload(payload))
        print(json.dumps({"ok": True, "scores": scores}, ensure_ascii=False))
    except BaseException as exc:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error_type": type(exc).__name__,
                    "error": str(exc)[:1000],
                },
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()

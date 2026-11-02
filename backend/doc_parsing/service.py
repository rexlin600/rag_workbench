"""DocParsing gRPC 服务：engine loader 的跨进程解析（档 B 承载）。

解析执行转发到 foundation.engine.processing.loader（Wave1-A 新路径，延迟
import + 旧路径 foundation.engine.loader 回退）；文档来源 oneof：
storage_key（对象存储 MinIO，档 B，经 doc_parsing.storage 取回临时文件）或
shared_path（共享卷/本地盘，档 A 直接可读）。分块经 stream 批次回传。
``PARSING__MODE=inproc``（默认）时本服务不部署。
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import grpc

from doc_parsing.gen import doc_parsing_pb2 as pb2
from doc_parsing.gen import doc_parsing_pb2_grpc as pb2_grpc
from doc_parsing.registry import is_registered, loader_catalog
from doc_parsing.storage import StorageNotConfigured
from foundation.infra.settings.core import LOG_LEVEL
from foundation.infra.settings.parsing import (
    PARSING_GRPC_BATCH_SIZE,
    PARSING_GRPC_PORT,
)

logger = logging.getLogger(__name__)

SERVICE_VERSION = "1.0.0"
# 批次回传大小（chunks/批）：平衡流式时延与消息体积
BATCH_SIZE = PARSING_GRPC_BATCH_SIZE


# ── 文档来源解析 ─────────────────────────────────────────────────────────────


def resolve_source(request) -> str:
    """oneof source → 本地可读文件路径。

    shared_path：直接返回（受信网络，不做路径白名单——档 A 单机部署语义）；
    storage_key：从对象存储下载到临时目录后返回（档 B）。
    """
    source = request.WhichOneof("source")
    if source == "shared_path":
        path = str(request.shared_path)
        if not path or not Path(path).exists():
            raise FileNotFoundError(f"共享路径不存在: {path}")
        return path
    if source == "storage_key":
        from doc_parsing.storage import download_to_temp

        return download_to_temp(request.storage_key)
    raise ValueError("ParseRequest.source 必须提供 storage_key / shared_path 之一")


# ── 解析执行（模块级函数：测试可 monkeypatch）────────────────────────────────


def run_parse(loader_id: str, file_path: str, params: dict) -> list:
    """engine loader 执行解析，返回 langchain Document 列表。

    延迟 import + 旧路径回退；loader 未注册抛 KeyError。
    """
    if not is_registered(loader_id):
        raise KeyError(f"未注册的 loader: {loader_id}")
    for module_path in (
        "foundation.engine.processing.loader.factory",
        "foundation.engine.loader.factory",
    ):
        try:
            module = __import__(module_path, fromlist=["LoaderFactory"])
        except ImportError:
            continue
        loader = module.LoaderFactory.create(loader_id, {**(params or {}), "enable": True})
        return loader.load(file_path) or []
    raise ImportError("engine LoaderFactory 不可用（新旧路径均未找到）")


def _chunk_to_pb(doc) -> pb2.DocumentChunk:
    metadata = {}
    for key, value in (getattr(doc, "metadata", None) or {}).items():
        if isinstance(value, str):
            metadata[str(key)] = value
        elif value is None or isinstance(value, (int, float, bool)):
            metadata[str(key)] = json.dumps(value)
        else:
            metadata[str(key)] = json.dumps(value, ensure_ascii=False, default=str)
    return pb2.DocumentChunk(content=getattr(doc, "page_content", "") or "", metadata=metadata)


class DocParsingService(pb2_grpc.DocParsingServicer):
    def Parse(self, request, context):
        """解析：RUNNING(chunks*)* → DONE(chunks*) | ERROR（批次流式回传）。"""
        try:
            params = json.loads(request.params_json) if request.params_json else {}
        except json.JSONDecodeError as exc:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, f"params_json 非法: {exc}")

        try:
            file_path = resolve_source(request)
        except (ValueError, FileNotFoundError, StorageNotConfigured) as exc:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(exc))

        logger.info(
            "[doc_parsing] 解析开始 job=%s loader=%s source=%s",
            request.job_ref, request.loader_id,
            request.WhichOneof("source"),
        )
        try:
            documents = run_parse(request.loader_id, file_path, params)
        except KeyError as exc:
            context.abort(grpc.StatusCode.NOT_FOUND, str(exc))
        except Exception as exc:  # noqa: BLE001
            logger.exception("[doc_parsing] 解析失败 job=%s", request.job_ref)
            yield pb2.ParseProgress(
                phase=pb2.PARSE_PHASE_ERROR, error=str(exc)[:500]
            )
            return

        total = len(documents)
        done = 0
        batch: list[pb2.DocumentChunk] = []
        for doc in documents:
            batch.append(_chunk_to_pb(doc))
            done += 1
            if len(batch) >= BATCH_SIZE:
                yield pb2.ParseProgress(
                    phase=pb2.PARSE_PHASE_RUNNING,
                    percent=int(done / max(total, 1) * 100),
                    message=f"已解析 {done}/{total}",
                    chunks=batch,
                )
                batch = []
        yield pb2.ParseProgress(
            phase=pb2.PARSE_PHASE_DONE,
            percent=100,
            message=f"解析完成 {total} 块",
            chunks=batch,
        )

    def Capabilities(self, request, context):
        try:
            catalog = loader_catalog()
        except ImportError as exc:
            context.abort(grpc.StatusCode.UNAVAILABLE, str(exc))
        return pb2.CapabilitiesReply(
            loaders=[
                pb2.LoaderInfo(
                    loader_id=item["loader_id"],
                    name=item["name"],
                    extensions=item["extensions"],
                )
                for item in catalog
            ],
            version=SERVICE_VERSION,
        )


def serve(port: int | None = None) -> None:
    """启动 gRPC 服务（python -m doc_parsing，:50052）。"""
    port = port or PARSING_GRPC_PORT
    logging.basicConfig(level=LOG_LEVEL)
    server = grpc.server(
        options=[("grpc.max_receive_message_length", 64 * 1024 * 1024)]
    )
    pb2_grpc.add_DocParsingServicer_to_server(DocParsingService(), server)
    bound = server.add_insecure_port(f"[::]:{port}")
    if bound == 0:
        raise RuntimeError(f"gRPC 端口绑定失败: {port}")
    server.start()
    logger.info("[doc_parsing] gRPC 服务已启动 port=%d", port)
    server.wait_for_termination()

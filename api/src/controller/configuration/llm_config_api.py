"""
LLM配置 API 路由
提供LLM配置的 RESTful API 接口
"""

import asyncio
import re
import time

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.core.logging import setup_logger
from src.models.llm_config import LLMConfig
from src.schemas.configuration.req.llm_config_req import (
    LLMConfigCreate,
    LLMConfigTestRequest,
    LLMConfigTestResponse,
    LLMConfigUpdate,
)
from src.services.configuration.llm_config_service import LLMConfigService
from src.core.api_logger import log_api_call

logger = setup_logger(__name__)

router = APIRouter(prefix="/llm-configs", tags=["LLM配置管理"])


# ── 注意：以下静态路径路由必须声明在 /{provider}/{model_name:path} 等 catch-all 路由之前 ──
# FastAPI 按声明顺序匹配路由；若 catch-all 在前，可能优先吃掉 `/llm-configs/1/test` 等请求。

_SENSITIVE_KEY_RE = re.compile(
    # 1) Bearer token (Authorization header dumps)
    r"(Bearer\s+[A-Za-z0-9\-_.]+)"
    # 2) <key/token/secret/authorization> = "value" 上下文（含引号、冒号、JSON 形式）
    #    key 名后可有结束引号（JSON 风格 ``"api_key": "value"``），故 ``['\"]?`` 双侧均允许
    r"|((?:authorization|api[_-]?key|access[_-]?token|secret[_-]?key|token|secret)"
    r"['\"]?\s*[=:]\s*['\"]?[A-Za-z0-9._\-+/=]{16,}['\"]?)"
    # 3) sk-... / sk-proj-... 等厂商 key 前缀格式（OpenAI / Anthropic / DeepSeek / DashScope）
    r"|(sk-[A-Za-z0-9_-]{20,})"
    # 4) JWT 风格三段式 token（部分 ZhipuAI / 自托管厂商使用）
    r"|(eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,})"
    # 5) 其他 <2-6字母>-<20+位字母数字> 前缀格式 key（如 key-xxx...）
    r"|([A-Za-z]{2,6}-[A-Za-z0-9_]{20,})"
    # 6) OpenAI 风格错误消息：Incorrect / Invalid API key provided: ...
    r"|((?:Incorrect|Invalid|bad)\s+(?:API\s+)?key\s+(?:provided:?)\s*['\"]?[A-Za-z0-9\-_.]+['\"]?)",
    re.IGNORECASE,
)


def _sanitize_error(msg: str) -> str:
    """脱敏：去除错误消息中可能暴露的 API key / Bearer token / JWT。

    覆盖模式：
    - ``Authorization: Bearer sk-xxx``
    - ``api_key=...`` / ``api-key: ...`` / ``token: ...`` / ``secret_key: ...``（含 JSON 引号形式）
    - ``sk-xxx...`` 厂商前缀格式（OpenAI/Anthropic/DeepSeek/DashScope）
    - ``eyJxxx.xxx.xxx`` JWT 三段式（ZhipuAI 等）
    - ``Incorrect API key provided: ...`` OpenAI 错误消息
    """
    if not msg:
        return msg
    return _SENSITIVE_KEY_RE.sub("[REDACTED]", msg)


@router.post(
    "/{config_id}/test",
    summary="测试 LLM 配置连通性",
    response_model=LLMConfigTestResponse,
)
@log_api_call
async def test_llm_config(
    config_id: int,
    payload: LLMConfigTestRequest = LLMConfigTestRequest(),
    session: AsyncSession = Depends(get_session),
):
    """
    临时构造 LLMRunnable 发送测试请求（默认 "Hello, please reply OK"）验证可用性。

    超时 10 秒；错误信息已脱敏（去除 Bearer token / api key 暴露）。
    """
    stmt = select(LLMConfig).where(
        LLMConfig.id == config_id,
        LLMConfig.deleted_flag == False,
    )
    result = await session.execute(stmt)
    llm_row = result.scalar_one_or_none()
    if not llm_row:
        raise HTTPException(status_code=404, detail=f"LLM配置 id={config_id} 不存在")

    prompt = (payload.prompt or "Hello, please reply OK").strip() or "Hello, please reply OK"
    # 限制 [1, 30] 秒：避免恶意/失误请求长时间占用 worker 槽位
    timeout = max(1, min(30, int(payload.timeout or 10)))

    started = time.time()
    try:
        from src.services.pipeline.engine.llm import LLMRunnable

        runnable = LLMRunnable(
            llm_row, runtime_params={"default_parameters": {"max_tokens": 64}}
        )
        messages = runnable.build_messages(None, prompt)
        response = await asyncio.wait_for(runnable.ainvoke(messages), timeout=timeout)
    except asyncio.TimeoutError:
        return LLMConfigTestResponse(
            ok=False,
            error=f"调用超时 (>{timeout}s)",
            latency_ms=int((time.time() - started) * 1000),
        )
    except Exception as exc:
        # 注意：原始 traceback 通常包含 SDK 错误体（"Incorrect API key provided: sk-..."）
        # 服务器日志可能落到第三方采集系统，因此对错误也做脱敏后再写入；
        # 不用 logger.exception() 以免完整 traceback 仍带未脱敏 token
        logger.error(
            "[LLM测试] 调用失败 id=%s error=%s",
            config_id, _sanitize_error(str(exc)),
        )
        return LLMConfigTestResponse(
            ok=False,
            error=_sanitize_error(str(exc)),
            latency_ms=int((time.time() - started) * 1000),
        )

    sample = (response.content or "").strip()
    if len(sample) > 200:
        sample = sample[:200] + "..."
    return LLMConfigTestResponse(
        ok=True,
        sample_response=sample,
        latency_ms=int((time.time() - started) * 1000),
    )


# ── 以下为 catch-all 路由 / 列表 / 创建 ─────────────────────────────────────


@router.get("", summary="分页查询LLM配置列表")
@log_api_call
async def get_llm_configs(
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(20, ge=1, le=1000, description="每页数量，默认20"),
    provider: str = Query(None, description="供应商名称，用于筛选"),
    session: AsyncSession = Depends(get_session),
):
    """
    分页查询LLM配置列表

    Args:
        page: 页码，从1开始
        page_size: 每页数量，默认20，最大100
        provider: 供应商名称，用于筛选（可选）
        session: 数据库会话（依赖注入）

    Returns:
        包含LLM配置列表和分页信息的响应
    """
    try:
        service = LLMConfigService(session)
        result = await service.get_llm_configs_paginated(
            page=page, page_size=page_size, provider=provider
        )
        return result
    except Exception as e:
        logger.error(f"查询LLM配置列表失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@router.get("/{provider}/{model_name:path}", summary="根据供应商和模型名称获取LLM配置")
@log_api_call
async def get_llm_config_by_provider_and_model(
    provider: str,
    model_name: str,
    session: AsyncSession = Depends(get_session),
):
    """
    根据供应商和模型名称获取LLM配置详情

    Args:
        provider: 供应商标识
        model_name: 模型名称
        session: 数据库会话（依赖注入）

    Returns:
        LLM配置数据
    """
    try:
        service = LLMConfigService(session)
        llm_config = await service.get_llm_config_by_provider_and_model(
            provider, model_name
        )

        if not llm_config:
            raise HTTPException(
                status_code=404,
                detail=f"LLM配置 '{provider}/{model_name}' 不存在",
            )

        return {"success": True, "data": llm_config}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"查询LLM配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@router.post("", summary="创建LLM配置", status_code=201)
@log_api_call
async def create_llm_config(
    llm_config_data: LLMConfigCreate,
    session: AsyncSession = Depends(get_session),
):
    """
    创建新的LLM配置

    Args:
        llm_config_data: LLM配置创建数据
        session: 数据库会话（依赖注入）

    Returns:
        创建结果和LLM配置数据
    """
    try:
        service = LLMConfigService(session)
        result = await service.create_llm_config(llm_config_data)

        if not result["success"]:
            raise HTTPException(status_code=400, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建LLM配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}")


@router.put("/{provider}/{model_name:path}", summary="更新LLM配置")
@log_api_call
async def update_llm_config(
    provider: str,
    model_name: str,
    llm_config_data: LLMConfigUpdate,
    session: AsyncSession = Depends(get_session),
):
    """
    更新LLM配置

    Args:
        provider: 供应商标识（业务主键的一部分）
        model_name: 模型名称（业务主键的一部分）
        llm_config_data: LLM配置更新数据
        session: 数据库会话（依赖注入）

    Returns:
        更新结果和LLM配置数据
    """
    try:
        service = LLMConfigService(session)
        result = await service.update_llm_config(
            provider, model_name, llm_config_data
        )

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新LLM配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}")


@router.patch("/{provider}/{model_name:path}/enable", summary="启用LLM配置")
@log_api_call
async def enable_llm_config(
    provider: str,
    model_name: str,
    session: AsyncSession = Depends(get_session),
):
    """
    启用LLM配置

    Args:
        provider: 供应商标识（业务主键的一部分）
        model_name: 模型名称（业务主键的一部分）
        session: 数据库会话（依赖注入）

    Returns:
        操作结果和LLM配置数据
    """
    try:
        service = LLMConfigService(session)
        result = await service.toggle_enable_status(provider, model_name, enable=True)

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"启用LLM配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"启用失败: {str(e)}")


@router.patch("/{provider}/{model_name:path}/disable", summary="禁用LLM配置")
@log_api_call
async def disable_llm_config(
    provider: str,
    model_name: str,
    session: AsyncSession = Depends(get_session),
):
    """
    禁用LLM配置

    Args:
        provider: 供应商标识（业务主键的一部分）
        model_name: 模型名称（业务主键的一部分）
        session: 数据库会话（依赖注入）

    Returns:
        操作结果和LLM配置数据
    """
    try:
        service = LLMConfigService(session)
        result = await service.toggle_enable_status(
            provider, model_name, enable=False
        )

        if not result["success"]:
            raise HTTPException(status_code=404, detail=result["message"])

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"禁用LLM配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"禁用失败: {str(e)}")

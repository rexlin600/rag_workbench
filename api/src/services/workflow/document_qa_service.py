"""
文档知识问答 (Document QA) 服务层
整合向量检索、提示词管理和 LLM 生成
"""

import os
import time
from typing import Any, AsyncGenerator, Dict, List, Optional, Union

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.logging import setup_logger
from src.models.llm_config import LLMConfig
from src.models.prompt_template import PromptTemplate
from src.schemas.document.document_qa import (
    DocumentQARequest,
    DocumentQAStats,
    PromptUsed,
    StreamChunk,
    StreamChunkType,
)
from src.schemas.document.similarity_search import (
    RerankSearchResponseData,
    SimilaritySearchRequest,
    VectorSearchResponseData,
)
from src.services.workflow.llm.factory import LLMStrategyFactory
from src.services.workflow.llm.base import StreamChunkType as LLMStreamChunkType
from src.services.workflow.similarity_search_service import SimilaritySearchService
from src.utils.tokenizer_utils import count_llm_tokens

logger = setup_logger(__name__)

# 知识问答配置：最大上下文文档数
MAX_CONTEXT_DOCS = int(os.getenv("MAX_CONTEXT_DOCS", "50"))


class DocumentQAService:
    """知识问答服务"""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.search_service = SimilaritySearchService(session)

    def _build_citation_instruction(self, doc_count: int) -> str:
        """
        构建动态引用指令（核心防幻觉逻辑），这种方法在 Prompt Engineering（提示工程）领域通常被称为 "Dynamic Constraints"（动态约束） 或 "Context-Aware
  Prompting"（上下文感知提示）
        
        Args:
            doc_count: 当前上下文中的文档数量
        """
        return f"""
【引用规范】
1. **来源锁定**：仅允许引用【参考内容】列表中实际出现的 [doc:1] 至 [doc:{doc_count}] 标签。
2. **数字区分**：文中的任何数字（如年份、金额、编号、章节、页码）均不是引用 ID，请勿混淆。
3. **格式严格**：必须使用半角方括号 [doc:N] 格式，且 N 必须在 1-{doc_count} 范围内。
4. **覆盖全过程**：在思考过程和最终回答中，涉及事实处均需标注。
"""

    async def qa(self, request: DocumentQARequest) -> Dict[str, Any]:
        self.session = session
        self.search_service = SimilaritySearchService(session)

    async def qa(self, request: DocumentQARequest) -> Dict[str, Any]:
        """
        知识问答完整流程（非流式）

        Args:
            request: 知识问答请求

        Returns:
            Dict: {
                "search_results": VectorSearchResponseData | RerankSearchResponseData,
                "answer": str,
                "prompt_used": PromptUsed,
                "stats": DocumentQAStats
            }
        """
        start_time = time.time()

        # Step 1: 执行检索
        search_start = time.time()
        search_request = self._build_search_request(request)
        search_results = await self.search_service.search(search_request)
        search_time = time.time() - search_start

        # Step 2: 获取 LLM 配置（需要在构建提示词之前获取，用于 token 限制）
        llm_config = await self._get_llm_config(request)

        # Step 3: 构建提示词
        prompt_template = await self._get_prompt_template(request)
        system_prompt, user_prompt = self._build_prompts(
            request.question,
            search_results,
            prompt_template,
            request,
            llm_config
        )

        # Step 4: 调用 LLM 生成答案（非流式）
        generation_start = time.time()

        # 构建 LLM 策略
        model_config = self._build_llm_model_config(llm_config)
        llm_strategy = LLMStrategyFactory.create(
            llm_config.provider,
            llm_config.model_name,
            model_config
        )

        # 构建消息
        messages = llm_strategy._build_messages(system_prompt, user_prompt)

        # 非流式调用（确保 stream=False）
        non_stream_params = {**request.llm_parameters, "stream": False}
        llm_response = await llm_strategy.chat(messages, **non_stream_params)

        generation_time = time.time() - generation_start
        total_time = time.time() - start_time

        # 构建统计信息
        stats = DocumentQAStats(
            search_time=search_time,
            reasoning_time=None,  # 非流式无法分离思考时间，包含在 generation_time 中
            generation_time=generation_time,
            total_time=total_time,
            search_tokens=None,  # 检索 tokens 暂未统计
            reasoning_tokens=llm_response.reasoning_tokens if hasattr(llm_response, 'reasoning_tokens') else None,
            input_tokens=llm_response.input_tokens,
            output_tokens=llm_response.output_tokens,
            total_tokens=llm_response.total_tokens,
        )

        return {
            "search_results": search_results,
            "answer": llm_response.content,
            "reasoning_content": getattr(llm_response, 'reasoning_content', None),
            "prompt_used": PromptUsed(
                system_prompt=system_prompt,
                user_prompt=user_prompt
            ),
            "stats": stats
        }

    async def qa_stream(
        self,
        request: DocumentQARequest
    ) -> AsyncGenerator[StreamChunk, None]:
        """
        知识问答流式输出

        Args:
            request: 知识问答请求

        Yields:
            StreamChunk
        """
        start_time = time.time()

        # Step 1: 执行检索
        search_start = time.time()
        search_request = self._build_search_request(request)
        search_results = await self.search_service.search(search_request)
        search_time = time.time() - search_start

        # 返回检索结果
        yield StreamChunk(type=StreamChunkType.SEARCH_RESULT, data=search_results)

        # Step 2: 获取 LLM 配置（需要在构建提示词之前获取，用于 token 限制）
        llm_config = await self._get_llm_config(request)

        # Step 3: 构建提示词
        prompt_template = await self._get_prompt_template(request)
        system_prompt, user_prompt = self._build_prompts(
            request.question,
            search_results,
            prompt_template,
            request,
            llm_config
        )

        # Step 4: 流式调用 LLM
        generation_start = time.time()
        reasoning_start = None  # 思考开始时间
        reasoning_end = None    # 思考结束时间
        reasoning_tokens = 0   # 思考过程 tokens

        input_tokens = 0
        output_tokens = 0
        has_content = False  # 用于跟踪是否有内容被生成
        received_usage = False  # 用于跟踪是否收到了 usage 信息

        logger.debug(f"开始 LLM 流式调用: provider={llm_config.provider}, model={llm_config.model_name}")

        async for chunk in self._call_llm_stream(
            system_prompt,
            user_prompt,
            llm_config,
            request.llm_parameters
        ):
            # 处理 LLM 返回的不同类型 chunk
            if chunk.type == LLMStreamChunkType.REASONING:
                # 思考过程
                if reasoning_start is None:
                    reasoning_start = time.time()  # 记录思考开始时间
                reasoning_tokens += 1
                yield StreamChunk(type=StreamChunkType.REASONING_CHUNK, content=chunk.content)
            elif chunk.type == LLMStreamChunkType.TOKEN:
                # 答案内容
                # 如果这是第一个 token 且之前有思考过程，记录思考结束时间
                if reasoning_start is not None and reasoning_end is None:
                    reasoning_end = time.time()
                output_tokens += 1
                has_content = True
                if output_tokens == 1:
                    logger.debug(f"收到第一个 token: '{chunk.content}'")
                yield StreamChunk(type=StreamChunkType.ANSWER_CHUNK, content=chunk.content)
            elif chunk.type == LLMStreamChunkType.USAGE:
                # Token 使用统计
                input_tokens = chunk.input_tokens
                received_usage = True
                logger.debug(f"收到 usage 信息: input_tokens={input_tokens}")
            elif chunk.type == LLMStreamChunkType.ERROR:
                # 错误
                logger.error(f"LLM 返回错误: {chunk.error}")
                yield StreamChunk(type=StreamChunkType.ERROR, error=chunk.error)

        generation_time = time.time() - generation_start
        total_time = time.time() - start_time

        # 计算思考时间（如果有思考过程）
        reasoning_time = None
        if reasoning_start is not None:
            if reasoning_end is not None:
                reasoning_time = reasoning_end - reasoning_start
            else:
                # 只有思考过程，没有答案内容
                reasoning_time = time.time() - reasoning_start if reasoning_start else None

        logger.debug(f"LLM 流式调用完成: input_tokens={input_tokens}, output_tokens={output_tokens}, reasoning_tokens={reasoning_tokens}, reasoning_time={reasoning_time}, has_content={has_content}, received_usage={received_usage}")

        # 如果没有收到 usage 信息，尝试估算 input_tokens
        if not received_usage and input_tokens == 0:
            # 使用对应 LLM 的 tokenizer 进行准确计算
            full_prompt = f"{system_prompt}\n\n{user_prompt}"

            try:
                # 根据 LLM 的 provider 和 model 使用对应的 tokenizer
                estimated_input_tokens = count_llm_tokens(
                    full_prompt,
                    llm_config.provider,
                    llm_config.model_name
                )
                logger.info(f"[知识问答流式] 未收到 usage 信息，使用 tokenizer 估算 input_tokens: {estimated_input_tokens} (provider={llm_config.provider}, model={llm_config.model_name})")
            except Exception as e:
                # tokenizer 加载失败，回退到字符估算
                prompt_chars = len(full_prompt)
                estimated_input_tokens = prompt_chars // 3
                logger.warning(f"[知识问答流式] tokenizer 加载失败: {e}，使用字符估算: {estimated_input_tokens}")

            input_tokens = estimated_input_tokens

        # 计算总 tokens（包含思考 tokens）
        total_tokens = input_tokens + output_tokens
        if reasoning_tokens:
            total_tokens += reasoning_tokens

        # 返回完成统计
        stats = DocumentQAStats(
            search_time=search_time,
            reasoning_time=reasoning_time,
            generation_time=generation_time,
            total_time=total_time,
            search_tokens=None,  # 检索 tokens 暂未统计
            reasoning_tokens=reasoning_tokens if reasoning_tokens > 0 else None,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens
        )
        logger.debug(f"[知识问答流式] 返回统计信息: {stats.model_dump()}")

        yield StreamChunk(
            type=StreamChunkType.DONE,
            stats=stats
        )

    def _build_search_request(self, request: DocumentQARequest) -> SimilaritySearchRequest:
        """构建检索请求"""
        return SimilaritySearchRequest(
            # 知识库配置
            provider=request.provider,
            vector_db_name=request.vector_db_name,
            collection_name=request.collection_name,
            # 查询配置
            query_text=request.question,
            # 嵌入模型配置
            embedding_provider=request.embedding_provider,
            embedding_model=request.embedding_model,
            dimension=request.dimension,
            # 向量检索参数
            top_k=request.top_k,
            threshold=request.threshold,
            filter_expression=request.filter_expression,
            metric_type=request.metric_type,
            search_params=request.search_params,
            output_fields=request.output_fields,
            partition_names=request.partition_names,
            consistency_level=request.consistency_level,
            timeout=request.timeout,
            offset=request.offset,
            # Rerank 配置
            rerank_provider=request.rerank_provider,
            rerank_model=request.rerank_model,
            recall_top_k=request.recall_top_k,
            rerank_top_n=request.rerank_top_n,
            rerank_threshold=request.rerank_threshold,
        )

    async def _get_prompt_template(
        self,
        request: DocumentQARequest
    ) -> Optional[PromptTemplate]:
        """获取提示词模板"""
        if request.prompt_template_mode == "system" and request.prompt_template_id:
            stmt = select(PromptTemplate).where(
                PromptTemplate.id == request.prompt_template_id,
                PromptTemplate.template_type == 1,  # 1-RAG查询
                PromptTemplate.is_enabled == True
            )
            result = await self.session.execute(stmt)
            return result.scalar_one_or_none()
        return None

    def _extract_content_from_result(self, result) -> str:
        """
        从检索结果中提取内容

        支持多种字段来源，确保不遗漏任何内容：
        1. content (标准字段)
        2. custom_fields.text (兼容旧数据)
        3. metadata.text (备选字段)

        Args:
            result: 检索结果对象

        Returns:
            str: 提取的内容
        """
        # 尝试多种字段来源
        content = result.content if hasattr(result, 'content') else ""
        if content and content.strip():
            return content

        # 尝试 custom_fields.text
        if hasattr(result, 'custom_fields') and isinstance(result.custom_fields, dict):
            content = result.custom_fields.get('text', '')
            if content and content.strip():
                return content

        # 尝试 metadata.text
        if hasattr(result, 'metadata') and isinstance(result.metadata, dict):
            content = result.metadata.get('text', '')
            if content and content.strip():
                return content

        # 所有字段都为空
        return ""

    def _build_prompts(
        self,
        question: str,
        search_results: Union[VectorSearchResponseData, RerankSearchResponseData],
        prompt_template: Optional[PromptTemplate],
        request: DocumentQARequest,
        llm_config: LLMConfig
    ) -> tuple[str, str]:
        """构建系统提示词和用户提示词"""
        # 构建上下文
        context_docs = []
        empty_content_count = 0

        # 从 LLM 配置中获取 token 限制
        # 优先使用 max_input_tokens，其次使用 context_window，最后使用默认值
        max_input_tokens = llm_config.max_input_tokens or llm_config.context_window or 30720
        # 预留一些空间给系统提示词、问题、答案等（约 4000 tokens）
        reserved_tokens = 4000
        available_tokens = max_input_tokens - reserved_tokens

        logger.debug(f"[构建上下文] 模型: {llm_config.provider}/{llm_config.model_name}, max_input_tokens: {max_input_tokens}, 可用: {available_tokens}")

        # 确定使用的文档数量（不超过配置的最大值）
        # 注意：search_results 已经在 SimilaritySearchService 中根据 top_k 或 rerank_top_n 进行了截断
        # 这里只需要确保不超过系统硬性限制 MAX_CONTEXT_DOCS
        context_limit = min(len(search_results.results), MAX_CONTEXT_DOCS)

        logger.debug(f"[构建上下文] 检索结果总数: {len(search_results.results)}, 将使用前 {context_limit} 条构建上下文（最大限制: {MAX_CONTEXT_DOCS}）")

        # 先提取所有候选文档的内容和分数
        candidates = []
        for idx, result in enumerate(search_results.results[:context_limit], 1):
            # 优先使用 rerank_score，否则使用 score
            if hasattr(result, 'rerank_score'):
                score = result.rerank_score
            else:
                score = result.score

            # 使用统一的内容提取方法
            content = self._extract_content_from_result(result)

            # 统计空内容数量
            if not content or not content.strip():
                empty_content_count += 1
                logger.warning(f"[构建上下文] 文档 {idx} 内容为空！result.id={result.id}, 可用字段: {list(result.__dict__.keys())}")

            candidates.append({
                'idx': idx,
                'id': result.id, # 记录数据库真实 ID
                'score': score,
                'content': content if content else '[无内容]',
                'content_length': len(content) if content else 0
            })

        # 动态调整文档数量，确保不超过模型 token 限制
        # 逐步增加文档数量，使用模型的实际 tokenizer 计算 token 数量

        # 逐步增加文档数量，直到接近 token 限制
        total_tokens = 0
        final_docs = []

        for candidate in candidates:
            # 估算添加这个文档后的内容（包括格式化字符）
            doc_content = f"[doc:{candidate['idx']}] (相似度: {candidate['score']:.4f})\n{candidate['content']}\n\n"

            # 使用模型的实际 tokenizer 计算 token 数量
            doc_tokens = count_llm_tokens(doc_content, llm_config.provider, llm_config.model_name)

            # 估算总 tokens（文档 + 预留模板空间）
            new_total_tokens = total_tokens + doc_tokens

            if new_total_tokens <= available_tokens:
                final_docs.append(candidate)
                total_tokens += doc_tokens
            else:
                # 添加这个文档会超过限制，停止添加
                logger.debug(f"[构建上下文] 停止添加文档：当前 {new_total_tokens} tokens，超过可用限制 {available_tokens} tokens（模型 max_input_tokens: {max_input_tokens}）")
                break

        # 构建上下文字符串
        for doc in final_docs:
            context_docs.append(
                f"[doc:{doc['idx']}] (相似度: {doc['score']:.4f})\n{doc['content']}"
            )

        # 添加上下文数据头，声明数据格式（Schema），不包含指令性 Prompt
        # 增加负面约束：明确禁止使用超出范围的序号或章节号
        context_header = (
            f"参考内容 (共 {len(final_docs)} 条，引用格式: [doc:N], N为本列表序号 1-{len(final_docs)}):\n"
            f"重要提示：请严格只引用 [doc:1] 到 [doc:{len(final_docs)}] 之间的来源。\n"
            f"切勿将文中的章节号（如 [30], [59]）误用作引用序号。\n\n"
        )
        context = context_header + "\n\n".join(context_docs)

        # 记录最终统计
        logger.info(f"[构建上下文] 候选: {len(candidates)}, 实际使用: {len(final_docs)}, 空内容: {empty_content_count}, 上下文: {len(context)} 字符, {total_tokens} tokens (模型: {llm_config.provider}/{llm_config.model_name})")

        # 使用模板或自定义提示词
        template_str_log = ""  # 用于日志记录
        
        if prompt_template:
            system_prompt = prompt_template.system_prompt or "你是一个专业的问答助手。"
            # 日志：系统提示词信息
            logger.info(f"[提示词] 使用系统提示词: {prompt_template.template_name} (ID: {prompt_template.id})")
            
            # 兼容两种占位符名称：{question} 和 {query}
            template_content = prompt_template.user_prompt_template
            template_str_log = template_content
            
            # 先尝试用 {question}，如果失败则用 {query}
            try:
                user_prompt = template_content.format(
                    context=context,
                    question=question
                )
            except KeyError:
                user_prompt = template_content.format(
                    context=context,
                    query=question
                )
        else:
            # 自定义提示词
            system_prompt = request.custom_system_prompt or "你是一个专业的问答助手。"
            logger.info(f"[提示词] 使用默认/自定义系统提示词")
            
            user_prompt_template = request.custom_user_prompt_template or (
                "基于以下参考内容回答问题。如果参考内容中没有相关信息，请明确说明。\n\n"
                "参考内容:\n{context}\n\n"
                "问题: {question}\n\n"
                "请回答:"
            )
            
            user_prompt = user_prompt_template.format(
                context=context,
                question=question
            )
            
        # 强制追加动态引用指令（传入实际文档数量）
        citation_instruction = self._build_citation_instruction(len(final_docs))
        system_prompt = f"{system_prompt}\n\n{citation_instruction}"
            
        # 日志：用户提示词详细信息（简化上下文打印）
        # 这里打印的是数据库真实的 ID (对应前端显示的 #ID)
        db_ids_log = [d['id'] for d in final_docs]
        logger.info(f"[提示词] 用户问题: {question}")
        logger.info(f"[提示词] 喂给LLM的数据库文档ID列表: {db_ids_log}")

        return system_prompt, user_prompt

    async def _get_llm_config(
        self,
        request: DocumentQARequest
    ) -> LLMConfig:
        """获取 LLM 配置（支持模型名称前缀匹配）"""
        # 先尝试精确匹配
        stmt = select(LLMConfig).where(
            LLMConfig.provider == request.llm_provider,
            LLMConfig.model_name == request.llm_model,
            LLMConfig.is_enabled == True
        )
        result = await self.session.execute(stmt)
        llm_config = result.scalar_one_or_none()

        # 如果精确匹配失败，尝试前缀匹配（用于处理带版本后缀的模型名称）
        if not llm_config:
            stmt = select(LLMConfig).where(
                LLMConfig.provider == request.llm_provider,
                LLMConfig.model_name.like(f"{request.llm_model}-%"),
                LLMConfig.is_enabled == True
            ).order_by(LLMConfig.id)
            result = await self.session.execute(stmt)
            llm_config = result.scalar_one_or_none()

            if llm_config:
                self.logger.info(
                    f"LLM 配置前缀匹配: {request.llm_model} -> {llm_config.model_name}"
                )

        if not llm_config:
            raise ValueError(
                f"未找到或未启用 LLM 配置: {request.llm_provider}/{request.llm_model}"
            )
        return llm_config

    def _build_llm_model_config(self, llm_config: LLMConfig) -> Dict[str, Any]:
        """构建 LLM 模型配置"""
        # 转换 parameters 列表为字典
        model_config = {}
        if isinstance(llm_config.parameters, list):
            for param in llm_config.parameters:
                name = param.get("name")
                value = param.get("value")
                if value is None or value == "":
                    value = param.get("default")
                if name:
                    model_config[name] = value
        else:
            model_config = llm_config.parameters

        # 添加 base_url（如果有）
        if llm_config.base_url:
            model_config["base_url"] = llm_config.base_url

        return model_config

    async def _call_llm(
        self,
        system_prompt: str,
        user_prompt: str,
        llm_config: LLMConfig,
        llm_parameters: Dict[str, Any],
        stream: bool = False
    ):
        """
        调用 LLM（非流式）

        Returns:
            LLMResponse
        """
        # 构建 LLM 策略
        model_config = self._build_llm_model_config(llm_config)
        llm_strategy = LLMStrategyFactory.create(
            llm_config.provider,
            llm_config.model_name,
            model_config
        )

        # 构建消息
        messages = llm_strategy._build_messages(system_prompt, user_prompt)

        # 调用 LLM
        response = await llm_strategy.chat(messages, **llm_parameters)
        return response

    async def _call_llm_stream(
        self,
        system_prompt: str,
        user_prompt: str,
        llm_config: LLMConfig,
        llm_parameters: Dict[str, Any]
    ):
        """
        调用 LLM（流式）

        Yields:
            StreamChunk
        """
        # 构建 LLM 策略
        model_config = self._build_llm_model_config(llm_config)
        llm_strategy = LLMStrategyFactory.create(
            llm_config.provider,
            llm_config.model_name,
            model_config
        )

        # 构建消息
        messages = llm_strategy._build_messages(system_prompt, user_prompt)

        # 调试日志：记录 LLM 请求参数
        logger.debug(f"[LLM 请求] provider={llm_config.provider}, model={llm_config.model_name}")
        logger.debug(f"[LLM 请求] messages_count={len(messages)}, parameters={llm_parameters}")

        # 流式调用（强制 stream=True）
        stream_params = {**llm_parameters, "stream": True}
        async for chunk in llm_strategy.chat_stream(messages, **stream_params):
            yield chunk

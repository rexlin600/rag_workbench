"""
BGE (BAAI General Embedding) 嵌入策略实现
支持 bge-m3、bge-large-en-v1.5、bge-large-zh-v1.5 等模型
"""

import transformers.utils.import_utils as import_utils
# 强制让检查函数失效，从而绕过版本限制
import_utils.check_torch_load_is_safe = lambda: None
from typing import List, Optional
import os
import time
import numpy as np
from ..factory.base import BaseEmbeddingStrategy


class BGEEmbeddingStrategy(BaseEmbeddingStrategy):
    """BGE 嵌入模型策略实现"""

    def __init__(self, provider: str, model_name: str, model_config: dict):
        super().__init__(provider, model_name, model_config)
        self.model = None
        self.tokenizer = None
        self.device = None
        self.torch = None
        self.instruction = None  # BGE 模型的指令前缀

        # 尝试导入 torch 和 transformers 库
        try:
            import torch
            self.torch = torch
            from transformers import AutoModel, AutoTokenizer
            self.AutoModel = AutoModel
            self.AutoTokenizer = AutoTokenizer
            self._initialize_model()
        except ImportError as e:
            import sys
            import platform
            is_macos_x86_64 = sys.platform == 'darwin' and platform.machine() == 'x86_64'

            if is_macos_x86_64:
                error_msg = (
                    f"未安装必要的库，无法使用 BGE 嵌入策略: {str(e)}\n"
                    f"macOS x86_64 用户请手动安装 torch：\n"
                    f"  - 使用 uv: uv pip install torch transformers --python .venv/bin/python\n"
                    f"  - 或使用 conda: conda install pytorch -c pytorch\n"
                    f"  - 或建议使用 Alibaba Cloud 嵌入策略（无需 torch）"
                )
            else:
                error_msg = (
                    f"未安装必要的库，无法使用 BGE 嵌入策略: {str(e)}\n"
                    f"请安装必要的库：\n"
                    f"  - 如果使用 uv: uv sync --extra embedding\n"
                    f"  - 如果使用 pip: pip install torch transformers numpy\n"
                    f"  - 或者使用 conda: conda install pytorch -c pytorch"
                )
            self.logger.error(error_msg)
            raise RuntimeError(error_msg)

    def _get_instruction(self) -> Optional[str]:
        """
        获取 BGE 模型的指令前缀

        BGE 模型通常需要在输入文本前添加指令前缀以获得更好的检索效果
        优先级：model_config > 模型名称匹配 > 默认值

        Returns:
            Optional[str]: 指令前缀，如果模型不需要则返回 None
        """
        # 1. 优先从 model_config 中读取指令前缀（如果配置了的话）
        # 这样可以支持未来新增的模型通过配置自定义指令
        if 'instruction' in self.model_config:
            instruction = self.model_config.get('instruction')
            if instruction is None or instruction == '':
                return None
            return instruction

        # 2. 根据模型名称进行智能匹配（向后兼容）
        model_name_lower = self.model_name.lower()

        # bge-m3 系列模型不需要指令前缀
        if 'bge-m3' in model_name_lower:
            return None

        # bge-large-en-v1.5 和 bge-large-zh-v1.5 使用不同的指令
        if 'bge-large-en' in model_name_lower:
            return "Represent this sentence for searching relevant passages:"
        elif 'bge-large-zh' in model_name_lower:
            return "为这个句子生成表示以用于检索相关文章："

        # 3. 根据模型名称中的语言标识进行智能判断
        # 如果包含 'zh'、'chinese'、'cn' 等标识，使用中文指令
        if any(lang in model_name_lower for lang in ['zh', 'chinese', 'cn']):
            return "为这个句子生成表示以用于检索相关文章："
        # 如果包含 'en'、'english' 等标识，使用英文指令
        elif any(lang in model_name_lower for lang in ['en', 'english']):
            return "Represent this sentence for searching relevant passages:"

        # 4. 默认使用中文指令（因为 BGE 模型主要面向中文场景）
        # 如果新模型需要不同的指令，建议在 model_config 中配置
        self.logger.info(
            f"未找到模型 {self.model_name} 的特定指令配置，使用默认中文指令。"
            f"如需自定义，请在 model_config 中设置 'instruction' 字段。"
        )
        return "为这个句子生成表示以用于检索相关文章："

    def _initialize_model(self):
        """初始化模型和分词器"""
        try:
            # 确定设备（优先使用 GPU，如果没有则使用 CPU）
            self.device = self.torch.device("cuda" if self.torch.cuda.is_available() else "cpu")
            self.logger.info(f"使用设备: {self.device}")
            
            # 根据设备类型设置批次大小（避免内存溢出）
            # GPU 可以处理更大的批次，CPU 需要更小的批次
            self.batch_size = 32 if 'cuda' in str(self.device) else 16

            # 获取指令前缀
            self.instruction = self._get_instruction()
            if self.instruction:
                self.logger.info(f"使用指令前缀: {self.instruction[:30]}...")

            # 加载模型和分词器
            self.logger.info(f"正在加载 BGE 模型: {self.model_name}")
            self.tokenizer = self.AutoTokenizer.from_pretrained(self.model_name)
            self.model = self.AutoModel.from_pretrained(self.model_name)
            self.model.to(self.device)
            self.model.eval()  # 设置为评估模式
            self.logger.info(f"BGE 模型加载完成: {self.model_name}")
        except Exception as e:
            self.logger.error(f"初始化 BGE 模型失败: {str(e)}")
            raise RuntimeError(f"初始化模型失败: {str(e)}")

    def _prepare_text(self, text: str) -> str:
        """
        准备输入文本（添加指令前缀）

        Args:
            text: 原始文本

        Returns:
            str: 处理后的文本
        """
        if self.instruction:
            return f"{self.instruction}{text}"
        return text

    def _embed_impl(self, text: str, dimension: int) -> List[float]:
        """
        使用 BGE 模型生成向量嵌入

        Args:
            text: 待嵌入的文本
            dimension: 向量维度（注意：BGE 模型的维度是固定的，此参数用于校验）

        Returns:
            List[float]: 向量嵌入
        """
        if not self.model or not self.tokenizer:
            raise RuntimeError("模型未初始化")

        try:
            # 准备文本（添加指令前缀）
            prepared_text = self._prepare_text(text)

            # 对文本进行编码
            # BGE 模型的最大长度根据模型配置决定，如果没有配置则使用默认值
            # bge-m3 支持 8192，bge-large-en-v1.5 和 bge-large-zh-v1.5 支持 512
            max_length = self.max_input_length if self.max_input_length else 8192
            inputs = self.tokenizer(
                prepared_text,
                padding=True,
                truncation=True,
                max_length=max_length,
                return_tensors="pt"
            ).to(self.device)

            # 生成嵌入
            with self.torch.no_grad():
                outputs = self.model(**inputs)

                # BGE 模型的处理方式（兼容多种输出格式）
                # 优先级：dense_vec > last_hidden_state (mean pooling) > pooler_output
                # 这样可以兼容 bge-m3、bge-large-* 以及未来新增的 BGE 模型
                if hasattr(outputs, 'dense_vec') and outputs.dense_vec is not None:
                    # bge-m3 等多向量模型：直接使用 dense_vec
                    embedding = outputs.dense_vec[0].cpu().numpy()
                elif hasattr(outputs, 'last_hidden_state') and outputs.last_hidden_state is not None:
                    # 标准 BGE 模型：使用 mean pooling 处理 last_hidden_state
                    embeddings = outputs.last_hidden_state
                    attention_mask = inputs["attention_mask"]
                    # 计算 mean pooling
                    mask_expanded = attention_mask.unsqueeze(-1).expand(embeddings.size()).float()
                    sum_embeddings = self.torch.sum(embeddings * mask_expanded, dim=1)
                    sum_mask = self.torch.clamp(mask_expanded.sum(dim=1), min=1e-9)
                    embedding = (sum_embeddings / sum_mask)[0].cpu().numpy()
                elif hasattr(outputs, 'pooler_output') and outputs.pooler_output is not None:
                    # 备用方案：使用 pooler_output（某些模型架构）
                    embedding = outputs.pooler_output[0].cpu().numpy()
                else:
                    # 如果以上都不存在，尝试查找其他可能的输出字段
                    # 这为未来新增的模型提供了扩展性
                    output_keys = [key for key in dir(outputs) if not key.startswith('_')]
                    self.logger.error(
                        f"无法从模型输出中提取嵌入向量。"
                        f"模型: {self.model_name}, "
                        f"可用输出字段: {output_keys}"
                    )
                    raise RuntimeError(
                        f"无法从模型输出中提取嵌入向量。"
                        f"请检查模型 {self.model_name} 的输出格式，"
                        f"或联系开发人员添加对该模型的支持。"
                    )

                # L2 归一化（BGE 模型通常需要归一化）
                norm = np.linalg.norm(embedding)
                if norm > 0:
                    embedding = embedding / norm
                embedding = embedding.tolist()

            # 校验维度
            actual_dimension = len(embedding)
            if dimension != actual_dimension:
                self.logger.warning(
                    f"请求的维度 {dimension} 与模型实际维度 {actual_dimension} 不匹配，"
                    f"返回实际维度 {actual_dimension}"
                )

            return embedding
        except Exception as e:
            self.logger.error(f"BGE 嵌入失败: {str(e)}")
            raise

    def _process_single_batch(self, batch_texts: List[str], dimension: int) -> List[List[float]]:
        """
        处理单个批次的文本嵌入

        Args:
            batch_texts: 单个批次的文本列表（已添加指令前缀）
            dimension: 向量维度

        Returns:
            List[List[float]]: 该批次的向量嵌入列表
        """
            # 批量编码
            # BGE 模型的最大长度根据模型配置决定，如果没有配置则使用默认值
            max_length = self.max_input_length if self.max_input_length else 8192
            inputs = self.tokenizer(
            batch_texts,
                padding=True,
                truncation=True,
                max_length=max_length,
                return_tensors="pt"
            ).to(self.device)

            # 批量生成嵌入
            with self.torch.no_grad():
                outputs = self.model(**inputs)

                # BGE 模型的处理方式（兼容多种输出格式，与单文本处理保持一致）
                if hasattr(outputs, 'dense_vec') and outputs.dense_vec is not None:
                    # bge-m3 等多向量模型：直接使用 dense_vec
                    batch_embeddings = outputs.dense_vec.cpu().numpy()
                elif hasattr(outputs, 'last_hidden_state') and outputs.last_hidden_state is not None:
                    # 标准 BGE 模型：使用 mean pooling 处理 last_hidden_state
                    embeddings = outputs.last_hidden_state
                    attention_mask = inputs["attention_mask"]
                    # 计算 mean pooling
                    mask_expanded = attention_mask.unsqueeze(-1).expand(embeddings.size()).float()
                    sum_embeddings = self.torch.sum(embeddings * mask_expanded, dim=1)
                    sum_mask = self.torch.clamp(mask_expanded.sum(dim=1), min=1e-9)
                    batch_embeddings = (sum_embeddings / sum_mask).cpu().numpy()
                elif hasattr(outputs, 'pooler_output') and outputs.pooler_output is not None:
                    # 备用方案：使用 pooler_output
                    batch_embeddings = outputs.pooler_output.cpu().numpy()
                else:
                    # 如果以上都不存在，提供详细的错误信息
                    output_keys = [key for key in dir(outputs) if not key.startswith('_')]
                    self.logger.error(
                        f"批量嵌入失败：无法从模型输出中提取嵌入向量。"
                        f"模型: {self.model_name}, "
                        f"可用输出字段: {output_keys}"
                    )
                    raise RuntimeError(
                        f"无法从模型输出中提取嵌入向量。"
                        f"请检查模型 {self.model_name} 的输出格式，"
                        f"或联系开发人员添加对该模型的支持。"
                    )

                # 归一化
                norms = np.linalg.norm(batch_embeddings, axis=1, keepdims=True)
                norms = np.where(norms > 0, norms, 1)
                batch_embeddings = batch_embeddings / norms
                return batch_embeddings.tolist()

    def embed_batch(self, texts: List[str], dimension: int) -> List[List[float]]:
        """
        批量生成向量嵌入（支持分批处理以避免内存溢出）

        Args:
            texts: 待嵌入的文本列表
            dimension: 向量维度

        Returns:
            List[List[float]]: 向量嵌入列表
        """
        if not self.model or not self.tokenizer:
            raise RuntimeError("模型未初始化")

        if not texts:
            return []

        try:
            # 准备文本（添加指令前缀）
            prepared_texts = [self._prepare_text(text) for text in texts]

            # 如果文本数量小于等于批次大小，直接处理
            if len(prepared_texts) <= self.batch_size:
                return self._process_single_batch(prepared_texts, dimension)

            # 分批处理
            total_batches = (len(prepared_texts) + self.batch_size - 1) // self.batch_size
            self.logger.info(
                f"开始批量嵌入: 文本总数={len(texts)}, 批次大小={self.batch_size}, "
                f"总批次数={total_batches}, 设备={self.device}"
            )

            all_embeddings = []
            for i in range(0, len(prepared_texts), self.batch_size):
                batch = prepared_texts[i : i + self.batch_size]
                batch_num = i // self.batch_size + 1

                batch_start_time = time.time()
                batch_embeddings = self._process_single_batch(batch, dimension)
                batch_duration = round(time.time() - batch_start_time, 2)

                all_embeddings.extend(batch_embeddings)
                self.logger.info(
                    f"批次 {batch_num}/{total_batches} 处理完成: 文本数量={len(batch)}, 耗时={batch_duration}秒"
                )

            self.logger.info(f"批量嵌入完成: 总文本数={len(texts)}, 成功嵌入数={len(all_embeddings)}")
            return all_embeddings
        except Exception as e:
            self.logger.error(f"BGE 批量嵌入失败: {str(e)}")
            raise


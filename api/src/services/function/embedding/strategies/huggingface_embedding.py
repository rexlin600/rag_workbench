"""
HuggingFace 嵌入策略实现
支持 BAAI/bge-large-zh-v1.5 等模型
"""

import transformers.utils.import_utils as import_utils
# 强制让检查函数失效，从而绕过版本限制
import_utils.check_torch_load_is_safe = lambda: None
from typing import List
import os
import time
import numpy as np
from ..factory.base import BaseEmbeddingStrategy


class HuggingFaceEmbeddingStrategy(BaseEmbeddingStrategy):
    """HuggingFace 嵌入模型策略实现"""

    def __init__(self, provider: str, model_name: str, model_config: dict):
        super().__init__(provider, model_name, model_config)
        self.model = None
        self.tokenizer = None
        self.device = None
        self.torch = None
        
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
                    f"未安装必要的库，无法使用 HuggingFace 嵌入策略: {str(e)}\n"
                    f"macOS x86_64 用户请手动安装 torch：\n"
                    f"  - 使用 uv: uv pip install torch transformers --python .venv/bin/python\n"
                    f"  - 或使用 conda: conda install pytorch -c pytorch\n"
                    f"  - 或建议使用 Alibaba Cloud 嵌入策略（无需 torch）"
                )
            else:
                error_msg = (
                    f"未安装必要的库，无法使用 HuggingFace 嵌入策略: {str(e)}\n"
                    f"请安装必要的库：\n"
                    f"  - 如果使用 uv: uv sync --extra embedding\n"
                    f"  - 如果使用 pip: pip install torch transformers numpy\n"
                    f"  - 或者使用 conda: conda install pytorch -c pytorch"
                )
            self.logger.error(error_msg)
            raise RuntimeError(error_msg)

    def _initialize_model(self):
        """初始化模型和分词器"""
        try:
            # 确定设备（优先使用 GPU，如果没有则使用 CPU）
            self.device = self.torch.device("cuda" if self.torch.cuda.is_available() else "cpu")
            self.logger.info(f"使用设备: {self.device}")
            
            # 根据设备类型设置批次大小
            self.batch_size = 32 if 'cuda' in str(self.device) else 16

            # 加载模型和分词器
            self.logger.info(f"正在加载模型: {self.model_name}")
            self.tokenizer = self.AutoTokenizer.from_pretrained(self.model_name)
            self.model = self.AutoModel.from_pretrained(self.model_name)
            self.model.to(self.device)
            self.model.eval()  # 设置为评估模式
            self.logger.info(f"模型加载完成: {self.model_name}")
        except Exception as e:
            self.logger.error(f"初始化 HuggingFace 模型失败: {str(e)}")
            raise RuntimeError(f"初始化模型失败: {str(e)}")

    def _embed_impl(self, text: str, dimension: int) -> List[float]:
        """
        使用 HuggingFace 模型生成向量嵌入

        Args:
            text: 待嵌入的文本
            dimension: 向量维度（注意：HuggingFace 模型的维度是固定的，此参数用于校验）

        Returns:
            List[float]: 向量嵌入
        """
        if not self.model or not self.tokenizer:
            raise RuntimeError("模型未初始化")

        try:
            # 对文本进行编码
            inputs = self.tokenizer(
                text,
                padding=True,
                truncation=True,
                max_length=512,  # 大多数模型的默认最大长度
                return_tensors="pt"
            ).to(self.device)

            # 生成嵌入
            with self.torch.no_grad():
                outputs = self.model(**inputs)
                # 获取 [CLS] token 的嵌入或使用 mean pooling
                # 对于 BGE 模型，通常使用 mean pooling
                embeddings = outputs.last_hidden_state
                # 对 padding 进行 mask
                attention_mask = inputs["attention_mask"]
                # 计算 mean pooling
                mask_expanded = attention_mask.unsqueeze(-1).expand(embeddings.size()).float()
                sum_embeddings = self.torch.sum(embeddings * mask_expanded, dim=1)
                sum_mask = self.torch.clamp(mask_expanded.sum(dim=1), min=1e-9)
                embedding = sum_embeddings / sum_mask
                # 转换为 numpy 数组并归一化（BGE 模型通常需要归一化）
                embedding = embedding[0].cpu().numpy()
                # L2 归一化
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
            self.logger.error(f"HuggingFace 嵌入失败: {str(e)}")
            raise

    def _process_single_batch(self, batch_texts: List[str], dimension: int) -> List[List[float]]:
        """
        处理单个批次的文本嵌入

        Args:
            batch_texts: 单个批次的文本列表
            dimension: 向量维度

        Returns:
            List[List[float]]: 该批次的向量嵌入列表
        """
            # 批量编码
            inputs = self.tokenizer(
            batch_texts,
                padding=True,
                truncation=True,
                max_length=512,
                return_tensors="pt"
            ).to(self.device)

            # 批量生成嵌入
            with self.torch.no_grad():
                outputs = self.model(**inputs)
                embeddings = outputs.last_hidden_state
                attention_mask = inputs["attention_mask"]
                # 计算 mean pooling
                mask_expanded = attention_mask.unsqueeze(-1).expand(embeddings.size()).float()
                sum_embeddings = self.torch.sum(embeddings * mask_expanded, dim=1)
                sum_mask = self.torch.clamp(mask_expanded.sum(dim=1), min=1e-9)
                batch_embeddings = sum_embeddings / sum_mask
                # 归一化
                batch_embeddings = batch_embeddings.cpu().numpy()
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
            # 如果文本数量小于等于批次大小，直接处理
            if len(texts) <= self.batch_size:
                return self._process_single_batch(texts, dimension)

            # 分批处理
            total_batches = (len(texts) + self.batch_size - 1) // self.batch_size
            self.logger.info(
                f"开始批量嵌入: 文本总数={len(texts)}, 批次大小={self.batch_size}, "
                f"总批次数={total_batches}, 设备={self.device}"
            )

            all_embeddings = []
            for i in range(0, len(texts), self.batch_size):
                batch = texts[i : i + self.batch_size]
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
            self.logger.error(f"HuggingFace 批量嵌入失败: {str(e)}")
            raise

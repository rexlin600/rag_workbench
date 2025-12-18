"""
文档加载服务 - 整合加载器和切分策略
"""

import json
import re
import uuid
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from app.core.config import LOAD_DIR

# TODO: 需要确认 get_db 函数的正确导入路径
from app.config import get_db  # 临时保留，需要确认正确的导入路径
from app.services.config.load_config_service import LoadConfigService
from app.services.config.chunk_config_service import ChunkConfigService
from app.services.function.loaders import LoaderFactory
from app.utils.logger import setup_logger


class LoadingService:
    """文档加载服务"""

    def __init__(self):
        self.load_dir = LOAD_DIR
        self.load_dir.mkdir(parents=True, exist_ok=True)
        self.logger = setup_logger(__name__)

    def _get_config_service(self, db: Optional[Session] = None) -> LoadConfigService:
        """
        获取配置服务实例

        Args:
            db: 数据库会话（可选），如果不提供则创建新会话

        Returns:
            LoadConfigService: 配置服务实例
        """
        if db is None:
            # 如果没有提供数据库会话，创建一个新的
            db_gen = get_db()
            db = next(db_gen)
            # 注意：这里不能关闭会话，因为返回的 LoadConfigService 可能还需要使用它
            # 调用者需要负责关闭会话
        return LoadConfigService(db)

    def load_document(
        self,
        file_path: str,
        loader_id: str,
        splitter_id: str,
        splitter_params: Optional[Dict[str, Any]] = None,
        loader_params: Optional[Dict[str, Any]] = None,
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """
        加载文档并应用切分策略

        Args:
            file_path: 文件路径
            loader_id: 加载器ID
            splitter_id: 切分策略ID
            splitter_params: 切分策略参数（可选）
            loader_params: 加载器参数（可选），会覆盖配置中的默认参数
            db: 数据库会话（可选）

        Returns:
            Dict[str, Any]: 加载结果，包含保存的文件路径和文档信息
        """
        self.logger.info(
            f"开始加载文档: file_path={file_path}, loader_id={loader_id}, splitter_id={splitter_id}"
        )

        # 记录开始时间
        start_time = time.time()

        # 1. 获取加载器配置（从数据库读取）
        try:
            config_service = self._get_config_service(db)
            loading_config = config_service.get_loading_config_from_db(
                include_disabled=False
            )
            loaders_config = loading_config.get("loaders", [])
            self.logger.debug(f"成功获取加载配置，共 {len(loaders_config)} 个加载器")
        except Exception as e:
            self.logger.error(f"获取加载配置失败: {str(e)}")
            raise ValueError(f"获取加载配置失败: {str(e)}")

        loader_config = next(
            (loader for loader in loaders_config if loader.get("id") == loader_id), None
        )

        if not loader_config:
            available_loaders = [loader.get("id") for loader in loaders_config]
            self.logger.warning(
                f"未找到加载器配置: loader_id={loader_id}, 可用加载器={available_loaders}"
            )
            raise ValueError(
                f"未找到加载器配置: {loader_id}，可用加载器: {available_loaders}"
            )

        # 2. 合并加载器参数（传入的参数覆盖默认配置）
        if loader_params:
            default_params = loader_config.get("params", {})
            # 深拷贝默认参数，避免修改原始配置
            merged_params = json.loads(json.dumps(default_params))
            # 合并参数（传入的参数优先）
            merged_params.update(loader_params)
            loader_config["params"] = merged_params
            self.logger.info(
                f"合并加载器参数: 默认参数={default_params}, "
                f"传入参数={loader_params}, 最终参数={merged_params}"
            )

        # 3. 创建加载器实例
        try:
            loader = LoaderFactory.create(loader_id, loader_config)
            self.logger.info(f"成功创建加载器实例: {loader.__class__.__name__}")
        except Exception as e:
            self.logger.error(f"创建加载器失败: loader_id={loader_id}, 错误={str(e)}")
            raise ValueError(f"创建加载器失败: {loader_id}, 错误: {str(e)}")

        # 4. 加载文档
        try:
            # 打印加载器配置参数
            final_loader_params = loader_config.get("params", {})
            try:
                params_json = json.dumps(
                    final_loader_params, ensure_ascii=False, indent=2
                )
                self.logger.info(
                    f"加载器配置参数 - loader_id={loader_id}, "
                    f"loader_params={params_json}"
                )
            except (TypeError, ValueError):
                self.logger.info(
                    f"加载器配置参数 - loader_id={loader_id}, "
                    f"loader_params={repr(final_loader_params)}"
                )

            documents = loader.load(file_path)
            self.logger.info(f"成功加载文档，共 {len(documents)} 个文档")
        except Exception as e:
            self.logger.error(f"加载文档失败: file_path={file_path}, 错误={str(e)}")
            raise ValueError(f"加载文档失败: {str(e)}")

        if not documents:
            self.logger.warning("加载器未返回任何文档")
            raise ValueError("加载器未返回任何文档")

        # 4. 调用加载器的切分方法
        try:
            self.logger.info(
                f"正在应用切分策略: splitter_id={splitter_id}, splitter_params={splitter_params}"
            )
            chunks = loader.split(
                documents,
                splitter_id,
                splitter_params or {},
                loading_config,
            )
            self.logger.info(f"成功应用切分策略，共生成 {len(chunks)} 个文档块")
        except Exception as e:
            self.logger.error(
                f"应用切分策略失败: splitter_id={splitter_id}, 错误={str(e)}"
            )
            raise ValueError(f"应用切分策略失败: {splitter_id}, 错误: {str(e)}")

        if not chunks:
            self.logger.warning("切分后未生成任何文档块")
            raise ValueError("切分后未生成任何文档块")

        # 5. 生成文件ID（UUID，去掉横线）和文件名
        file_id = str(uuid.uuid4()).replace("-", "")  # UUID去掉横线
        file_name = Path(file_path).stem
        # 移除文件名中的特殊字符，只保留字母、数字、下划线和连字符
        safe_file_name = re.sub(r"[^\w\-]", "_", file_name)
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        # 文件名格式：{文件名称}_{时间戳}.json（加载器和切分器信息已存储在元数据中）
        output_filename = f"{safe_file_name}_{timestamp}.json"
        output_path = self.load_dir / output_filename
        self.logger.debug(f"生成输出文件路径: {output_path}")

        # 6. 为每个chunk添加文件ID和切片序号（从0开始递增），并转换为字典格式
        chunks_dict = []
        # 判断文件类型是否支持页码（PDF、DOCX、PPT等）
        file_ext = Path(file_path).suffix.lower()
        supports_pagination = file_ext in [".pdf", ".docx", ".doc", ".pptx", ".ppt"]

        for idx, chunk in enumerate(chunks):
            chunk.metadata["file_id"] = file_id
            chunk.metadata["chunk_index"] = idx
            # chunk_id格式：文件ID（UUID无横线）_切片序号（0, 1, 2, 3...）
            chunk.metadata["chunk_id"] = f"{file_id}_{idx}"
            # 添加字符数统计
            chunk.metadata["word_count"] = len(chunk.content) if chunk.content else 0

            # 处理页码信息
            if supports_pagination:
                # 尝试从 metadata 中获取页码信息
                # LangChain 加载器可能使用不同的字段名：'page', 'page_number', 'pageNumber' 等
                page_number = None
                for page_key in ["page", "page_number", "pageNumber", "page_num"]:
                    if page_key in chunk.metadata:
                        page_number = chunk.metadata.get(page_key)
                        break

                if page_number is not None:
                    try:
                        # 确保 page_number 是整数（页码从1开始）
                        page_number = int(page_number)
                        if page_number < 1:
                            page_number = 1
                        chunk.metadata["page_number"] = page_number

                        # page_range 处理：优先使用已有的 page_range，否则使用 page_number
                        page_range = chunk.metadata.get("page_range")
                        if page_range is not None:
                            if (
                                isinstance(page_range, (list, tuple))
                                and len(page_range) == 2
                            ):
                                # 如果是范围，格式化为字符串，如 "1-3"
                                chunk.metadata["page_range"] = (
                                    f"{page_range[0]}-{page_range[1]}"
                                )
                            else:
                                try:
                                    page_range = int(page_range)
                                    chunk.metadata["page_range"] = page_range
                                except (ValueError, TypeError):
                                    chunk.metadata["page_range"] = page_number
                        else:
                            # 没有 page_range，使用 page_number
                            chunk.metadata["page_range"] = page_number
                    except (ValueError, TypeError):
                        # 如果无法转换为整数，默认为 1
                        chunk.metadata["page_number"] = 1
                        chunk.metadata["page_range"] = 1
                else:
                    # 没有页码信息，默认为 1
                    chunk.metadata["page_number"] = 1
                    chunk.metadata["page_range"] = 1
            else:
                # 不支持页码的文件类型，默认为 1
                chunk.metadata["page_number"] = 1
                chunk.metadata["page_range"] = 1

            chunks_dict.append(chunk.to_dict())
        self.logger.debug(f"完成文档块元数据处理，共 {len(chunks_dict)} 个块")

        # 7. 计算总耗时（从开始加载到保存JSON之前）
        end_time = time.time()
        load_duration = round(end_time - start_time, 2)  # 保留2位小数

        # 8. 构建保存的数据结构（符合主流格式）
        result_data = {
            "metadata": {
                "file_id": file_id,  # UUID格式的文件ID（无横线）
                "file_name": str(Path(file_path).name),  # 只保存文件名，不包含路径
                "loader_id": loader_id,
                "loader_name": loader_config.get("name", loader_id),
                "splitter_id": splitter_id,
                "splitter_params": splitter_params or {},
                "timestamp": datetime.now().isoformat(),
                "total_documents": len(documents),
                "total_chunks": len(chunks),
                "load_duration": load_duration,  # 加载时间（秒）
            },
            "chunks": chunks_dict,
        }

        # 9. 保存JSON文件
        try:
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(result_data, f, ensure_ascii=False, indent=2)
            file_size = output_path.stat().st_size
            self.logger.info(
                f"成功保存结果文件: {output_filename}, 大小={file_size} bytes, "
                f"file_id={file_id}, total_chunks={len(chunks)}, 耗时={load_duration:.2f}秒"
            )
        except Exception as e:
            self.logger.error(f"保存结果文件失败: {output_path}, 错误={str(e)}")
            raise ValueError(f"保存结果文件失败: {str(e)}")

        self.logger.info(
            f"文档加载完成: file_path={file_path}, file_id={file_id}, "
            f"total_documents={len(documents)}, total_chunks={len(chunks)}, "
            f"load_duration={load_duration:.2f}秒"
        )

        return {
            "success": True,
            "file_path": str(output_path),
            "filename": output_filename,
            "metadata": result_data["metadata"],
            "chunks": chunks_dict,
        }

    def get_file_type_loaders(
        self,
        file_type: Optional[str] = None,
        include_disabled: bool = False,
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """
        获取文件类型的可用加载器列表，包含每个加载器支持的切分策略信息

        从数据库读取配置，提取指定文件类型的加载器列表，并为每个加载器获取对应的切分策略详情

        Args:
            file_type: 文件类型（可选），如果提供则只返回该文件类型的加载器
            include_disabled: 是否包含禁用的加载器
            db: 数据库会话（可选）

        Returns:
            Dict[str, Any]: 包含加载器列表的字典
                {
                    "loaders": [
                        {
                            "file_type": "...",
                            "loader_id": "...",
                            "loader_name": "...",
                            "description": "...",
                            "class_path": "...",
                            "params": {...},
                            "enable": true/false,
                            "supported_splitters": ["strategy1", "strategy2"],
                            "chunk_strategy": [
                                {
                                    "id": "strategy_code",
                                    "display_name": "...",
                                    "description": "...",
                                    "category": "...",
                                    "parameters": [...],
                                    "enable": true/false
                                }
                            ]
                        }
                    ]
                }
        """
        try:
            config_service = self._get_config_service(db)

            # 获取所有加载器
            all_loaders = config_service.get_all_document_loaders(
                file_type_code=file_type if file_type else None,
                include_disabled=include_disabled,
            )

            # 收集所有需要的策略代码
            all_strategy_codes = set()
            for loader in all_loaders:
                strategy_codes = loader.get("supported_splitters") or []
                all_strategy_codes.update(strategy_codes)

            # 批量获取所有策略详情
            chunk_service = ChunkConfigService(db if db else next(get_db()))
            strategies_map = {}
            if all_strategy_codes:
                strategies_list = chunk_service.get_chunking_strategies_by_codes(
                    list(all_strategy_codes), include_disabled=include_disabled
                )
                for strategy in strategies_list:
                    strategies_map[strategy["strategy_code"]] = strategy

            # 构建结果
            result = []
            for loader in all_loaders:
                # 获取该加载器支持的切分策略详情
                strategy_codes = loader.get("supported_splitters") or []
                chunk_strategy = []
                for strategy_code in strategy_codes:
                    if strategy_code in strategies_map:
                        strategy = strategies_map[strategy_code]
                        chunk_strategy.append(
                            {
                                "id": strategy["strategy_code"],
                                "display_name": strategy["display_name"],
                                "description": strategy.get("description", ""),
                                "category": strategy.get("category", "general"),
                                "parameters": strategy.get("parameters", []),
                                "enable": strategy.get("is_enable", True),
                            }
                        )

                result.append(
                    {
                        "file_type": loader["file_type_code"],
                        "loader_id": loader["loader_code"],
                        "loader_name": loader["display_name"],
                        "description": loader.get("description", ""),
                        "class_path": loader["class_path"],
                        "params": config_service._extract_default_values_from_parameters(
                            loader.get("parameters")
                        )
                        or {},
                        "enable": loader["is_enable"],
                        "supported_splitters": strategy_codes,
                        "chunk_strategy": chunk_strategy,
                    }
                )

            # 按 loader_id 排序
            result.sort(key=lambda x: x["loader_id"])

            # 如果请求所有加载器（file_type 为 None），同时返回文件类型映射信息
            file_types_info = {}
            if file_type is None:
                # 获取所有文件类型信息（用于构建扩展名映射）
                file_types = config_service.get_all_file_types(include_disabled=True)
                for ft in file_types:
                    file_types_info[ft["type_code"]] = {
                        "display_name": ft["display_name"],
                        "extensions": ft["extensions"],
                    }

            response = {"loaders": result}
            if file_types_info:
                response["file_types"] = file_types_info

            return response
        except Exception as e:
            self.logger.error(f"获取文件类型加载器列表失败: {str(e)}")
            raise

"""
配置服务：读取和管理配置文件，支持启用/禁用配置
"""

import yaml
from pathlib import Path
from typing import Dict, Any, Optional, List
import copy

try:
    from ruamel.yaml import YAML as RuamelYAML

    RUAMEL_AVAILABLE = True
except ImportError:
    RUAMEL_AVAILABLE = False

# backend 目录（config_service.py 位于 backend/app/services/config_service.py）
BASE_DIR = Path(__file__).parent.parent.parent
CONFIG_DIR = BASE_DIR / "config"


class ConfigService:
    """配置服务类，提供配置查询和启用/禁用功能"""

    def __init__(self):
        self.config_dir = CONFIG_DIR

    def _load_yaml(
        self, filename: str, preserve_comments: bool = False
    ) -> Dict[str, Any]:
        """
        加载YAML配置文件

        Args:
            filename: 文件名
            preserve_comments: 是否保留注释（使用 ruamel.yaml）
        """
        file_path = self.config_dir / filename
        if not file_path.exists():
            return {}

        # 如果需要保留注释且 ruamel.yaml 可用
        if preserve_comments and RUAMEL_AVAILABLE:
            try:
                ruamel_yaml = RuamelYAML()
                with open(file_path, "r", encoding="utf-8") as f:
                    yaml_data = ruamel_yaml.load(f)

                # 转换为普通字典（用于兼容性）
                def convert_to_dict(obj):
                    if isinstance(obj, dict):
                        return {k: convert_to_dict(v) for k, v in obj.items()}
                    elif isinstance(obj, list):
                        return [convert_to_dict(item) for item in obj]
                    else:
                        return obj

                return convert_to_dict(yaml_data) if yaml_data else {}
            except Exception:
                # 如果失败，回退到标准方法
                pass

        # 标准方法（不保留注释）
        with open(file_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}

    def _save_yaml(
        self, filename: str, data: Dict[str, Any], preserve_comments: bool = False
    ) -> bool:
        """
        保存YAML配置文件

        Args:
            filename: 文件名
            data: 要保存的数据
            preserve_comments: 是否保留注释（需要 ruamel.yaml）
        """
        try:
            file_path = self.config_dir / filename

            # 如果需要保留注释且 ruamel.yaml 可用，使用 ruamel.yaml
            if preserve_comments and RUAMEL_AVAILABLE:
                ruamel_yaml = RuamelYAML()
                ruamel_yaml.preserve_quotes = True
                ruamel_yaml.width = 4096  # 避免长行被换行
                ruamel_yaml.indent(mapping=2, sequence=4, offset=2)

                # 读取现有文件以保留注释
                if file_path.exists():
                    with open(file_path, "r", encoding="utf-8") as f:
                        yaml_data = ruamel_yaml.load(f)
                    # 更新数据
                    if yaml_data:
                        yaml_data.update(data)
                    else:
                        yaml_data = data
                else:
                    yaml_data = data

                # 保存文件
                with open(file_path, "w", encoding="utf-8") as f:
                    ruamel_yaml.dump(yaml_data, f)
            else:
                # 使用标准 yaml 库（不保留注释）
                with open(file_path, "w", encoding="utf-8") as f:
                    yaml.dump(
                        data,
                        f,
                        allow_unicode=True,
                        default_flow_style=False,
                        sort_keys=False,
                    )
            return True
        except Exception as e:
            print(f"保存配置文件失败: {e}")
            return False

    def _filter_enabled(
        self, data: Dict[str, Any], filter_key: str = None
    ) -> Dict[str, Any]:
        """过滤已启用的配置项（索引模式不参与过滤）"""
        if not data:
            return data

        result = copy.deepcopy(data)

        if filter_key:
            items = result.get(filter_key, [])
            if isinstance(items, list):
                filtered_items = []
                for item in items:
                    # 如果 enable 为 False，跳过该项
                    if item.get("enable", True) is False:
                        continue
                    # 递归处理嵌套结构（如 document_types 中的 types）
                    if isinstance(item, dict):
                        filtered_item = {}
                        for k, v in item.items():
                            if isinstance(v, list):
                                # 处理嵌套列表（如 types, index_modes）
                                filtered_list = []
                                for sub_item in v:
                                    # 索引模式不参与过滤，直接保留
                                    if k == "index_modes":
                                        filtered_list.append(sub_item)
                                    elif (
                                        isinstance(sub_item, dict)
                                        and sub_item.get("enable", True) is False
                                    ):
                                        continue
                                    else:
                                        filtered_list.append(sub_item)
                                filtered_item[k] = filtered_list
                            else:
                                filtered_item[k] = v
                        filtered_items.append(filtered_item)
                    else:
                        filtered_items.append(item)
                result[filter_key] = filtered_items
        else:
            # 如果没有指定 key，递归处理所有列表
            for key, value in result.items():
                if isinstance(value, list):
                    filtered_items = []
                    for item in value:
                        if isinstance(item, dict) and item.get("enable", True) is False:
                            continue
                        # 递归处理嵌套结构
                        if isinstance(item, dict):
                            filtered_item = {}
                            for k, v in item.items():
                                if isinstance(v, list):
                                    filtered_list = []
                                    for sub_item in v:
                                        # 索引模式不参与过滤，直接保留
                                        if k == "index_modes":
                                            filtered_list.append(sub_item)
                                        elif (
                                            isinstance(sub_item, dict)
                                            and sub_item.get("enable", True) is False
                                        ):
                                            continue
                                        else:
                                            filtered_list.append(sub_item)
                                    filtered_item[k] = filtered_list
                                else:
                                    filtered_item[k] = v
                            filtered_items.append(filtered_item)
                        else:
                            filtered_items.append(item)
                    result[key] = filtered_items
                elif isinstance(value, dict):
                    result[key] = self._filter_enabled(value)

        return result

    # ==================== 查询方法 ====================

    def get_document_types(self, include_disabled: bool = False) -> Dict[str, Any]:
        """从 loading_config.yaml 中提取文档类型配置（v2.0格式：从 file_types 读取）"""
        data = self._load_yaml("loading_config.yaml")
        if not data:
            return {"document_types": []}

        file_types = data.get("file_types", [])
        categories = data.get("categories", [])
        loaders = data.get("loaders", [])

        # 创建分类映射
        category_map = {cat["id"]: cat for cat in categories}

        # 创建加载器映射（用于判断文件类型是否可用）
        enabled_loader_ids = set()
        if not include_disabled:
            enabled_loader_ids = {
                loader["id"]
                for loader in loaders
                if loader.get("enable", True) is not False
            }
        else:
            enabled_loader_ids = {loader["id"] for loader in loaders}

        # 按分类组织文件类型
        categories_dict = {}
        for file_type_config in file_types:
            if not include_disabled and not file_type_config.get("enable", True):
                continue

            # 检查是否有可用的加载器
            available_loaders = file_type_config.get("available_loaders", [])
            has_enabled_loader = any(
                loader_config.get("loader_id") in enabled_loader_ids
                for loader_config in available_loaders
            )

            if not include_disabled and not has_enabled_loader:
                continue

            category_id = file_type_config.get("category", "text")
            category_info = category_map.get(
                category_id,
                {
                    "id": category_id,
                    "display_name": category_id,
                    "description": "",
                },
            )
            category_name = category_info.get("display_name", category_id)

            if category_name not in categories_dict:
                categories_dict[category_name] = []

            categories_dict[category_name].append(
                {
                    "name": file_type_config.get("file_type"),
                    "display_name": file_type_config.get(
                        "display_name", file_type_config.get("file_type")
                    ),
                    "description": file_type_config.get("description", ""),
                    "extensions": file_type_config.get("extensions", []),
                    "enable": file_type_config.get("enable", True)
                    and has_enabled_loader,
                }
            )

        # 转换为原来的格式
        document_types = []
        for category_name, types in categories_dict.items():
            document_types.append(
                {
                    "category": category_name,
                    "types": sorted(types, key=lambda x: x["name"]),
                }
            )

        # 按分类名称排序
        document_types.sort(key=lambda x: x["category"])

        return {"document_types": document_types}

    def get_parsing_tools(
        self, file_type: Optional[str] = None, include_disabled: bool = False
    ) -> Dict[str, Any]:
        """获取文档解析工具配置"""
        data = self._load_yaml("parsing_config.yaml")
        if file_type:
            # 过滤指定文件类型的工具
            tools = data.get("parsing_tools", [])
            filtered = [t for t in tools if t.get("file_type") == file_type]
            data = {"parsing_tools": filtered}

        if not include_disabled:
            data = self._filter_enabled(data, "parsing_tools")
        return data

    def get_chunking_strategies(self, include_disabled: bool = False) -> Dict[str, Any]:
        """获取文档分片策略配置"""
        data = self._load_yaml("chunking_strategies.yaml")
        if not include_disabled:
            data = self._filter_enabled(data, "chunking_strategies")
        return data

    def get_embedding_models(
        self, provider: Optional[str] = None, include_disabled: bool = False
    ) -> Dict[str, Any]:
        """获取嵌入模型配置"""
        data = self._load_yaml("embedding_models.yaml")
        if provider:
            # 过滤指定提供商的模型
            models = data.get("embedding_models", [])
            filtered = [m for m in models if m.get("provider") == provider]
            data = {"embedding_models": filtered}

        if not include_disabled:
            data = self._filter_enabled(data, "embedding_models")
        return data

    def get_rerank_models(
        self, provider: Optional[str] = None, include_disabled: bool = False
    ) -> Dict[str, Any]:
        """获取重排序模型配置"""
        data = self._load_yaml("rerank_models.yaml")
        if provider:
            # 过滤指定提供商的模型
            models = data.get("rerank_models", [])
            filtered = [m for m in models if m.get("provider") == provider]
            data = {"rerank_models": filtered}

        if not include_disabled:
            data = self._filter_enabled(data, "rerank_models")
        return data

    def get_vector_databases(self, include_disabled: bool = False) -> Dict[str, Any]:
        """获取向量数据库配置"""
        data = self._load_yaml("vector_databases.yaml")
        if not include_disabled:
            data = self._filter_enabled(data, "vector_databases")
        return data

    def _extract_param_comments(
        self, file_path: Path, loader_id: str, file_type: str
    ) -> Dict[str, Any]:
        """
        从 YAML 文件中提取指定加载器参数的注释信息

        Args:
            file_path: YAML 文件路径
            loader_id: 加载器ID
            file_type: 文件类型

        Returns:
            Dict[str, Any]: 参数注释映射，格式如 {"param_key": "注释", "csv_args.delimiter": "注释"}
        """
        comments = {}
        if not file_path.exists():
            return comments

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                lines = f.readlines()

            # 查找对应的加载器配置
            in_target_file_type = False
            in_target_loader = False
            in_params = False
            params_base_indent = 0
            param_stack = []  # 用于跟踪嵌套参数路径

            for i, line in enumerate(lines):
                stripped = line.lstrip()
                if not stripped or stripped.startswith("#"):
                    continue

                current_indent = len(line) - len(stripped)

                # 检查是否进入目标文件类型
                if f"file_type: {file_type}" in line:
                    in_target_file_type = True
                    in_target_loader = False
                    in_params = False
                    param_stack = []
                    continue

                # 如果遇到新的 file_type，重置状态
                if (
                    in_target_file_type
                    and stripped.startswith("- file_type:")
                    and f"file_type: {file_type}" not in line
                ):
                    break

                if not in_target_file_type:
                    continue

                # 检查是否进入目标加载器
                if f"id: {loader_id}" in line:
                    in_target_loader = True
                    in_params = False
                    param_stack = []
                    continue

                # 如果遇到新的加载器（新的 id），重置
                if (
                    in_target_loader
                    and stripped.startswith("- id:")
                    and f"id: {loader_id}" not in line
                ):
                    in_target_loader = False
                    in_params = False
                    param_stack = []
                    continue

                if not in_target_loader:
                    continue

                # 检查是否进入 params 部分
                if "params:" in stripped:
                    in_params = True
                    params_base_indent = current_indent
                    param_stack = []
                    # 检查这一行是否有注释
                    if "#" in line:
                        comment_part = line.split("#", 1)[1].strip()
                        if comment_part:
                            comments["__root__"] = comment_part
                    continue

                # 如果不在 params 中，跳过
                if not in_params:
                    continue

                # 如果缩进小于或等于 params 基础缩进，且不是注释，说明离开了 params
                if current_indent <= params_base_indent and ":" in stripped:
                    # 检查是否是其他字段（如 splitters）
                    if any(
                        keyword in stripped
                        for keyword in [
                            "splitters:",
                            "enable:",
                            "display_name:",
                            "description:",
                            "class_path:",
                            "id:",
                        ]
                    ):
                        in_params = False
                        param_stack = []
                        continue

                # 跳过纯注释行
                if stripped.startswith("#"):
                    continue

                # 解析参数行和注释
                if ":" in stripped:
                    # 提取参数名
                    param_key = stripped.split(":", 1)[0].strip()
                    param_value_part = (
                        stripped.split(":", 1)[1].strip() if ":" in stripped else ""
                    )

                    # 更新参数栈（根据缩进）
                    # 计算当前层级（相对于 params_base_indent）
                    relative_indent = current_indent - params_base_indent
                    current_level = relative_indent // 2  # 假设每级缩进2个空格

                    # 调整参数栈到当前层级
                    while len(param_stack) > current_level:
                        param_stack.pop()

                    # 检查是否有行内注释
                    if "#" in param_value_part:
                        comment_part = param_value_part.split("#", 1)[1].strip()
                        if comment_part:
                            # 构建完整路径
                            if param_stack:
                                full_path = ".".join(param_stack + [param_key])
                            else:
                                full_path = param_key
                            comments[full_path] = comment_part

                    # 检查下一行是否是嵌套对象（缩进增加）
                    if i + 1 < len(lines):
                        next_line = lines[i + 1]
                        next_stripped = next_line.lstrip()
                        if (
                            next_stripped
                            and not next_stripped.startswith("#")
                            and ":" in next_stripped
                        ):
                            next_indent = len(next_line) - len(next_stripped)
                            # 如果下一行缩进更大，说明这是嵌套对象
                            if next_indent > current_indent:
                                param_stack.append(param_key)
        except Exception as e:
            # 如果提取失败，返回空字典
            pass

        return comments

    def _extract_splitter_param_comments(
        self, file_path: Path, splitter_id: str
    ) -> Dict[str, Any]:
        """
        从 YAML 文件中提取指定切分器参数的注释信息

        Args:
            file_path: YAML 文件路径
            splitter_id: 切分器ID

        Returns:
            Dict[str, Any]: 参数注释映射，格式如 {"param_key": "注释", "nested.param": "注释"}
        """
        comments = {}
        if not file_path.exists():
            return comments

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                lines = f.readlines()

            # 查找对应的切分器配置
            in_target_splitter = False
            in_template_params = False
            params_base_indent = 0
            param_stack = []  # 用于跟踪嵌套参数路径

            for i, line in enumerate(lines):
                stripped = line.lstrip()
                if not stripped or stripped.startswith("#"):
                    continue

                current_indent = len(line) - len(stripped)

                # 检查是否进入目标切分器
                if f"id: {splitter_id}" in line:
                    in_target_splitter = True
                    in_template_params = False
                    param_stack = []
                    continue

                # 如果遇到新的切分器（新的 id），重置
                if (
                    in_target_splitter
                    and stripped.startswith("- id:")
                    and f"id: {splitter_id}" not in line
                ):
                    break

                if not in_target_splitter:
                    continue

                # 检查是否进入 template_params 部分
                if "template_params:" in stripped:
                    in_template_params = True
                    params_base_indent = current_indent
                    param_stack = []
                    # 检查这一行是否有注释
                    if "#" in line:
                        comment_part = line.split("#", 1)[1].strip()
                        if comment_part:
                            comments["__root__"] = comment_part
                    continue

                # 如果不在 template_params 中，跳过
                if not in_template_params:
                    continue

                # 如果缩进小于或等于 template_params 基础缩进，且不是注释，说明离开了 template_params
                if current_indent <= params_base_indent and ":" in stripped:
                    # 检查是否是其他字段
                    if any(
                        keyword in stripped
                        for keyword in [
                            "id:",
                            "display_name:",
                            "description:",
                            "class_path:",
                            "enable:",
                        ]
                    ):
                        in_template_params = False
                        param_stack = []
                        continue

                # 跳过纯注释行
                if stripped.startswith("#"):
                    continue

                # 解析参数行和注释
                if ":" in stripped:
                    # 提取参数名
                    param_key = stripped.split(":", 1)[0].strip()
                    param_value_part = (
                        stripped.split(":", 1)[1].strip() if ":" in stripped else ""
                    )

                    # 更新参数栈（根据缩进）
                    # 计算当前层级（相对于 params_base_indent）
                    relative_indent = current_indent - params_base_indent
                    current_level = relative_indent // 2  # 假设每级缩进2个空格

                    # 调整参数栈到当前层级
                    while len(param_stack) > current_level:
                        param_stack.pop()

                    # 检查是否有行内注释
                    if "#" in param_value_part:
                        comment_part = param_value_part.split("#", 1)[1].strip()
                        if comment_part:
                            # 构建完整路径
                            if param_stack:
                                full_path = ".".join(param_stack + [param_key])
                            else:
                                full_path = param_key
                            comments[full_path] = comment_part

                    # 检查下一行是否是嵌套对象（缩进增加）
                    if i + 1 < len(lines):
                        next_line = lines[i + 1]
                        next_stripped = next_line.lstrip()
                        if (
                            next_stripped
                            and not next_stripped.startswith("#")
                            and ":" in next_stripped
                        ):
                            next_indent = len(next_line) - len(next_stripped)
                            # 如果下一行缩进更大，说明这是嵌套对象
                            if next_indent > current_indent:
                                param_stack.append(param_key)
        except Exception as e:
            # 如果提取失败，返回空字典
            pass

        return comments

    def get_loading_config(self, include_disabled: bool = False) -> Dict[str, Any]:
        """获取文档加载配置（新格式：document_loaders, text_splitters），包含注释信息"""
        file_path = self.config_dir / "loading_config.yaml"
        if not file_path.exists():
            return {}

        # 使用标准方法加载数据
        yaml_data = self._load_yaml("loading_config.yaml")
        if not yaml_data:
            return {}

        result = {}

        # 新格式：document_loaders 按文件类型分组
        document_loaders = yaml_data.get("document_loaders", [])

        # 从独立的 text_splitter_config.yaml 加载切分器模板
        text_splitter_data = self._load_yaml("text_splitter_config.yaml")
        text_splitters = text_splitter_data.get("text_splitters", [])

        # 提取所有加载器（扁平化），并附加注释信息
        all_loaders = []
        for file_type_config in document_loaders:
            file_type = file_type_config.get("file_type")
            loaders = file_type_config.get("loaders", [])
            for loader in loaders:
                loader_id = loader.get("id")

                # 提取该加载器参数的注释
                loader_comments = self._extract_param_comments(
                    file_path, loader_id, file_type
                )

                loader_with_file_type = {
                    **loader,
                    "file_type": file_type,
                    "file_type_display_name": file_type_config.get(
                        "display_name", file_type
                    ),
                    "extensions": file_type_config.get("extensions", []),
                    "param_comments": loader_comments,  # 添加参数注释
                }
                all_loaders.append(loader_with_file_type)

        # 过滤已禁用的加载器
        if not include_disabled:
            all_loaders = [
                loader
                for loader in all_loaders
                if loader.get("enable", True) is not False
            ]

        result["loaders"] = all_loaders

        # 为 document_loaders 中的每个加载器添加注释信息
        enhanced_document_loaders = []
        for file_type_config in document_loaders:
            enhanced_config = {**file_type_config}
            enhanced_loaders = []
            loaders = file_type_config.get("loaders", [])

            for loader in loaders:
                loader_id = loader.get("id")
                file_type = file_type_config.get("file_type")

                # 提取该加载器参数的注释
                loader_comments = self._extract_param_comments(
                    file_path, loader_id, file_type
                )

                enhanced_loader = {
                    **loader,
                    "param_comments": loader_comments,
                }
                enhanced_loaders.append(enhanced_loader)

            enhanced_config["loaders"] = enhanced_loaders
            enhanced_document_loaders.append(enhanced_config)

        result["document_loaders"] = enhanced_document_loaders

        # 处理 text_splitters（切片器模板），并提取参数注释
        if text_splitters:
            splitter_file_path = self.config_dir / "text_splitter_config.yaml"
            enhanced_splitters = []

            for splitter in text_splitters:
                if not include_disabled and splitter.get("enable", True) is False:
                    continue

                splitter_id = splitter.get("id")
                # 提取切分器参数的注释
                splitter_comments = self._extract_splitter_param_comments(
                    splitter_file_path, splitter_id
                )

                enhanced_splitter = {
                    **splitter,
                    "param_comments": splitter_comments,
                }
                enhanced_splitters.append(enhanced_splitter)

            result["text_splitters"] = enhanced_splitters
            result["splitters"] = enhanced_splitters  # 兼容性别名
            result["chunking_strategies"] = enhanced_splitters  # 兼容性别名

        return result

    def get_file_type_loaders(
        self, file_type: Optional[str] = None, include_disabled: bool = False
    ) -> Dict[str, Any]:
        """获取文件类型的可用加载器列表（新格式：从 document_loaders 中提取）"""
        data = self._load_yaml("loading_config.yaml")
        if not data:
            return {"loaders": []}

        document_loaders = data.get("document_loaders", [])
        result = []

        for file_type_config in document_loaders:
            config_file_type = file_type_config.get("file_type")
            if file_type and config_file_type != file_type:
                continue

            loaders = file_type_config.get("loaders", [])
            for loader in loaders:
                if not include_disabled and loader.get("enable", True) is False:
                    continue

                result.append(
                    {
                        "file_type": config_file_type,
                        "loader_id": loader.get("id"),
                        "loader_name": loader.get("display_name", loader.get("id")),
                        "description": loader.get("description", ""),
                        "class_path": loader.get("class_path", ""),
                        "params": loader.get("params", {}),
                        "customizable_params": loader.get("customizable_params", []),
                        "enable": loader.get("enable", True),
                    }
                )

        # 按 loader_id 排序
        result.sort(key=lambda x: x["loader_id"])

        return {"loaders": result}

    def get_file_type_splitters(
        self,
        file_type: Optional[str] = None,
        loader_id: Optional[str] = None,
        include_disabled: bool = False,
    ) -> Dict[str, Any]:
        """获取文件类型或加载器的可用切分器列表（新格式：从 loader 级别读取 splitters）"""
        data = self._load_yaml("loading_config.yaml")
        if not data:
            return {"splitters": []}

        document_loaders = data.get("document_loaders", [])

        # 从独立的 text_splitter_config.yaml 加载切分器模板
        text_splitter_data = self._load_yaml("text_splitter_config.yaml")
        text_splitters = text_splitter_data.get("text_splitters", [])

        # 创建切分器模板映射
        splitter_template_map = {
            splitter["id"]: splitter for splitter in text_splitters
        }

        result = []
        seen_splitters = set()  # 用于去重（当不指定 loader_id 时）

        for file_type_config in document_loaders:
            config_file_type = file_type_config.get("file_type")
            if file_type and config_file_type != file_type:
                continue

            loaders = file_type_config.get("loaders", [])

            # 如果指定了 loader_id，只处理该 loader
            if loader_id:
                loaders = [l for l in loaders if l.get("id") == loader_id]
                if not loaders:
                    continue

            # 从每个 loader 中提取 splitters
            for loader in loaders:
                loader_config_id = loader.get("id")

                # 检查 loader 是否启用
                if not include_disabled and loader.get("enable", True) is False:
                    continue

                splitters = loader.get("splitters", [])
                for splitter_config in splitters:
                    splitter_id = splitter_config.get("id")
                    if not splitter_id:
                        continue

                    # 去重：如果未指定 loader_id，同一个文件类型下的多个 loader 可能有相同的切分器
                    splitter_key = (config_file_type, splitter_id)
                    if not loader_id and splitter_key in seen_splitters:
                        continue
                    seen_splitters.add(splitter_key)

                    # 获取切分器模板信息
                    splitter_template = splitter_template_map.get(splitter_id, {})

                    # 使用模板参数（所有参数都使用 text_splitter_config.yaml 中的 template_params）
                    template_params = splitter_template.get("template_params", {})
                    merged_params = template_params.copy()

                    if not include_disabled:
                        # 检查模板是否启用
                        if splitter_template.get("enable", True) is False:
                            continue

                    result.append(
                        {
                            "file_type": config_file_type,
                            "loader_id": loader_config_id,  # 添加 loader_id 信息
                            "splitter_id": splitter_id,
                            "splitter_name": splitter_template.get(
                                "display_name", splitter_id
                            ),
                            "description": splitter_template.get("description", ""),
                            "class_path": splitter_template.get("class_path", ""),
                            "params": merged_params,
                            "template_params": template_params,
                            "enable": splitter_template.get("enable", True),
                        }
                    )

        # 按 splitter_id 排序
        result.sort(key=lambda x: x["splitter_id"])

        return {"splitters": result}

    # ==================== 启用/禁用方法 ====================

    def _update_config_item(
        self,
        filename: str,
        config_key: str,
        item_identifier: Dict[str, Any],
        enable: bool,
    ) -> Dict[str, Any]:
        """
        更新配置项的启用状态

        Args:
            filename: 配置文件名
            config_key: 配置的根键（如 "document_types", "parsing_tools"）
            item_identifier: 用于定位配置项的标识符字典，如 {"name": "txt"} 或 {"file_type": "pdf", "name": "pymupdf"}
            enable: True 启用，False 禁用

        Returns:
            更新后的配置数据
        """
        data = self._load_yaml(filename)
        if not data:
            raise ValueError(f"配置文件 {filename} 不存在或为空")

        items = data.get(config_key, [])
        if not isinstance(items, list):
            raise ValueError(f"配置项 {config_key} 不是列表类型")

        # 查找并更新匹配的配置项
        updated = False

        # 特殊处理 document_types 的嵌套结构
        if config_key == "document_types" and "category" in item_identifier:
            category_name = item_identifier.get("category")
            type_name = item_identifier.get("name")
            for category in items:
                if category.get("category") == category_name:
                    types = category.get("types", [])
                    for doc_type in types:
                        if doc_type.get("name") == type_name:
                            doc_type["enable"] = enable
                            updated = True
                            break
                    if updated:
                        break
        # 特殊处理 parsing_tools 的嵌套结构
        elif (
            config_key == "parsing_tools"
            and "file_type" in item_identifier
            and "name" in item_identifier
        ):
            file_type = item_identifier.get("file_type")
            tool_name = item_identifier.get("name")
            for file_type_config in items:
                if file_type_config.get("file_type") == file_type:
                    tools = file_type_config.get("tools", [])
                    for tool in tools:
                        if tool.get("name") == tool_name:
                            tool["enable"] = enable
                            updated = True
                            break
                    if updated:
                        break
        # 特殊处理 embedding_models 的嵌套结构
        elif (
            config_key == "embedding_models"
            and "provider" in item_identifier
            and "name" in item_identifier
        ):
            provider = item_identifier.get("provider")
            model_name = item_identifier.get("name")
            for provider_config in items:
                if provider_config.get("provider") == provider:
                    models = provider_config.get("models", [])
                    for model in models:
                        if model.get("name") == model_name:
                            model["enable"] = enable
                            updated = True
                            break
                    if updated:
                        break
        # 特殊处理 rerank_models 的嵌套结构
        elif (
            config_key == "rerank_models"
            and "provider" in item_identifier
            and "name" in item_identifier
        ):
            provider = item_identifier.get("provider")
            model_name = item_identifier.get("name")
            for provider_config in items:
                if provider_config.get("provider") == provider:
                    models = provider_config.get("models", [])
                    for model in models:
                        if model.get("name") == model_name:
                            model["enable"] = enable
                            updated = True
                            break
                    if updated:
                        break
        else:
            # 处理其他配置（chunking_strategies, vector_databases 等）
            for item in items:
                # 检查是否匹配标识符
                match = all(item.get(k) == v for k, v in item_identifier.items())
                if match:
                    item["enable"] = enable
                    updated = True
                    break

        if not updated:
            raise ValueError(f"未找到匹配的配置项: {item_identifier}")

        # 保存到文件
        if self._save_yaml(filename, data):
            return data
        else:
            raise RuntimeError(f"保存配置文件 {filename} 失败")

    def enable_document_type(self, category: str, type_name: str) -> Dict[str, Any]:
        """
        启用文档类型（已废弃）
        文档类型现在由加载器决定，此方法不再有效
        保留此方法以保持 API 兼容性，但不会执行任何操作
        """
        # 文档类型现在由加载器决定，无法单独启用/禁用
        # 返回当前的文档类型列表
        return self.get_document_types(include_disabled=True)

    def disable_document_type(self, category: str, type_name: str) -> Dict[str, Any]:
        """
        禁用文档类型（已废弃）
        文档类型现在由加载器决定，此方法不再有效
        保留此方法以保持 API 兼容性，但不会执行任何操作
        """
        # 文档类型现在由加载器决定，无法单独启用/禁用
        # 返回当前的文档类型列表
        return self.get_document_types(include_disabled=True)

    def enable_parsing_tool(self, file_type: str, tool_name: str) -> Dict[str, Any]:
        """启用解析工具"""
        return self._update_config_item(
            "parsing_config.yaml",
            "parsing_tools",
            {"file_type": file_type, "name": tool_name},
            True,
        )

    def disable_parsing_tool(self, file_type: str, tool_name: str) -> Dict[str, Any]:
        """禁用解析工具"""
        return self._update_config_item(
            "parsing_config.yaml",
            "parsing_tools",
            {"file_type": file_type, "name": tool_name},
            False,
        )

    def enable_chunking_strategy(self, strategy_name: str) -> Dict[str, Any]:
        """
        启用分片策略

        支持通过 id 或 name 字段查找策略（向后兼容）
        优先使用 id 字段，如果找不到则使用 name 字段
        """
        data = self._load_yaml("chunking_strategies.yaml")
        if not data:
            raise ValueError("配置文件 chunking_strategies.yaml 不存在或为空")

        strategies = data.get("chunking_strategies", [])
        if not isinstance(strategies, list):
            raise ValueError("配置项 chunking_strategies 不是列表类型")

        # 先尝试通过 id 查找，如果找不到则通过 name 查找（向后兼容）
        identifier = None
        for strategy in strategies:
            if (
                strategy.get("id") == strategy_name
                or strategy.get("name") == strategy_name
            ):
                # 如果策略有 id 字段，使用 id；否则使用 name（向后兼容）
                if "id" in strategy:
                    identifier = {"id": strategy_name}
                else:
                    identifier = {"name": strategy_name}
                break

        if identifier is None:
            raise ValueError(f"未找到匹配的分片策略: {strategy_name}")

        return self._update_config_item(
            "chunking_strategies.yaml",
            "chunking_strategies",
            identifier,
            True,
        )

    def disable_chunking_strategy(self, strategy_name: str) -> Dict[str, Any]:
        """
        禁用分片策略

        支持通过 id 或 name 字段查找策略（向后兼容）
        优先使用 id 字段，如果找不到则使用 name 字段
        """
        data = self._load_yaml("chunking_strategies.yaml")
        if not data:
            raise ValueError("配置文件 chunking_strategies.yaml 不存在或为空")

        strategies = data.get("chunking_strategies", [])
        if not isinstance(strategies, list):
            raise ValueError("配置项 chunking_strategies 不是列表类型")

        # 先尝试通过 id 查找，如果找不到则通过 name 查找（向后兼容）
        identifier = None
        for strategy in strategies:
            if (
                strategy.get("id") == strategy_name
                or strategy.get("name") == strategy_name
            ):
                # 如果策略有 id 字段，使用 id；否则使用 name（向后兼容）
                if "id" in strategy:
                    identifier = {"id": strategy_name}
                else:
                    identifier = {"name": strategy_name}
                break

        if identifier is None:
            raise ValueError(f"未找到匹配的分片策略: {strategy_name}")

        return self._update_config_item(
            "chunking_strategies.yaml",
            "chunking_strategies",
            identifier,
            False,
        )

    def enable_embedding_model(self, provider: str, model_name: str) -> Dict[str, Any]:
        """启用嵌入模型"""
        return self._update_config_item(
            "embedding_models.yaml",
            "embedding_models",
            {"provider": provider, "name": model_name},
            True,
        )

    def disable_embedding_model(self, provider: str, model_name: str) -> Dict[str, Any]:
        """禁用嵌入模型"""
        return self._update_config_item(
            "embedding_models.yaml",
            "embedding_models",
            {"provider": provider, "name": model_name},
            False,
        )

    def enable_rerank_model(self, provider: str, model_name: str) -> Dict[str, Any]:
        """启用重排序模型"""
        return self._update_config_item(
            "rerank_models.yaml",
            "rerank_models",
            {"provider": provider, "name": model_name},
            True,
        )

    def disable_rerank_model(self, provider: str, model_name: str) -> Dict[str, Any]:
        """禁用重排序模型"""
        return self._update_config_item(
            "rerank_models.yaml",
            "rerank_models",
            {"provider": provider, "name": model_name},
            False,
        )

    def enable_vector_database(self, db_name: str) -> Dict[str, Any]:
        """启用向量数据库"""
        return self._update_config_item(
            "vector_databases.yaml",
            "vector_databases",
            {"name": db_name},
            True,
        )

    def disable_vector_database(self, db_name: str) -> Dict[str, Any]:
        """禁用向量数据库"""
        return self._update_config_item(
            "vector_databases.yaml",
            "vector_databases",
            {"name": db_name},
            False,
        )

    def enable_loader(
        self, loader_name: str, file_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """启用加载器（新格式：从 document_loaders 中查找）"""
        return self._update_loading_config_loader(loader_name, True, file_type)

    def disable_loader(
        self, loader_name: str, file_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """禁用加载器（新格式：从 document_loaders 中查找）"""
        return self._update_loading_config_loader(loader_name, False, file_type)

    def _update_loading_config_loader(
        self, loader_name: str, enable: bool, file_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """更新加载器配置项的启用状态（新格式：从 document_loaders 中查找）"""
        data = self._load_yaml("loading_config.yaml")
        if not data:
            raise ValueError("配置文件 loading_config.yaml 不存在或为空")

        document_loaders = data.get("document_loaders", [])
        if not isinstance(document_loaders, list):
            raise ValueError("配置项 document_loaders 不是列表类型")

        # 查找并更新匹配的加载器
        updated = False
        for file_type_config in document_loaders:
            # 如果指定了 file_type，只处理匹配的文件类型
            if file_type and file_type_config.get("file_type") != file_type:
                continue

            loaders = file_type_config.get("loaders", [])
            for loader_config in loaders:
                if loader_config.get("id") == loader_name:
                    loader_config["enable"] = enable
                    updated = True
                    # 如果指定了 file_type，找到后立即退出
                    if file_type:
                        break

            if updated and file_type:
                break

        if not updated:
            raise ValueError(
                f"未找到匹配的加载器: loader_name={loader_name}, file_type={file_type}"
            )

        # 保存到文件
        if self._save_yaml("loading_config.yaml", data):
            return data
        else:
            raise RuntimeError("保存配置文件 loading_config.yaml 失败")

    def update_loader_params(
        self,
        loader_name: str,
        loader_params: Dict[str, Any],
        file_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        更新加载器参数（新格式：更新 document_loaders 中的 params）
        使用 ruamel.yaml 保留注释和其他内容，只更新参数部分
        """
        file_path = self.config_dir / "loading_config.yaml"
        if not file_path.exists():
            raise ValueError("配置文件 loading_config.yaml 不存在")

        # 如果 ruamel.yaml 可用，使用它来保留注释
        if RUAMEL_AVAILABLE:
            try:
                ruamel_yaml = RuamelYAML()
                ruamel_yaml.preserve_quotes = True
                ruamel_yaml.width = 4096  # 避免长行被换行
                ruamel_yaml.indent(mapping=2, sequence=4, offset=2)
                # 确保保留注释和格式
                ruamel_yaml.default_flow_style = False
                # 使用 round-trip 模式以保留所有格式和注释
                ruamel_yaml.allow_unicode = True

                # 读取文件（保留注释）
                with open(file_path, "r", encoding="utf-8") as f:
                    yaml_data = ruamel_yaml.load(f)

                if not yaml_data:
                    raise ValueError("配置文件 loading_config.yaml 为空")

                document_loaders = yaml_data.get("document_loaders", [])

                # 查找并更新 loader
                updated = False
                for file_type_config in document_loaders:
                    # 如果指定了 file_type，只处理匹配的文件类型
                    if file_type and file_type_config.get("file_type") != file_type:
                        continue

                    loaders = file_type_config.get("loaders", [])
                    for loader in loaders:
                        if loader.get("id") == loader_name:
                            # 获取现有的 params（可能是 CommentedMap，保留注释）
                            existing_params = loader.get("params")

                            # 如果 params 不存在，创建一个新的 CommentedMap
                            if existing_params is None:
                                from ruamel.yaml.comments import CommentedMap

                                existing_params = CommentedMap()
                                loader["params"] = existing_params
                            elif not isinstance(existing_params, dict):
                                # 如果 params 不是字典，创建新的 CommentedMap
                                from ruamel.yaml.comments import CommentedMap

                                existing_params = CommentedMap()
                                loader["params"] = existing_params
                            elif not hasattr(
                                existing_params, "ca"
                            ):  # CommentedMap 有 ca 属性（注释）
                                # 如果是普通字典，转换为 CommentedMap
                                from ruamel.yaml.comments import CommentedMap

                                old_value = dict(existing_params)
                                new_params = CommentedMap()
                                new_params.update(old_value)
                                existing_params = new_params
                                loader["params"] = existing_params

                            # 更新 params 中的每个键值对，保留原有结构和注释
                            # 对于嵌套字典（如 csv_args），需要递归处理
                            def update_nested_dict(target, source):
                                """递归更新嵌套字典，保留原有结构"""
                                from ruamel.yaml.comments import CommentedMap

                                for key, value in source.items():
                                    if isinstance(value, dict):
                                        # 如果是嵌套字典
                                        if key not in target:
                                            # 如果键不存在，创建新的 CommentedMap
                                            target[key] = CommentedMap()
                                        elif not isinstance(target[key], dict):
                                            # 如果目标不是字典，创建新的 CommentedMap
                                            target[key] = CommentedMap()
                                        elif not hasattr(
                                            target[key], "ca"
                                        ):  # 检查是否是 CommentedMap
                                            # 如果目标是普通字典，转换为 CommentedMap 以保留注释能力
                                            old_value = dict(target[key])
                                            new_dict = CommentedMap()
                                            new_dict.update(old_value)
                                            target[key] = new_dict

                                        # 递归更新嵌套字典
                                        update_nested_dict(target[key], value)
                                    else:
                                        # 直接更新值（保留原有键的注释）
                                        target[key] = value

                                # 删除源字典中不存在的键（但要小心，可能影响注释）
                                # 为了安全，我们只删除明确不在新参数中的键
                                keys_to_remove = []
                                for key in list(target.keys()):
                                    if key not in source:
                                        keys_to_remove.append(key)
                                for key in keys_to_remove:
                                    del target[key]

                            update_nested_dict(existing_params, loader_params)
                            updated = True
                            # 如果指定了 file_type，找到后立即退出
                            if file_type:
                                break

                    if updated and file_type:
                        break

                if not updated:
                    raise ValueError(
                        f"未找到匹配的加载器: loader_name={loader_name}, file_type={file_type}"
                    )

                # 保存文件（保留注释）
                # ruamel.yaml 会自动保留注释和格式
                with open(file_path, "w", encoding="utf-8") as f:
                    ruamel_yaml.dump(yaml_data, f)

                # 返回标准格式的数据（用于API响应）
                # ruamel.yaml 的 CommentedMap 可以像字典一样使用，但为了兼容性，转换为普通字典
                def convert_to_dict(obj):
                    """递归转换 ruamel.yaml 对象为普通字典"""
                    if isinstance(obj, dict):
                        return {k: convert_to_dict(v) for k, v in obj.items()}
                    elif isinstance(obj, list):
                        return [convert_to_dict(item) for item in obj]
                    else:
                        return obj

                return convert_to_dict(yaml_data)

            except Exception as e:
                # 如果 ruamel.yaml 处理失败，回退到标准方法
                print(f"使用 ruamel.yaml 保存失败，回退到标准方法: {e}")

        # 回退到标准方法（不保留注释）
        data = self._load_yaml("loading_config.yaml")
        if not data:
            raise ValueError("配置文件 loading_config.yaml 不存在或为空")

        document_loaders = data.get("document_loaders", [])

        # 查找并更新 loader
        updated = False
        for file_type_config in document_loaders:
            # 如果指定了 file_type，只处理匹配的文件类型
            if file_type and file_type_config.get("file_type") != file_type:
                continue

            loaders = file_type_config.get("loaders", [])
            for loader in loaders:
                if loader.get("id") == loader_name:
                    loader["params"] = copy.deepcopy(loader_params)
                    updated = True
                    # 如果指定了 file_type，找到后立即退出
                    if file_type:
                        break

            if updated and file_type:
                break

        if not updated:
            raise ValueError(
                f"未找到匹配的加载器: loader_name={loader_name}, file_type={file_type}"
            )

        # 保存到文件
        if self._save_yaml("loading_config.yaml", data):
            return data
        else:
            raise RuntimeError("保存配置文件 loading_config.yaml 失败")

    def update_splitter_params(
        self,
        splitter_id: str,
        splitter_params: Dict[str, Any],
        file_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        """更新切分器参数（新格式：更新 document_loaders 中特定文件类型的 splitters params）"""
        data = self._load_yaml("loading_config.yaml")
        if not data:
            raise ValueError("配置文件 loading_config.yaml 不存在或为空")

        document_loaders = data.get("document_loaders", [])

        # 查找并更新切分器参数
        updated = False
        for file_type_config in document_loaders:
            # 如果指定了 file_type，只处理匹配的文件类型
            if file_type and file_type_config.get("file_type") != file_type:
                continue

            splitters = file_type_config.get("splitters", [])
            for splitter in splitters:
                if splitter.get("id") == splitter_id:
                    splitter["params"] = copy.deepcopy(splitter_params)
                    updated = True
                    # 如果指定了 file_type，找到后立即退出
                    if file_type:
                        break

            if updated and file_type:
                break

        if not updated:
            raise ValueError(
                f"未找到匹配的切分器: splitter_id={splitter_id}, file_type={file_type}"
            )

        # 保存到文件
        if self._save_yaml("loading_config.yaml", data):
            return data
        else:
            raise RuntimeError("保存配置文件 loading_config.yaml 失败")

    def update_loader_chunking_params(
        self,
        loader_name: str,
        file_type: str,
        chunking_params: Dict[str, Any],
        splitter_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """更新加载器对特定文件类型的分块策略参数（已废弃，请使用 update_splitter_params）"""
        # 为了向后兼容，保留此方法，但实际调用 update_splitter_params
        if not splitter_id:
            # 如果没有指定切分器 ID，尝试从 loader 中获取默认切分器
            data = self._load_yaml("loading_config.yaml")
            loaders = data.get("loaders", [])
            loader = next(
                (
                    l
                    for l in loaders
                    if l.get("id") == loader_name or l.get("name") == loader_name
                ),
                None,
            )
            if loader:
                loader_splitters = loader.get("splitters", [])
                default_splitter = next(
                    (s for s in loader_splitters if s.get("priority") == 1), None
                )
                if default_splitter:
                    splitter_id = default_splitter.get("id")

        if not splitter_id:
            raise ValueError(f"未找到切分器 ID，请明确指定 splitter_id")

        return self.update_splitter_params(splitter_id, chunking_params)

    def enable_initial_chunking_strategy(self, strategy_name: str) -> Dict[str, Any]:
        """启用初始分块策略"""
        return self._update_loading_config_item(
            "initial_chunking_strategies", strategy_name, True
        )

    def disable_initial_chunking_strategy(self, strategy_name: str) -> Dict[str, Any]:
        """禁用初始分块策略"""
        return self._update_loading_config_item(
            "initial_chunking_strategies", strategy_name, False
        )

    def _update_loading_config_item(
        self, config_key: str, item_name: str, enable: bool
    ) -> Dict[str, Any]:
        """更新加载配置项的启用状态"""
        data = self._load_yaml("loading_config.yaml")
        if not data:
            raise ValueError("配置文件 loading_config.yaml 不存在或为空")

        loading_config = data.get("loading_config", {})
        items = loading_config.get(config_key, [])

        if not isinstance(items, list):
            raise ValueError(f"配置项 {config_key} 不是列表类型")

        # 查找并更新匹配的配置项
        updated = False
        for item in items:
            if item.get("name") == item_name:
                item["enable"] = enable
                updated = True
                break

        if not updated:
            raise ValueError(f"未找到匹配的配置项: {item_name}")

        # 保存到文件
        if self._save_yaml("loading_config.yaml", data):
            return data
        else:
            raise RuntimeError("保存配置文件 loading_config.yaml 失败")

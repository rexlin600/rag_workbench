"""
文件操作工具函数
"""
import json
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional


def _path_to_json_string(path: Path) -> str:
    """Use a stable serialized form without changing filesystem behavior."""
    return path.as_posix()


def _convert_paths_to_strings(obj: Any) -> Any:
    """Recursively convert Path objects for JSON serialization only."""
    if isinstance(obj, Path):
        return _path_to_json_string(obj)
    if isinstance(obj, dict):
        return {key: _convert_paths_to_strings(value) for key, value in obj.items()}
    if isinstance(obj, list):
        return [_convert_paths_to_strings(item) for item in obj]
    if isinstance(obj, tuple):
        return tuple(_convert_paths_to_strings(item) for item in obj)
    return obj

# ==================== JSONL 格式工具函数 ====================

def write_jsonl_file(
    file_path: Path,
    metadata: Dict[str, Any],
    items: List[Dict[str, Any]],
    item_type: str = "document"
) -> None:
    """
    写入 JSONL 格式文件

    格式：
    第1行：{"type": "metadata", "data": {...}}
    第2行开始：{"type": "document", "data": {...}}

    Args:
        file_path: 文件路径
        metadata: 元数据字典
        items: 数据项列表
        item_type: 数据项类型（"document", "chunk", "embedding"）
    """
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)

        # 转换路径对象为字符串
        def convert_paths_to_strings(obj):
            """递归地将 PosixPath 对象转换为字符串"""
            if isinstance(obj, Path):
                return str(obj)
            elif isinstance(obj, dict):
                return {key: convert_paths_to_strings(value) for key, value in obj.items()}
            elif isinstance(obj, list):
                return [convert_paths_to_strings(item) for item in obj]
            elif isinstance(obj, tuple):
                return tuple(convert_paths_to_strings(item) for item in obj)
            else:
                return obj

        metadata_serializable = _convert_paths_to_strings(metadata)
        items_serializable = [_convert_paths_to_strings(item) for item in items]

        with open(file_path, "w", encoding="utf-8") as f:
            # 写入 metadata（第1行）
            metadata_line = json.dumps({"type": "metadata", "data": metadata_serializable}, ensure_ascii=False)
            f.write(metadata_line + "\n")

            # 写入数据项（第2行开始）
            for item in items_serializable:
                item_line = json.dumps({"type": item_type, "data": item}, ensure_ascii=False)
                f.write(item_line + "\n")
    except Exception as e:
        raise ValueError(f"写入 JSONL 文件失败 {file_path}: {str(e)}")


def write_jsonl_file_streaming(
    file_path: Path,
    metadata: Dict[str, Any],
    items_generator: Iterator[Dict[str, Any]],
    item_type: str = "document"
) -> None:
    """
    流式写入 JSONL 格式文件（支持生成器，实时追加写入）

    格式：
    第1行：{"type": "metadata", "data": {...}}
    第2行开始：{"type": "document", "data": {...}}

    Args:
        file_path: 文件路径
        metadata: 元数据字典
        items_generator: 数据项生成器（迭代器）
        item_type: 数据项类型（"document", "chunk", "embedding"）
    """
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)

        # 转换路径对象为字符串
        def convert_paths_to_strings(obj):
            """递归地将 PosixPath 对象转换为字符串"""
            if isinstance(obj, Path):
                return str(obj)
            elif isinstance(obj, dict):
                return {key: convert_paths_to_strings(value) for key, value in obj.items()}
            elif isinstance(obj, list):
                return [convert_paths_to_strings(item) for item in obj]
            elif isinstance(obj, tuple):
                return tuple(convert_paths_to_strings(item) for item in obj)
            else:
                return obj

        metadata_serializable = _convert_paths_to_strings(metadata)

        with open(file_path, "w", encoding="utf-8") as f:
            # 写入 metadata（第1行）
            metadata_line = json.dumps({"type": "metadata", "data": metadata_serializable}, ensure_ascii=False)
            f.write(metadata_line + "\n")

            # 流式写入数据项（第2行开始）
            for item in items_generator:
                item_serializable = _convert_paths_to_strings(item)
                item_line = json.dumps({"type": item_type, "data": item_serializable}, ensure_ascii=False)
                f.write(item_line + "\n")
                f.flush()  # 确保立即写入磁盘
    except Exception as e:
        raise ValueError(f"流式写入 JSONL 文件失败 {file_path}: {str(e)}")


def read_jsonl_metadata(file_path: Path) -> Optional[Dict[str, Any]]:
    """
    只读取 JSONL 文件的第一行（metadata）

    Args:
        file_path: 文件路径

    Returns:
        metadata 字典，如果读取失败则返回 None
    """
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            first_line = f.readline()
            if not first_line:
                return None

            line_data = json.loads(first_line.strip())
            if line_data.get("type") == "metadata":
                return line_data.get("data")
            return None
    except Exception:
        return None


def read_jsonl_file(file_path: Path) -> Dict[str, Any]:
    """
    读取完整的 JSONL 文件

    Args:
        file_path: 文件路径

    Returns:
        包含 metadata 和 items 的字典
    """
    return _read_jsonl_format(file_path)


def _read_jsonl_format(file_path: Path) -> Dict[str, Any]:
    """读取 JSONL 格式文件"""
    metadata = None
    items = []

    with open(file_path, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue

            try:
                line_data = json.loads(line)
                line_type = line_data.get("type")
                line_data_content = line_data.get("data")

                if line_type == "metadata":
                    metadata = line_data_content
                elif line_type in ("document", "chunk", "embedding"):
                    items.append(line_data_content)
            except json.JSONDecodeError:
                # 跳过损坏的行
                continue

    return {
        "metadata": metadata or {},
        "items": items
    }


def count_jsonl_items(
    file_path: Path,
    item_type: str = "document"
) -> int:
    """
    统计 JSONL 文件中的数据项总数（从第2行开始）

    Args:
        file_path: 文件路径
        item_type: 数据项类型（"document", "chunk", "embedding"）

    Returns:
        数据项总数
    """
    count = 0
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            for line_num, line in enumerate(f, 1):
                if line_num == 1:  # 跳过 metadata
                    continue

                line = line.strip()
                if not line:
                    continue

                try:
                    line_data = json.loads(line)
                    if line_data.get("type") == item_type:
                        count += 1
                except json.JSONDecodeError:
                    continue
    except Exception:
        pass

    return count


def read_jsonl_items(
    file_path: Path,
    page: int = 1,
    page_size: int = 20,
    item_type: str = "document"
) -> List[Dict[str, Any]]:
    """
    分页读取 JSONL 文件的数据项（从第2行开始）

    Args:
        file_path: 文件路径
        page: 页码（从1开始）
        page_size: 每页数量
        item_type: 数据项类型（"document", "chunk", "embedding"）

    Returns:
        数据项列表
    """
    items = []
    # 计算数据项的范围（从第2行开始，跳过 metadata）
    # 第1行是 metadata，第2行开始是数据项
    # 所以第1个数据项在第2行，第2个数据项在第3行，以此类推
    start_index = (page - 1) * page_size  # 数据项索引（从0开始）
    end_index = start_index + page_size

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            data_item_index = 0  # 数据项索引（不包括 metadata）
            for line_num, line in enumerate(f, 1):
                if line_num == 1:  # 跳过 metadata
                    continue

                line = line.strip()
                if not line:
                    continue

                # 检查是否在目标范围内
                if start_index <= data_item_index < end_index:
                    try:
                        line_data = json.loads(line)
                        if line_data.get("type") == item_type:
                            items.append(line_data.get("data"))
                    except json.JSONDecodeError:
                        pass

                data_item_index += 1

                # 如果已经读取足够的数据项，提前退出
                if data_item_index >= end_index:
                    break
    except Exception:
        pass

    return items


def read_jsonl_items_batch(
    file_path: Path,
    start_index: int = 0,
    batch_size: int = 10,
    item_type: str = "document"
) -> List[Dict[str, Any]]:
    """
    批量读取 JSONL 文件的数据项（按起始索引和数量读取）

    Args:
        file_path: 文件路径
        start_index: 起始索引（从0开始）
        batch_size: 批次数量
        item_type: 数据项类型（"document", "chunk", "embedding"）

    Returns:
        数据项列表
    """
    items = []
    end_index = start_index + batch_size

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            data_item_index = 0  # 数据项索引（不包括 metadata）
            for line_num, line in enumerate(f, 1):
                if line_num == 1:  # 跳过 metadata
                    continue

                line = line.strip()
                if not line:
                    continue

                # 检查是否在目标范围内
                if start_index <= data_item_index < end_index:
                    try:
                        line_data = json.loads(line)
                        if line_data.get("type") == item_type:
                            items.append(line_data.get("data"))
                    except json.JSONDecodeError:
                        pass

                data_item_index += 1

                # 如果已经读取足够的数据项，提前退出
                if data_item_index >= end_index:
                    break
    except Exception:
        pass

    return items


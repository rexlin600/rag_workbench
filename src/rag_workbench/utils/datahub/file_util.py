"""
文件操作工具函数
增加了 .idx 索引支持，解决大文件分页卡顿问题
"""
import json
import os
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional


def _cleanup_tmp_file(tmp_path: Path) -> None:
    """写入失败或成功替换后清理临时文件（替换成功时文件已不存在）"""
    try:
        tmp_path.unlink(missing_ok=True)
    except OSError:
        pass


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


# ==================== 索引工具函数 ====================

def _get_index_path(file_path: Path) -> Path:
    """获取索引文件路径：filename.jsonl -> filename.jsonl.idx"""
    return file_path.with_suffix(file_path.suffix + ".idx")


def _save_index(index_path: Path, offsets: List[int]) -> None:
    """保存索引文件（简单的 JSON 数组）"""
    try:
        index_path.parent.mkdir(parents=True, exist_ok=True)
        with open(index_path, "w", encoding="utf-8") as f:
            json.dump(offsets, f)
    except Exception:
        # 索引保存失败不应影响主流程
        pass


def _load_index(index_path: Path) -> Optional[List[int]]:
    """加载索引文件"""
    try:
        if not index_path.exists():
            return None
        with open(index_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def build_jsonl_index(file_path: Path) -> List[int]:
    """
    为现有的 JSONL 文件构建索引
    返回每一行起始位置的字节偏移量列表
    """
    offsets = []
    try:
        if not file_path.exists():
            return []

        # 使用二进制模式读取以获取准确的字节偏移量
        with open(file_path, "rb") as f:
            offset = 0
            while True:
                offsets.append(offset)
                line = f.readline()
                if not line:
                    offsets.pop()  # 移除最后一次 EOF 产生的 offset
                    break
                offset += len(line)

        _save_index(_get_index_path(file_path), offsets)
    except Exception:
        pass
    return offsets


# ==================== JSONL 格式工具函数 ====================

def write_jsonl_file(
    file_path: Path,
    metadata: Dict[str, Any],
    items: List[Dict[str, Any]],
    item_type: str = "document"
) -> None:
    """
    写入 JSONL 格式文件，并同步生成索引
    """
    tmp_path = file_path.with_suffix(file_path.suffix + ".tmp")
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)

        metadata_serializable = _convert_paths_to_strings(metadata)
        items_serializable = [_convert_paths_to_strings(item) for item in items]

        offsets = []
        # 使用二进制模式写入或确保 tell() 返回的是字节偏移
        # 先写临时文件再原子替换，进程中断不会留下半截产物
        with open(tmp_path, "w", encoding="utf-8", newline='\n') as f:
            # 写入 Metadata
            offsets.append(f.tell())
            metadata_line = json.dumps({"type": "metadata", **metadata_serializable}, ensure_ascii=False)
            f.write(metadata_line + "\n")

            # 写入 Data Items
            for item in items_serializable:
                offsets.append(f.tell())
                item_line = json.dumps({"type": item_type, **item}, ensure_ascii=False)
                f.write(item_line + "\n")

        os.replace(tmp_path, file_path)

        # 保存索引
        _save_index(_get_index_path(file_path), offsets)

    except Exception as e:
        raise ValueError(f"写入 JSONL 文件失败 {file_path}: {str(e)}") from None
    finally:
        _cleanup_tmp_file(tmp_path)


def write_jsonl_file_streaming(
    file_path: Path,
    metadata: Dict[str, Any],
    items_generator: Iterator[Dict[str, Any]],
    item_type: str = "document"
) -> None:
    """
    流式写入 JSONL 格式文件，并同步生成索引
    """
    tmp_path = file_path.with_suffix(file_path.suffix + ".tmp")
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        metadata_serializable = _convert_paths_to_strings(metadata)

        offsets = []
        # 先写临时文件再原子替换，进程中断不会留下半截产物
        with open(tmp_path, "w", encoding="utf-8", newline='\n') as f:
            # 写入 Metadata
            offsets.append(f.tell())
            metadata_line = json.dumps({"type": "metadata", **metadata_serializable}, ensure_ascii=False)
            f.write(metadata_line + "\n")

            for item in items_generator:
                offsets.append(f.tell())
                item_serializable = _convert_paths_to_strings(item)
                item_line = json.dumps({"type": item_type, **item_serializable}, ensure_ascii=False)
                f.write(item_line + "\n")
                f.flush()

        os.replace(tmp_path, file_path)

        _save_index(_get_index_path(file_path), offsets)
    except Exception as e:
        raise ValueError(f"流式写入 JSONL 文件失败 {file_path}: {str(e)}") from None
    finally:
        _cleanup_tmp_file(tmp_path)


def read_jsonl_metadata(file_path: Path) -> Optional[Dict[str, Any]]:
    """
    只读取 JSONL 文件的第一行（metadata）
    """
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            first_line = f.readline()
            if not first_line:
                return None

            line_data = json.loads(first_line.strip())
            if line_data.get("type") == "metadata":
                return {k: v for k, v in line_data.items() if k != "type"}
            return None
    except Exception:
        return None


def read_jsonl_file(file_path: Path) -> Dict[str, Any]:
    """
    读取完整的 JSONL 文件（不使用索引，保持向后兼容）
    """
    return _read_jsonl_format(file_path)


def _read_jsonl_format(file_path: Path) -> Dict[str, Any]:
    """读取 JSONL 格式文件"""
    metadata = None
    items = []

    with open(file_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue

            try:
                line_data = json.loads(line)
                line_type = line_data.get("type")

                if line_type == "metadata":
                    metadata = {k: v for k, v in line_data.items() if k != "type"}
                elif line_type in ("document", "chunk", "embedding"):
                    items.append({k: v for k, v in line_data.items() if k != "type"})
            except json.JSONDecodeError:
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
    统计数据项总数（使用索引优化）
    """
    try:
        index = _load_index(_get_index_path(file_path))
        if index is None:
            index = build_jsonl_index(file_path)

        if not index:
            return 0

        # 第1行是 metadata，所以总数是 index 长度 - 1
        return max(0, len(index) - 1)
    except Exception:
        return 0


def read_jsonl_items(
    file_path: Path,
    page: int = 1,
    page_size: int = 20,
    item_type: str = "document"
) -> List[Dict[str, Any]]:
    """
    分页读取数据项（使用索引进行 seek 跳转，O(1) 性能）
    """
    items = []
    try:
        index = _load_index(_get_index_path(file_path))
        if index is None:
            index = build_jsonl_index(file_path)

        if not index or len(index) < 2:
            return []

        # 计算起始行索引（第0行是 metadata，数据从第1行开始）
        start_line_idx = (page - 1) * page_size + 1
        if start_line_idx >= len(index):
            return []

        end_line_idx = min(start_line_idx + page_size, len(index))

        with open(file_path, "r", encoding="utf-8") as f:
            for i in range(start_line_idx, end_line_idx):
                f.seek(index[i])
                line = f.readline()
                if line:
                    try:
                        line_data = json.loads(line.strip())
                        if line_data.get("type") == item_type:
                            items.append({k: v for k, v in line_data.items() if k != "type"})
                    except json.JSONDecodeError:
                        continue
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
    批量读取数据项（使用索引优化）
    """
    items = []
    try:
        index = _load_index(_get_index_path(file_path))
        if index is None:
            index = build_jsonl_index(file_path)

        if not index or len(index) < 2:
            return []

        # 数据从第1行开始
        start_line_idx = start_index + 1
        if start_line_idx >= len(index):
            return []

        end_line_idx = min(start_line_idx + batch_size, len(index))

        with open(file_path, "r", encoding="utf-8") as f:
            for i in range(start_line_idx, end_line_idx):
                f.seek(index[i])
                line = f.readline()
                if line:
                    try:
                        line_data = json.loads(line.strip())
                        if line_data.get("type") == item_type:
                            items.append({k: v for k, v in line_data.items() if k != "type"})
                    except json.JSONDecodeError:
                        continue
    except Exception:
        pass

    return items


def delete_jsonl_file(file_path: Path) -> bool:
    """
    删除 JSONL 文件及其对应的索引文件

    Args:
        file_path: JSONL 文件路径

    Returns:
        bool: 是否成功删除主文件
    """
    try:
        # 1. 删除索引文件（如果存在）
        index_path = _get_index_path(file_path)
        if index_path.exists():
            try:
                index_path.unlink()
            except Exception:
                pass  # 索引删除失败不应阻止主文件删除

        # 2. 删除主文件
        if file_path.exists():
            file_path.unlink()
            return True
        return False
    except Exception:
        return False

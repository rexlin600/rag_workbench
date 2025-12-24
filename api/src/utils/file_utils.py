"""
文件操作工具函数
"""
import json
from pathlib import Path
from typing import Dict, Any, List, Optional, Iterator
from datetime import datetime


def read_json_file(file_path: Path) -> Dict[str, Any]:
    """读取 JSON 文件（兼容旧格式）"""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        raise ValueError(f"读取文件失败 {file_path}: {str(e)}")


def write_json_file(file_path: Path, data: Dict[str, Any]) -> None:
    """写入 JSON 文件"""
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        raise ValueError(f"写入文件失败 {file_path}: {str(e)}")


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
        
        metadata_serializable = convert_paths_to_strings(metadata)
        items_serializable = [convert_paths_to_strings(item) for item in items]
        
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
    except Exception as e:
        return None


def read_jsonl_file(file_path: Path) -> Dict[str, Any]:
    """
    读取完整的 JSONL 文件（兼容旧 JSON 格式）
    
    如果文件是 JSONL 格式，返回 {"metadata": {...}, "items": [...]}
    如果文件是旧 JSON 格式，自动转换并返回
    
    Args:
        file_path: 文件路径
        
    Returns:
        包含 metadata 和 items 的字典
    """
    try:
        # 先尝试读取第一行判断格式
        with open(file_path, "r", encoding="utf-8") as f:
            first_line = f.readline().strip()
            if not first_line:
                return {"metadata": {}, "items": []}
            
            # 尝试解析第一行
            try:
                first_data = json.loads(first_line)
                # 如果是 JSONL 格式（有 type 字段）
                if isinstance(first_data, dict) and "type" in first_data:
                    return _read_jsonl_format(file_path)
                else:
                    # 可能是旧 JSON 格式，回退到完整读取
                    return _read_legacy_json_format(file_path)
            except json.JSONDecodeError:
                # 第一行不是有效 JSON，可能是旧格式
                return _read_legacy_json_format(file_path)
    except Exception as e:
        raise ValueError(f"读取文件失败 {file_path}: {str(e)}")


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
            except json.JSONDecodeError as e:
                # 跳过损坏的行
                continue
    
    return {
        "metadata": metadata or {},
        "items": items
    }


def _read_legacy_json_format(file_path: Path) -> Dict[str, Any]:
    """读取旧 JSON 格式文件（兼容性）"""
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    # 转换旧格式到新格式
    metadata = data.get("metadata", {})
    items = []
    
    # 根据不同的数据项类型提取
    if "documents" in data:
        items = data["documents"]
    elif "chunks" in data:
        items = data["chunks"]
    elif "embeddings" in data:
        items = data["embeddings"]
    
    return {
        "metadata": metadata,
        "items": items
    }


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
    except Exception as e:
        pass
    
    return items


def read_jsonl_items_stream(
    file_path: Path,
    item_type: str = "document"
) -> Iterator[Dict[str, Any]]:
    """
    流式读取 JSONL 文件的数据项（生成器）
    
    Args:
        file_path: 文件路径
        item_type: 数据项类型（"document", "chunk", "embedding"）
        
    Yields:
        数据项字典
    """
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
                        yield line_data.get("data")
                except json.JSONDecodeError:
                    continue
    except Exception as e:
        pass


def get_file_list(
    directory: Path,
    pattern: str = "*.json",
    page: int = 1,
    page_size: int = 20
) -> Dict[str, Any]:
    """
    获取文件列表（分页）
    
    Args:
        directory: 目录路径
        pattern: 文件匹配模式
        page: 页码
        page_size: 每页大小
    
    Returns:
        包含文件列表和分页信息的字典
    """
    all_files = []
    
    for file_path in sorted(
        directory.glob(pattern),
        key=lambda p: p.stat().st_mtime,
        reverse=True
    ):
        try:
            data = read_json_file(file_path)
            file_stat = file_path.stat()
            
            all_files.append({
                "file_name": file_path.name,
                "file_path": str(file_path),
                "metadata": data.get("metadata", {}),
                "file_size": file_stat.st_size,
                "modified_time": datetime.fromtimestamp(
                    file_stat.st_mtime
                ).isoformat(),
            })
        except Exception as e:
            # 如果某个文件读取失败，跳过继续处理其他文件
            continue
    
    # 分页处理
    total = len(all_files)
    start_idx = (page - 1) * page_size
    end_idx = start_idx + page_size
    files = all_files[start_idx:end_idx]
    
    return {
        "success": True,
        "files": files,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": (total + page_size - 1) // page_size if total > 0 else 0,
        },
    }


"""
文件操作工具函数
"""
import json
from pathlib import Path
from typing import Dict, Any, List
from datetime import datetime


def read_json_file(file_path: Path) -> Dict[str, Any]:
    """读取 JSON 文件"""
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


#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""测试Markdown标题分割逻辑"""

import re
from typing import Dict, List


def split_markdown_by_headers(
    text: str,
    header_levels: Dict[int, str],
    strip_headers: bool = False,
) -> List[Dict[str, Any]]:
    """按Markdown标题分割文本"""
    lines = text.split("\n")
    chunks = []
    current_chunk_lines = []
    current_headers = {}
    in_code_block = False
    code_block_marker = None

    for line in lines:
        stripped_line = line.strip()
        if stripped_line.startswith("```"):
            if in_code_block and code_block_marker == stripped_line[:3]:
                in_code_block = False
                code_block_marker = None
            elif not in_code_block:
                in_code_block = True
                code_block_marker = stripped_line[:3]
            current_chunk_lines.append(line)
            continue

        if in_code_block:
            current_chunk_lines.append(line)
            continue

        header_match = re.match(r"^(#{1,6})\s+(.+)$", line)
        if header_match:
            header_level = len(header_match.group(1))
            header_text = header_match.group(2).strip()

            if header_level in header_levels:
                if current_chunk_lines:
                    chunk_content = "\n".join(current_chunk_lines)
                    if chunk_content.strip():
                        metadata = {}
                        for level, title in current_headers.items():
                            metadata[f"header_level_{level}"] = title
                        if current_headers:
                            metadata["header"] = current_headers.get(
                                min(current_headers.keys()), ""
                            )
                        chunks.append({"content": chunk_content, "metadata": metadata})

                current_chunk_lines = []
                current_headers = {
                    k: v for k, v in current_headers.items() if k < header_level
                }
                current_headers[header_level] = header_text

                if not strip_headers:
                    current_chunk_lines.append(line)
            else:
                current_chunk_lines.append(line)
        else:
            current_chunk_lines.append(line)

    if current_chunk_lines:
        chunk_content = "\n".join(current_chunk_lines)
        if chunk_content.strip():
            metadata = {}
            for level, title in current_headers.items():
                metadata[f"header_level_{level}"] = title
            if current_headers:
                metadata["header"] = current_headers.get(
                    min(current_headers.keys()), ""
                )
            chunks.append({"content": chunk_content, "metadata": metadata})

    return chunks if chunks else [{"content": text, "metadata": {}}]


# 测试
test_text = """# 标题1
这是内容1

## 标题2
这是内容2

```python
# 这是代码块中的注释，不应该被识别为标题
def test():
    pass
```

### 标题3
这是内容3

## 标题2-2
这是内容2-2
"""

header_levels = {1: "#", 2: "##", 3: "###"}
chunks = split_markdown_by_headers(test_text, header_levels, strip_headers=False)

print(f"分割结果：共 {len(chunks)} 个chunk\n")
for i, chunk in enumerate(chunks):
    print(f"Chunk {i+1}:")
    print(f"  标题: {chunk['metadata'].get('header', '无')}")
    print(f"  内容预览: {chunk['content'][:50]}...")
    print()

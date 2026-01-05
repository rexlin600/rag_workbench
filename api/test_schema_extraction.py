#!/usr/bin/env python3
"""
测试 Schema 提取功能
"""

import sys
import os

# 添加项目根目录到 Python 路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.services.function.schema_extraction.schema_extraction_service import SchemaExtractionService


def test_schema_extraction():
    """测试不同类型内容的 Schema 提取"""
    service = SchemaExtractionService()
    
    # 测试 CSV
    csv_content = """name,age,city
John,25,New York
Jane,30,London
Bob,35,Tokyo"""
    
    print("Testing CSV schema extraction:")
    csv_schema = service.extract_from_chunk(csv_content, "csv")
    print(f"Schema: {csv_schema}")
    print()
    
    # 测试 JSON
    json_content = """[
        {"name": "John", "age": 25, "city": "New York"},
        {"name": "Jane", "age": 30, "city": "London"}
    ]"""
    
    print("Testing JSON schema extraction:")
    json_schema = service.extract_from_chunk(json_content, "json")
    print(f"Schema: {json_schema}")
    print()
    
    # 测试 YAML
    yaml_content = """
name: John
age: 25
city: New York
"""
    
    print("Testing YAML schema extraction:")
    yaml_schema = service.extract_from_chunk(yaml_content, "yaml")
    print(f"Schema: {yaml_schema}")
    print()
    
    # 测试 XML
    xml_content = """
<person>
    <name>John</name>
    <age>25</age>
    <city>New York</city>
</person>
"""
    
    print("Testing XML schema extraction:")
    xml_schema = service.extract_from_chunk(xml_content, "xml")
    print(f"Schema: {xml_schema}")
    print()
    
    # 测试 Markdown
    md_content = """
# Main Title
## Section 1
Some content here
### Subsection
More content
## Section 2
Even more content
"""
    
    print("Testing Markdown schema extraction:")
    md_schema = service.extract_from_chunk(md_content, "md")
    print(f"Schema: {md_schema}")
    print()
    
    # 测试 TXT
    txt_content = "This is a test text file.\nIt has multiple lines.\nAnd some words to count."
    
    print("Testing TXT schema extraction:")
    txt_schema = service.extract_from_chunk(txt_content, "txt")
    print(f"Schema: {txt_schema}")
    print()


if __name__ == "__main__":
    test_schema_extraction()

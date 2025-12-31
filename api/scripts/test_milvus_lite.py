#!/usr/bin/env python3
"""
测试 Milvus Lite 连接
用于验证 Milvus Lite 是否正常工作
"""

import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))


def test_milvus_lite():
    """测试 Milvus Lite 基本功能"""
    print("=" * 60)
    print("Milvus Lite 连接测试")
    print("=" * 60)

    try:
        from pymilvus import connections, utility, Collection, FieldSchema, CollectionSchema, DataType

        # 配置
        db_path = "./db/milvus_lite_test.db"
        print(f"\n1. 连接到 Milvus Lite...")
        print(f"   数据库文件: {db_path}")

        # 连接
        connections.connect(
            alias="test",
            uri=db_path
        )
        print("   ✓ 连接成功")

        # 列出集合
        print(f"\n2. 列出现有集合...")
        collections = utility.list_collections(using="test")
        print(f"   现有集合数量: {len(collections)}")
        if collections:
            for col_name in collections:
                print(f"   - {col_name}")

        # 创建测试集合
        test_collection_name = "test_collection"
        print(f"\n3. 创建测试集合: {test_collection_name}")

        # 删除已存在的测试集合
        if utility.has_collection(test_collection_name, using="test"):
            utility.drop_collection(test_collection_name, using="test")
            print(f"   已删除旧的测试集合")

        # 定义 Schema
        fields = [
            FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
            FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=128),
            FieldSchema(name="text", dtype=DataType.VARCHAR, max_length=512)
        ]
        schema = CollectionSchema(fields, description="测试集合")

        # 创建集合
        collection = Collection(name=test_collection_name, schema=schema, using="test")
        print(f"   ✓ 集合创建成功")

        # 创建索引
        print(f"\n4. 创建向量索引...")
        # Milvus Lite 只支持 FLAT, IVF_FLAT
        index_params = {
            "metric_type": "COSINE",
            "index_type": "FLAT",  # Milvus Lite 默认使用 FLAT（精确搜索）
            "params": {}
        }
        collection.create_index(field_name="embedding", index_params=index_params)
        print(f"   ✓ 索引创建成功 (FLAT)")

        # 验证集合信息
        print(f"\n5. 验证集合信息...")
        print(f"   集合名称: {collection.name}")
        print(f"   描述: {collection.description}")
        print(f"   字段数量: {len(collection.schema.fields)}")
        for field in collection.schema.fields:
            print(f"   - {field.name}: {field.dtype}")

        # 清理
        print(f"\n6. 清理测试数据...")
        utility.drop_collection(test_collection_name, using="test")
        print(f"   ✓ 测试集合已删除")

        # 断开连接
        connections.disconnect("test")
        print(f"\n7. 断开连接")
        print(f"   ✓ 已断开连接")

        print("\n" + "=" * 60)
        print("✓ 所有测试通过！Milvus Lite 工作正常")
        print("=" * 60)

        return True

    except ImportError as e:
        print(f"\n✗ 错误: 未安装 pymilvus")
        print(f"  请运行: uv add pymilvus[client]")
        return False
    except Exception as e:
        print(f"\n✗ 测试失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = test_milvus_lite()
    sys.exit(0 if success else 1)

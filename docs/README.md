# RAG Workbench 文档中心

## 📚 设计文档

### 核心功能设计

- **[向量存储实现方案](./vector-store-design.md)** - 详细的向量存储系统设计方案
  - 自定义 Collection 和 Schema
  - 字段映射机制
  - 策略+工厂模式支持多种向量数据库（Milvus/DashVector/Chroma/Elasticsearch）
  - 完整的代码示例和 API 设计

## 🚀 快速导航

### 向量存储设计要点

1. **架构层次**
   - API Layer（FastAPI 路由）
   - Service Layer（业务逻辑）
   - Strategy Layer（策略模式）
   - Factory Layer（工厂模式）
   - Database Layer（数据存储）

2. **核心概念**
   - **Collection**：向量数据的逻辑容器
   - **Schema**：定义 Collection 的数据结构
   - **Field Mapping**：切分块数据到 Schema 字段的映射规则

3. **支持的数据库**
   - ✅ Milvus
   - ✅ DashVector（阿里云）
   - ✅ Chroma
   - ✅ Elasticsearch
   - 🔄 易于扩展到其他数据库

4. **关键特性**
   - 自定义向量维度和索引类型
   - 灵活的元数据字段定义
   - 自动数据类型转换
   - 批量操作支持
   - 高性能搜索

## 📖 文档说明

### 向量存储设计文档结构

```
1. 概述
   - 设计目标
   - 核心概念

2. 架构设计
   - 整体架构图
   - 目录结构

3. 数据模型设计
   - VectorCollection 模型
   - Schema 字段定义格式
   - 索引配置格式
   - 字段映射配置格式

4. 策略模式实现
   - 抽象基类设计（BaseVectorStore）
   - Milvus 策略实现示例
   - 其他策略实现概要

5. 工厂模式实现
   - VectorStoreFactory 设计
   - 策略注册机制

6. 服务层设计
   - VectorStoreService
   - CollectionManager
   - SchemaManager
   - FieldMapper

7. API 路由设计
   - Collection 管理 API
   - 向量操作 API

8. 使用示例
   - 创建 Collection
   - 存储向量
   - 搜索向量

9. 扩展性设计
   - 添加新的向量数据库
   - 自定义字段映射
   - 批量操作优化

10. 数据库 Schema
    - vector_collection 表定义
    - 初始化数据示例

11. 测试计划
    - 单元测试
    - 集成测试

12. 性能优化建议
    - 批量操作
    - 索引优化
    - 连接池

13. 安全性考虑
    - 参数验证
    - 访问控制
    - 数据隔离

14. 监控和日志
    - 关键指标
    - 日志记录

15. 部署建议
    - 依赖安装
    - 配置文件

16. 总结
```

## 🔍 代码实现参考

在实现向量存储系统时，可以参考现有的策略模式实现：

```
api/src/services/function/
├── loaders/          # 文档加载器（策略模式示例）
│   ├── factory/
│   │   ├── base.py       # BaseLoader 基类
│   │   └── factory.py    # LoaderFactory 工厂
│   └── strategies/       # 具体策略实现
│
├── chunks/           # 切块策略（策略模式示例）
│   ├── factory/
│   │   ├── base.py       # BaseChunkStrategy 基类
│   │   └── factory.py    # ChunkStrategyFactory 工厂
│   └── strategies/       # 具体策略实现
│
└── embedding/        # 嵌入策略（策略模式示例）
    ├── factory/
    │   ├── base.py       # BaseEmbeddingStrategy 基类
    │   └── factory.py    # EmbeddingStrategyFactory 工厂
    └── strategies/       # 具体策略实现
```

## 📝 设计模式

### 策略模式核心要素

1. **抽象基类**：定义统一接口
2. **具体策略**：实现具体算法
3. **工厂类**：管理策略注册和实例化
4. **参数配置**：通过配置传递参数

### 工厂模式特点

1. **注册表机制**：使用字典映射策略代码到策略类
2. **延迟加载**：避免循环依赖
3. **配置验证**：在工厂层进行配置校验
4. **类型转换**：支持字典和 Pydantic 模型两种配置格式

## 🎯 实施建议

### 实施优先级

1. **阶段一**：核心框架
   - ✅ 数据模型设计（VectorCollection）
   - ✅ 抽象基类实现（BaseVectorStore）
   - ✅ 工厂类实现（VectorStoreFactory）

2. **阶段二**：Milvus 实现
   - ⚙️ MilvusVectorStore 策略
   - ⚙️ Collection 管理服务
   - ⚙️ 基本 API 路由

3. **阶段三**：其他数据库
   - 🔄 DashVector 策略
   - 🔄 Chroma 策略
   - 🔄 Elasticsearch 策略

4. **阶段四**：优化和扩展
   - 🚀 性能优化
   - 🔒 安全加固
   - 📊 监控和日志

### 开发建议

- 先实现单个向量数据库（推荐 Milvus），验证架构设计
- 编写完善的单元测试和集成测试
- 参考现有的策略模式实现（loaders, chunks, embedding）
- 保持代码风格一致性

## 📞 联系方式

如有问题或建议，请联系 RAG Workbench 开发团队。

---

**最后更新**: 2025-12-29

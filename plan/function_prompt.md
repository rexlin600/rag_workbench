在功能调试目录下的集合功能，当前页面布局保持不变。但是需要重构在点击 “新增集合” 后打开的页面，要求如下：

1. 需要根据不同向量数据库的 parameters 参数信息动态渲染页面要填写的参数
2. 填些页面需要分为三个步骤
   1. 第一步：基本信息(集合名称、向量维度、距离度量类型、索引类型、向量数据类型、)
   2. 第二步：高级信息（parameters 中的其他字段信息）
   3. 第三步：Schema 信息(预定义字段、动态字段 等等，一般是 key-value 结构，然后还需要选择数据类型，例如：
      1. 阿里云支持 Python 的基础数据类型，参考文档：https://help.aliyun.com/document_detail/2510228.html?spm=a2c4g.11186623.0.0.2ad96c33XA6Nvm
      2. Milvus支持的数据类型可以参考文档：https://milvus.io/api-reference/pymilvus/v2.4.x/MilvusClient/Collections/DataType.md
3. 三个步骤完成之后，才允许点击 “新建集合”
4. 然后根据选择的不同向量数据库类型，将参数传递到对应的策略方法实现，从而实现Collection的新增

---

调整 Milvus 向量数据库详情查询，改为调用下面接口并整理返回相应的详情，记得要使用 Pydantic 模型

详情查询：
1. https://milvus.io/api-reference/pymilvus/v2.4.x/MilvusClient/Collections/create_collection.md
2. https://milvus.io/api-reference/pymilvus/v2.4.x/MilvusClient/Collections/get_collection_stats.md

分页查询：
1. https://milvus.io/api-reference/pymilvus/v2.4.x/MilvusClient/Collections/list_collections.md
2. https://milvus.io/api-reference/pymilvus/v2.4.x/MilvusClient/Collections/create_collection.md
2. https://milvus.io/api-reference/pymilvus/v2.4.x/MilvusClient/Collections/get_collection_stats.md

---

调整功能调试下的集合功能页面，当点击 “新增集合” 时，需要保持和集合资源管理下的新增集合的弹窗页面保持一致、实现逻辑一致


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

---

在资源管理页面的向量存储管理下，新增向量存储管理的页面实现，参考集合资源管理页面的布局：例如：选择部署类型、向量数据库，然后需要预留下面能力

1. 刷新列表
2. 分页查询
3. 详情查询
4. 删除

---

向量存储管理页面，Milvus 的分页数据中，ID全部是一样的值，但是内容不同，这里应该是分页查询接口逻辑有漏洞，需要检查并修复

---

向量存储管理页面还需要展示 vector 字段，但是不需要全部展示，右侧有复制icon可以复制 vector 内容

---

优化 功能调试 下的 集合功能、向量存储 的页面，要求简化左侧的功能区，需要尽可能将左侧区域的操作内容能够尽可能展示全部选项或操作按钮

---

参考 功能调试 下的 向量存储 页面，重构 文档加载、文档切块、文档嵌入、集合功能 的页面

---

```markdown
## 需求：实现功能调试/向量检索页面

### 核心功能
实现两种向量数据库的检索能力，并提供统一的交互界面：

1. **Milvus 向量检索**
   - 参考文档：https://milvus.io/api-reference/pymilvus/v2.4.x/MilvusClient/Vector/search.md
   
2. **DashVector 向量检索**
   - 参考文档：https://help.aliyun.com/document_detail/2510250.html

### 页面交互流程
```
选择部署类型（本地/云端）→ 选择数据库实例 → 动态渲染搜索参数 → 执行检索 → 分页展示结果
```

### 技术要点
- 根据选择的数据库类型动态渲染对应的参数表单（不同数据库可用的参数可以参考上述的文档）
- 实现后端检索接口（工厂+策略实现，支持不同的数据库）
- 前端结果分页展示
- 保持和原"文档检索"页面类似的 UI 风格

请基于现有"文档检索"页面改造，保留可复用的组件和布局。
```

---

下面的弹窗页面，点击空白区域，不自动关闭弹窗

1. 功能调试/集合功能页面，点击新增集合后的弹窗
2. 功能调试/文档切块页面，配置策略参数的弹窗
3. 功能调试/向量检索页面，配置检索参数的弹窗
4. 资源管理/集合资源管理页面，点击新增集合后的弹窗

---

不管是 Milvus 还是 DashVector，在检索返回数据后的右侧页面：每一条数据需要有一个 “复制” 按钮，能够拷贝出所有数据（这个复制按钮应该在 和 ID、相似度 等内容在同一排，并且在最右侧 ）

---

优化一下 语义切块 的布局，让参数能够更加紧凑的展示

---

当前 @api\src\services\workflow\embedding\strategies 下的嵌入策略实现，我当前运行的环境为 windows，显卡是 4070super，为什么不能使用 gpu 让嵌入这个流程更快呢？帮我检查并分析，不要直接改代码

---

接下来，完善提示词模板管理的后端功能，基于数据库表：prompt_template 实现

1、在 @api\src\controller\resource 下新增一个 prompt_template_manage_api.py 文件
2、在 @api\src\services\resource 下新增一个 prompt_template_manage_service.py 文件
3、需要提供 分页查询、详情、启用/禁用、新增/编辑 等能力

数据库表结构如下：

---

接下来，完善提示词模板管理的前端功能

1、在 @web\src\pages\resource 下新增一个 PromptTemplateManage.vue 页面，页面UI和布局可以参考 @web\src\pages\config\LLMConfig.vue 页面；需要注意的是：供应商筛选需要改为 template_type 筛选（模板类型: 1-rag查询 2-查询重写 3-hyde 4-重排序 5-摘要 6-查询扩展 7-查询分解 8-问答 9-翻译 10-答案精炼 11-格式转换）
2、需要使用 @prompt_template_manage_api 提供的接口能力实现功能

---

接下来，优化提示词模板中的系统提示词、用户提示词、输入/输出示例，要求：

1. 系统提示词、用户提示词 需要使用 Markdown 语法并进一步完善和丰富内容，当前每一份提示词的内容太粗糙了，可以考虑使用Google的TCREI模型来重新编写提示词
2. 输入/输出也需要适度完善、丰富一些

需要优化的提示词包括：

---

参考 VikingDB 的官方文档：https://www.volcengine.com/docs/84313/1960511?lang=zh，帮我整理出新增 collection 的可选参数，例如阿里云的参数是下面格式：
[{"name": "dimension", "type": "number", "label": "向量维度", "widget": "select", "default": 1536, "options": [{"label": "512", "value": 512}, {"label": "768", "value": 768}, {"label": "1024", "value": 1024}, {"label": "1536 (OpenAI)", "value": 1536}, {"label": "3072 (text-embedding-3)", "value": 3072}, {"label": "20000 (最大上限)", "value": 20000}], "required": true, "description": "向量维度，必须与嵌入模型的输出维度一致。范围：1-20000"}, {"name": "metric", "type": "string", "label": "距离度量方式", "widget": "select", "default": "cosine", "options": [{"label": "Cosine (余弦相似度)", "value": "cosine", "description": "适用于文本相似度、语义搜索，推荐用于大多数 NLP 场景"}, {"label": "DotProduct (内积)", "value": "dotproduct", "description": "适用于归一化向量，计算速度快"}, {"label": "Euclidean (欧氏距离)", "value": "euclidean", "description": "适用于几何距离计算，推荐用于图像、坐标类数据"}], "required": true, "description": "注意：选择 Cosine 时，向量类型必须是 float"}, {"name": "dtype", "type": "string", "label": "向量数据类型", "widget": "select", "default": "float", "options": [{"label": "Float (浮点型)", "value": "float", "description": "高精度向量，支持所有距离度量方式，推荐用于大多数场景"}, {"label": "Int8 (整型)", "value": "int", "description": "低精度量化向量，节省存储，仅支持 DotProduct 和 Euclidean"}], "required": false, "description": "向量数据类型。当 metric=cosine 时必须是 float"}, {"name": "quantize_type", "type": "string", "label": "量化策略", "widget": "select", "default": "", "options": [{"label": "不启用 (默认)", "value": ""}, {"label": "SQ8 (8位量化)", "value": "SQ8", "description": "牺牲少量精度换取存储和查询性能提升，适合大规模向量"}, {"label": "Product Quantization", "value": "PQ", "description": "乘积量化，极大降低内存占用，适合超大规模场景"}], "required": false, "description": "向量动态量化策略，可降低存储成本和提升查询速度，但会损失一定精度"}, {"name": "timeout", "type": "number", "label": "创建超时时间 (秒)", "widget": "select", "default": -1, "options": [{"label": "异步模式 (不等待)", "value": -1}, {"label": "同步等待 (默认)", "value": 0}, {"label": "等待 10 秒", "value": 10}, {"label": "等待 30 秒", "value": 30}, {"label": "等待 60 秒", "value": 60}], "required": false, "description": "集合创建的超时设置。-1 为异步模式，0 为同步等待成功，>0 为同步等待指定秒数"}, {"name": "fields_schema", "type": "array", "label": "预定义字段 (可选)", "widget": "dynamic-list", "required": false, "itemSchema": {"name": {"type": "string", "label": "字段名"}, "type": {"type": "select", "label": "字段类型", "options": [{"label": "String (字符串)", "value": "str"}, {"label": "Integer (整数)", "value": "int"}, {"label": "Float (浮点数)", "value": "float"}, {"label": "Boolean (布尔值)", "value": "bool"}, {"label": "Long (长整数)", "value": "long"}]}}, "description": "预定义标量字段 Schema，可在插入数据前声明字段类型以提升性能。留空则支持动态 Schema", "placeholder": "可选配置，留空则支持动态字段"}]

按照这个格式，给我一份 VikingDB，新增 collection 时的参数格式

---

参考 VikingDB 的官方文档：https://www.volcengine.com/docs/84313/1960537?lang=zh，我需要使用 Python SDK 实现相关功能

先在 @api\src\services\workflow\collection\strategies 下实现和完善 vikingdb 的策略实现，从而实现针对 collection 管理的能力：

1. 分页查询，参考：https://www.volcengine.com/docs/84313/1960538?lang=zh
2. 详情，参考：https://www.volcengine.com/docs/84313/1960549?lang=zh
3. 新增，参考：https://www.volcengine.com/docs/84313/1960511?lang=zh
4. 删除，参考：https://www.volcengine.com/docs/84313/1960535?lang=zh

如果官方文档阅读受限，那么就改为直接读取 SDK 提供的能力，这样也是准确的

---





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

官方文档明确指出在 https://www.volcengine.com/docs/82379/1409291?lang=zh#96894c46 在 doubao-embedding-vision-250615 以及以后的版本中支持通过dimensions 参数指定稠密向量的输出维度，我这里也需要实现其效果

--- 

我发现我不应该使用火山引擎的 SDK，而是应该使用向量数据库VikingDB提供的SDK来实现相关能力，官方文档：https://www.volcengine.com/docs/84313/1960537?lang=zh

先帮我评估使用这个Python SDK是否可以完成：
1. Collection管理（分页查询、新增、详情、删除）
2. 向量存储（分页查询、新增、详情、删除）
3. 向量检索（按照文本查询、按照向量数组查询、按照ID查询）

先帮我评估和分析是否能够实现我上述的要求，不要直接改代码

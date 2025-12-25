我认为metadata应该统一规则，例如：针对不同的 source_type，对应的模型有所差异，后续也可以自由的进行调整和扩展：

## 加载文档

1. type=metadata的元数据部分

 - id：唯一主键，UUID
 - doc_id：原始文件ID，UUID
 - doc_name：原始文件名称，字符串
 - doc_category：文件类型，字符串（参考 file_type 模型中存在的文件类型编码）
 - doc_size：文件大小
 - timestamp：文档生成时间戳
 - loading: 加载器数据部分，是一个JSON对象，包含下面字段对象
  - loading_code：加载器编码
  - loading_name：加载器名称
  - loading_params：加载器参数，是一个JSON对象，传入参数或默认参数
  - loading_duration：加载耗时

2. type=document的元数据部分

 - document_id：加载文件ID，，格式：{id}_{从1自增}
 - content：文件块的原始内容
 - word_count：文件字符总数，整数

## 切块文档

1. type=metadata的元数据部分

 - id：唯一主键，UUID
 - doc_id：原始文件ID，来源于加载文档的 doc_id
 - doc_name：原始文件名称，字符串
 - doc_category：文件类型，字符串（参考 file_type 模型中存在的文件类型编码）
 - doc_size：文件大小
 - timestamp：文档生成时间戳
 - chunk: 切块器数据部分，是一个JSON对象，包含下面字段对象
  - chunk_code：切块器编码
  - chunk_name：切块器名称
  - chunk_params：切块器参数，传入参数或默认参数
  - chunk_duration：切块耗时
  - total：总切块数

2. type=chunk的元数据部分

 - chunk_id：切块ID，格式：{id}_{从1自增}
 - content：文件块的原始内容
 - word_count：文件字符总数，整数
 - schema：动态元数据字段，基于不同文件类型配置的schema配置规则生成的（这部分可以作为TODO实现，后续补充），是一个JSON对象

## 嵌入文档

1. type=metadata的元数据部分

 - id：唯一主键，UUID
 - doc_id：原始文件ID，来源于加载文档的 doc_id
 - doc_name：原始文件名称，字符串
 - doc_category：文件类型，字符串（参考 file_type 模型中存在的文件类型编码）
 - doc_size：文件大小
 - timestamp：文档生成时间戳
 - embedding: 嵌入数据部分，是一个JSON对象，包含下面字段对象
  - provier_code：嵌入服务提供商编码
  - provider_name：嵌入服务提供商名称
  - embedding_model：嵌入模型编码
  - embedding_model_name：嵌入模型名称
  - embedding_params：嵌入参数，传入参数或默认参数
  - embedding_duration：嵌入耗时
  - total：总嵌入分块数

2. type=embedding的元数据部分

 - embedding_id：嵌入ID，格式：{id}_{从1自增}
 - content：文件块的原始内容
 - word_count：文件字符总数，整数
 - schema：动态元数据字段，是一个JSON对象，从切块文档的对应切块的 schema 复制而来


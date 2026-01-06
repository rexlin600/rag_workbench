-- 更新 Milvus (Zilliz) 向量数据库的参数配置
-- 根据官方文档调整：https://milvus.io/docs/zh/create-collection.md

UPDATE `vector_database`
SET `parameters` = '[
  {
    "name": "dimension",
    "type": "number",
    "label": "向量维度",
    "widget": "select",
    "default": 768,
    "options": [
      {"label": "384 (MiniLM)", "value": 384},
      {"label": "512", "value": 512},
      {"label": "768 (Base)", "value": 768},
      {"label": "1024 (Large)", "value": 1024},
      {"label": "1536 (OpenAI)", "value": 1536},
      {"label": "2048", "value": 2048},
      {"label": "3072 (text-embedding-3)", "value": 3072},
      {"label": "32768 (最大值)", "value": 32768}
    ],
    "required": true,
    "description": "向量维度，必须与嵌入模型的输出维度一致。范围：1-32768"
  },
  {
    "name": "metric_type",
    "type": "string",
    "label": "距离度量类型",
    "widget": "select",
    "default": "COSINE",
    "options": [
      {
        "label": "COSINE (余弦相似度)",
        "value": "COSINE"
      },
      {
        "label": "L2 (欧氏距离)",
        "value": "L2"
      },
      {
        "label": "IP (内积)",
        "value": "IP"
      }
    ],
    "required": true,
    "description": "向量距离度量方式，影响搜索结果的相关性计算"
  },
  {
    "name": "index_type",
    "type": "string",
    "label": "索引类型",
    "widget": "select",
    "default": "AUTOINDEX",
    "options": [
      {
        "label": "AUTOINDEX (自动选择，推荐)",
        "value": "AUTOINDEX"
      },
      {
        "label": "HNSW (高性能)",
        "value": "HNSW"
      },
      {
        "label": "IVF_FLAT (高召回率)",
        "value": "IVF_FLAT"
      },
      {
        "label": "IVF_SQ8 (内存优化)",
        "value": "IVF_SQ8"
      },
      {
        "label": "IVF_PQ (高压缩)",
        "value": "IVF_PQ"
      },
      {
        "label": "FLAT (精确搜索)",
        "value": "FLAT"
      },
      {
        "label": "HNSW_SQ (HNSW + 标量量化)",
        "value": "HNSW_SQ"
      },
      {
        "label": "HNSW_PQ (HNSW + 乘积量化)",
        "value": "HNSW_PQ"
      },
      {
        "label": "SCANN (可扩展近邻)",
        "value": "SCANN"
      },
      {
        "label": "DISKANN (磁盘索引)",
        "value": "DISKANN"
      }
    ],
    "required": true,
    "description": "索引类型决定了查询性能和资源消耗。AUTOINDEX 适合大多数场景"
  },
  {
    "name": "consistency_level",
    "type": "string",
    "label": "一致性级别",
    "widget": "select",
    "default": "Bounded",
    "options": [
      {
        "label": "Strong (强一致性)",
        "value": "Strong"
      },
      {
        "label": "Bounded (有界一致性，推荐)",
        "value": "Bounded"
      },
      {
        "label": "Session (会话一致性)",
        "value": "Session"
      },
      {
        "label": "Eventually (最终一致性)",
        "value": "Eventually"
      }
    ],
    "required": false,
    "description": "数据一致性级别，影响查询结果的实时性和性能"
  },
  {
    "name": "enable_mmap",
    "type": "boolean",
    "label": "启用内存映射",
    "widget": "select",
    "default": true,
    "options": [
      {"label": "启用 (推荐)", "value": true},
      {"label": "禁用", "value": false}
    ],
    "required": false,
    "description": "启用 mmap 可显著降低内存占用，允许存储更大量数据"
  },
  {
    "name": "num_shards",
    "type": "number",
    "label": "分片数量",
    "widget": "select",
    "default": 1,
    "options": [
      {"label": "1 (默认)", "value": 1},
      {"label": "2", "value": 2},
      {"label": "4", "value": 4},
      {"label": "8", "value": 8},
      {"label": "16", "value": 16}
    ],
    "required": false,
    "description": "分片数量。建议：每 2 亿实体或每 100GB 数据设置一个分片"
  },
  {
    "name": "enable_dynamic_field",
    "type": "boolean",
    "label": "启用动态字段",
    "widget": "select",
    "default": true,
    "options": [
      {"label": "启用 (推荐)", "value": true},
      {"label": "禁用", "value": false}
    ],
    "required": false,
    "description": "启用后可插入任意动态字段，动态字段保存在 $meta 字段中"
  },
  {
    "name": "collection.ttl.seconds",
    "type": "number",
    "label": "数据过期时间 (TTL, 秒)",
    "widget": "select",
    "default": 0,
    "options": [
      {"label": "永不过期 (默认)", "value": 0},
      {"label": "1 天 (86400秒)", "value": 86400},
      {"label": "7 天 (604800秒)", "value": 604800},
      {"label": "30 天 (2592000秒)", "value": 2592000},
      {"label": "90 天 (7776000秒)", "value": 7776000}
    ],
    "required": false,
    "description": "集合中数据的存活时间。到期后数据将被自动删除，适合临时数据场景"
  }
]'
WHERE `provider` = 'Zilliz' AND `vector_db_name` = 'Milvus';

-- 同时更新 milvus_standalone 配置
UPDATE `vector_database`
SET `parameters` = '[
  {
    "name": "host",
    "type": "string",
    "label": "服务器地址",
    "value": "localhost",
    "default": "localhost",
    "required": true,
    "description": "Milvus 服务器地址，Docker 部署默认为 localhost",
    "placeholder": "localhost"
  },
  {
    "name": "port",
    "type": "number",
    "label": "服务端口",
    "value": 19530,
    "default": 19530,
    "required": true,
    "description": "Milvus gRPC 端口，默认 19530",
    "placeholder": "19530"
  },
  {
    "name": "user",
    "type": "string",
    "label": "用户名",
    "value": "",
    "default": "",
    "required": false,
    "description": "Milvus 用户名（可选）",
    "placeholder": "留空表示不使用认证"
  },
  {
    "name": "password",
    "type": "password",
    "label": "密码",
    "value": "",
    "default": "",
    "required": false,
    "description": "Milvus 密码（可选）",
    "placeholder": "留空表示不使用认证"
  },
  {
    "name": "dimension",
    "type": "number",
    "label": "向量维度",
    "widget": "select",
    "default": 768,
    "options": [
      {"label": "384 (MiniLM)", "value": 384},
      {"label": "512", "value": 512},
      {"label": "768 (Base)", "value": 768},
      {"label": "1024 (Large)", "value": 1024},
      {"label": "1536 (OpenAI)", "value": 1536},
      {"label": "2048", "value": 2048},
      {"label": "3072 (text-embedding-3)", "value": 3072},
      {"label": "32768 (最大值)", "value": 32768}
    ],
    "required": true,
    "description": "向量维度，必须与嵌入模型的输出维度一致。范围：1-32768"
  },
  {
    "name": "metric_type",
    "type": "string",
    "label": "距离度量类型",
    "widget": "select",
    "default": "COSINE",
    "options": [
      {
        "label": "COSINE (余弦相似度)",
        "value": "COSINE"
      },
      {
        "label": "L2 (欧氏距离)",
        "value": "L2"
      },
      {
        "label": "IP (内积)",
        "value": "IP"
      }
    ],
    "required": true,
    "description": "向量距离度量方式，影响搜索结果的相关性计算"
  },
  {
    "name": "index_type",
    "type": "select",
    "label": "索引类型",
    "value": "AUTOINDEX",
    "default": "AUTOINDEX",
    "options": [
      {
        "label": "AUTOINDEX (自动选择，推荐)",
        "value": "AUTOINDEX"
      },
      {
        "label": "HNSW (推荐/高性能)",
        "value": "HNSW"
      },
      {
        "label": "IVF_FLAT (大数据量)",
        "value": "IVF_FLAT"
      },
      {
        "label": "IVF_SQ8 (压缩/节省内存)",
        "value": "IVF_SQ8"
      },
      {
        "label": "IVF_PQ (高压缩)",
        "value": "IVF_PQ"
      },
      {
        "label": "FLAT (精准/小数据量)",
        "value": "FLAT"
      }
    ],
    "required": false,
    "description": "向量索引类型。AUTOINDEX 适合大多数场景，HNSW 适合高性能需求"
  },
  {
    "name": "consistency_level",
    "type": "string",
    "label": "一致性级别",
    "widget": "select",
    "default": "Bounded",
    "options": [
      {
        "label": "Strong (强一致性)",
        "value": "Strong"
      },
      {
        "label": "Bounded (有界一致性，推荐)",
        "value": "Bounded"
      },
      {
        "label": "Session (会话一致性)",
        "value": "Session"
      },
      {
        "label": "Eventually (最终一致性)",
        "value": "Eventually"
      }
    ],
    "required": false,
    "description": "数据一致性级别，影响查询结果的实时性和性能"
  },
  {
    "name": "enable_mmap",
    "type": "boolean",
    "label": "启用内存映射",
    "widget": "select",
    "default": true,
    "options": [
      {"label": "启用 (推荐)", "value": true},
      {"label": "禁用", "value": false}
    ],
    "required": false,
    "description": "启用 mmap 可显著降低内存占用，允许存储更大量数据"
  },
  {
    "name": "num_shards",
    "type": "number",
    "label": "分片数量",
    "widget": "select",
    "default": 1,
    "options": [
      {"label": "1 (默认)", "value": 1},
      {"label": "2", "value": 2},
      {"label": "4", "value": 4},
      {"label": "8", "value": 8},
      {"label": "16", "value": 16}
    ],
    "required": false,
    "description": "分片数量。建议：每 2 亿实体或每 100GB 数据设置一个分片"
  },
  {
    "name": "enable_dynamic_field",
    "type": "boolean",
    "label": "启用动态字段",
    "widget": "select",
    "default": true,
    "options": [
      {"label": "启用 (推荐)", "value": true},
      {"label": "禁用", "value": false}
    ],
    "required": false,
    "description": "启用后可插入任意动态字段，动态字段保存在 $meta 字段中"
  }
]'
WHERE `provider` = 'milvus' AND `vector_db_name` = 'milvus_standalone';

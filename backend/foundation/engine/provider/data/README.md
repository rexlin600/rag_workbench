# 模型目录数据

本目录是「新增模型配置」页面的数据源：前端通过 `GET /api/v1/models/providers`
拿到厂商定义与内置模型清单，实现「选服务商 → 自动带出 Base URL / 文档地址 →
选模型 → 自动带出上下文窗口 / 最大输出 / 视觉与思考能力 / 向量维度」的级联体验。

| 文件 | 内容 |
| --- | --- |
| `providers.json` | 厂商定义：名称、官方平台地址、按模型类型的默认 Base URL、认证方式、默认环境变量名、能力声明（capabilities）、额外字段（如 Azure 的 api_version） |
| `models.generated.json` | 模型目录：210 条对话、38 条嵌入、16 条重排序、14 条语音识别（有 id 且未弃用的口径），含上下文窗口、最大输出 Tokens、输入模态、维度、价格与官方文档出处 |
| `icons/*.svg` | 厂商与场景图标；接口 `/api/v1/models/providers/{id}/icon` 以 SVG 返回。厂商优先专属 SVG；无专属资产的向量库、图数据库、对象存储和解析服务按 capability 使用类别 SVG，未知标识才回退 `generic.svg` |

目录为独立维护的评审快照（底稿经多轮人工核对重整），数据依据的
分层口径见下节「目录维护」。

### 图标来源（2026-10 补齐批次）

主流模型厂商之外，infra / 搜索类厂商为后补，出处如下，替换时保持
单文件 ≤4KB、24×24 viewBox、品牌色填充：

- `milvus` `huggingface` `brave` `searxng` `postgresql`（另存别名 `pgvector`）：
  [Simple Icons CDN](https://simpleicons.org)（品牌色版本，CC0）；
- `tavily`：tavily.com 官方 mark（`/logos/tavily-mark-black.svg`）；
- `serpapi`：serpapi.com 官方 favicon（渐变瓷片标）；
- `bing`：serpapi.com 站内 Bing 图标，白色改 Bing 品牌青 `#008373`；
- `dashvector`：无官方矢量标，按本目录图标风格手绘字标（阿里橙瓷片）。

## 能力声明（capabilities）

`providers.json` 的厂商条目可携带 `capabilities` 数组（显式补充能力）。厂商总能力
= `model_types` 推导（chat→llm、embedding、rerank、vllm→vision、asr→asr）∪ `capabilities`，同步时写入
`sync_provider_profile.capabilities`，是「配置 ↔ 凭据」绑定兼容性校验的唯一规则来源：

- 模型厂商通常不需要 `capabilities`（能力由 `model_types` 推导，如 deepseek 只有 llm）；
- 兼营搜索的模型厂商（zhipu / aliyun）补充 `["websearch"]`；
- 图数据库、对象存储和解析服务以 `graph`、`storage`、`parsing` 声明；它们同样
  会进入凭据库的「场景 → 厂商」筛选，不得只在各自的引擎目录中维护；
- infra 厂商（dashvector / milvus / pgvector / tavily / serpapi / bing / huggingface）
  不在模型目录里，`model_types` 为空、能力完全由 `capabilities` 声明，
  属本仓库自维护条目——任何再生成或批量更新都必须对这批条目合并保留，
  且不得以聚合目录数据直接覆盖。

## 图标管理

图标以本目录的 SVG 为唯一资产来源，前端不可自行猜测文件名或品牌色。模型厂商
使用其 slug 对应的专属 SVG；基础设施厂商没有专属资产时，目录服务会依据
`vector`、`graph`、`storage`、`parsing` 能力映射到类别图标。新增厂商应优先补充
官方 SVG；未补齐前必须声明 capability，确保界面仍显示语义正确的受控图标。

## 目录维护

目录作为经过评审的静态快照随代码维护，不在仓库中保留临时同步脚本。

**依据分层**（真实性与完整性各取所长）：

1. **厂商官方文档 = 权威依据**：模型存在性、参数（窗口 / 输出上限 / 维度 /
   模态）与价格有冲突时一律以此为准；条目 `source` 逐条指向核对出处，
   **无出处不合入**。
2. **聚合目录（models.dev 等）= 完整性对照**：仅用于发现遗漏与差异，发现后
   回到厂商文档人工裁决，不直接转录聚合数据。
3. **转售渠道（OpenRouter 等）双出处**：价格以渠道文档 / 定价接口为准，
   模型能力以原厂文档为准。

**更新流程**（AI Agent 出稿、人工评审合入）：

1. 按厂商分批核对，优先走机器可核通道（厂商 `/v1/models`、定价接口），
   无法机读时再抓取官方文档页。
2. 产出带逐字段出处链接的结构化 diff：补价格 / 参数缺口、修订过期数字。
3. 在评审中确认 Provider ID、模型类型、能力数字和来源链接，避免未经核对的批量覆盖。

改动后运行数据质量门槛与目录单测（source 必填、口径合法、覆盖率棘轮）：

```bash
cd backend && PYTHONPATH=.. .venv/bin/python -m pytest tests/foundation/domains/ai_config/model_catalog -q
```

## 数据边界

- 目录只提供"选择与预填"的元数据，运行时行为仍由 `engine/llm`、`engine/embed`、
  `engine/rerank` 按 OpenAI 兼容协议调用；API Key 一律经凭据体系解析
  （credential_id → ai_credentials，或配置行 api_key_cipher），环境变量不是密钥来源。
- 目录未覆盖的模型可直接手填：模型名输入框支持自由输入，未命中目录时一切手动。

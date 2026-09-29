# 模型目录数据

本目录是「新增模型配置」页面的数据源：前端通过 `GET /api/v1/models/providers`
拿到厂商定义与内置模型清单，实现「选服务商 → 自动带出 Base URL / 文档地址 →
选模型 → 自动带出上下文窗口 / 最大输出 / 视觉与思考能力 / 向量维度」的级联体验。

| 文件 | 内容 |
| --- | --- |
| `providers.json` | 厂商定义：名称、官方平台地址、按模型类型的默认 Base URL、认证方式、默认环境变量名、额外字段（如 Azure 的 api_version） |
| `models.generated.json` | 模型目录：264 条对话、48 条嵌入、16 条重排序等，含上下文窗口、最大输出 Tokens、输入模态、维度、价格与官方文档出处 |
| `icons/*.svg` | 厂商标识（接口 `/api/v1/models/providers/{id}/icon` 以 SVG 返回） |

初始数据抽取自 [Tencent/WeKnora](https://github.com/Tencent/WeKnora)
（`internal/models/providers` 与 `internal/models/catalog/data`，Apache-2.0），
已按需求剔除 WeKnora 云服务（weknoracloud）。WeKnora 的目录本身由其维护者
对照 models.dev 与各厂商官方文档评审更新，因此复用其目录即可覆盖主流厂商。

## 未来厂商模型更新了怎么办

不需要去翻官方文档，两条通道（见 `scripts/sync_model_catalog.py`）：

1. **从 WeKnora 再生成（推荐）** —— WeKnora 升级目录后一键同步：

   ```bash
   git clone --depth 1 https://github.com/Tencent/WeKnora.git /tmp/WeKnora
   python scripts/sync_model_catalog.py from-weknora /tmp/WeKnora
   ```

2. **对比 models.dev** —— 开源模型元数据聚合（WeKnora 同源），可快速核对
   上下文窗口 / 最大输出的变化并发现新模型：

   ```bash
   python scripts/sync_model_catalog.py check-models-dev            # 只报告
   python scripts/sync_model_catalog.py check-models-dev --update   # 合并写入
   ```

改动后运行单测确认：

```bash
cd src/rag_workbench && PYTHONPATH=.. .venv/bin/python -m pytest tests/services/model_catalog -q
```

## 数据边界

- 目录只提供"选择与预填"的元数据，运行时行为仍由 `engine/llm`、`engine/embed`、
  `engine/rerank` 按 OpenAI 兼容协议调用；`api_key_env` 留空时由
  `engine/llm/factory.py` 的 `_PROVIDER_ENV_DEFAULTS` 按厂商自动推断（与目录保持一致）。
- 目录未覆盖的模型可直接手填：模型名输入框支持自由输入，未命中目录时一切手动。

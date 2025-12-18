# 示例文档目录

本目录包含各种文件类型的示例文档，用于测试 RAG Workbench 的文档加载功能。

## 目录结构

```
example-docs/
├── csv/              # CSV 文件示例
│   ├── sample_data.csv
│   └── products.csv
├── txt/              # 纯文本文件示例
│   ├── sample_text.txt
│   └── readme.txt
├── markdown/         # Markdown 文件示例
│   ├── getting_started.md
│   └── api_reference.md
├── yaml/             # YAML 配置文件示例
│   ├── config.yaml
│   └── loader_config.yaml
├── properties/       # Properties 配置文件示例
│   └── application.properties
├── log/              # 日志文件示例
│   └── application.log
├── env/              # 环境变量文件示例
│   └── .env.example
└── README.md         # 本文件
```

## 支持的文件类型

### CSV 文件 (.csv)
- **示例文件**: `csv/sample_data.csv`, `csv/products.csv`
- **适用加载器**: `csv_loader`
- **特点**: 结构化数据，支持指定列作为内容或元数据

### 文本文件 (.txt)
- **示例文件**: `txt/sample_text.txt`, `txt/readme.txt`
- **适用加载器**: `text_loader`
- **特点**: 纯文本内容，支持自定义编码

### Markdown 文件 (.md, .markdown)
- **示例文件**: `markdown/getting_started.md`, `markdown/api_reference.md`
- **适用加载器**: `unstructured_markdown`, `text_loader_markdown`
- **特点**: 支持 Markdown 语法，可提取结构化元素

### YAML 文件 (.yaml, .yml)
- **示例文件**: `yaml/config.yaml`, `yaml/loader_config.yaml`
- **适用加载器**: `text_loader_yaml`
- **特点**: 配置文件格式，支持嵌套结构

### Properties 文件 (.properties, .props)
- **示例文件**: `properties/application.properties`
- **适用加载器**: `text_loader_properties`
- **特点**: 键值对配置格式

### 日志文件 (.log)
- **示例文件**: `log/application.log`
- **适用加载器**: `text_loader_log`
- **特点**: 时间戳和日志级别信息

### 环境变量文件 (.env)
- **示例文件**: `env/.env.example`
- **适用加载器**: `text_loader_env`
- **特点**: 环境变量配置格式

## 使用方法

1. **在文档加载页面选择文件**
   - 进入 "功能调试" -> "文档加载"
   - 点击上传按钮，选择对应类型的示例文件

2. **选择对应的加载器**
   - CSV 文件选择 `csv_loader`
   - 文本文件选择 `text_loader`
   - Markdown 文件选择 `unstructured_markdown` 或 `text_loader_markdown`
   - 其他文本类型选择对应的 `text_loader_*` 加载器

3. **配置加载器参数**
   - 根据需要调整编码、分隔符等参数
   - 对于 CSV，可以指定内容列和元数据列

4. **选择切分策略**
   - 根据文档特点选择合适的切分策略
   - 配置切分参数（如块大小、重叠大小等）

5. **开始加载**
   - 点击"开始加载"按钮
   - 查看加载结果和生成的文档块

## 注意事项

- 所有示例文件均为 UTF-8 编码
- CSV 文件使用逗号作为分隔符
- Markdown 文件遵循标准 Markdown 语法
- YAML 文件需要注意缩进格式
- 日志文件包含时间戳和日志级别信息

## 扩展

如果需要添加新的示例文件：

1. 根据文件类型放入对应的子目录
2. 确保文件编码为 UTF-8
3. 文件名使用有意义的名称
4. 更新本 README 文件说明新文件用途

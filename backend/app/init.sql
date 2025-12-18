-- ============================================================================
-- 完整数据库初始化脚本 (Unified Schema 版)
-- 包含：file_types, document_loaders, chunking_strategies
-- ============================================================================

-- 1. 清空旧数据
SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE TABLE `document_loaders`;
TRUNCATE TABLE `file_types`;
TRUNCATE TABLE `chunking_strategies`;
SET FOREIGN_KEY_CHECKS = 1;

-- ============================================================================
-- A. 初始化文件类型 (file_types) - 共16种
-- ============================================================================
INSERT INTO `file_types` (`type_code`, `display_name`, `extensions`, `sort_order`) VALUES
('txt',        '纯文本文件',        '[\".txt\"]', 1),
('csv',        'CSV表格文件',       '[\".csv\"]', 2),
('excel',      'Excel表格文件',     '[\".xlsx\", \".xls\"]', 3),
('json',       'JSON数据文件',      '[\".json\"]', 4),
('jsonl',      'JSON Lines文件',    '[\".jsonl\", \".ndjson\"]', 5),
('markdown',   'Markdown文档',      '[\".md\", \".markdown\"]', 6),
('xml',        'XML文档',           '[\".xml\"]', 7),
('yaml',       'YAML配置文件',      '[\".yaml\", \".yml\"]', 8),
('toml',       'TOML配置文件',      '[\".toml\"]', 9),
('properties', 'Properties配置文件','[\".properties\"]', 10),
('log',        '日志文件',          '[\".log\"]', 11),
('env',        '环境变量文件',      '[\".env\"]', 12),
('pdf',        'PDF文档',           '[\".pdf\"]', 13),
('rtf',        '富文本格式',        '[\".rtf\"]', 14),
('docx',       'Word文档',          '[\".docx\", \".doc\"]', 15),
('pptx',       'PowerPoint演示文稿','[\".pptx\", \".ppt\"]', 16);

-- ============================================================================
-- B. 初始化文档加载器 (document_loaders)
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. TXT 纯文本
-- ----------------------------------------------------------------------------
INSERT INTO `document_loaders` (`loader_code`, `file_type_code`, `display_name`, `description`, `class_path`, `is_enable`, `supported_splitters`, `parameters`) VALUES
('text_loader', 'txt', 'TextLoader', 'LangChain通用文本加载器，自动检测编码', 'langchain_community.document_loaders.TextLoader', 1,
 '["recursive_character", "character", "token"]',
 '[
   {"name": "encoding", "label": "文件编码", "type": "string", "widget": "select", "default": "utf-8", "options": [{"label": "UTF-8", "value": "utf-8"}, {"label": "GBK", "value": "gbk"}, {"label": "ASCII", "value": "ascii"}]},
   {"name": "autodetect_encoding", "label": "自动检测编码", "type": "boolean", "widget": "switch", "default": true}
 ]');

-- ----------------------------------------------------------------------------
-- 2. CSV 表格
-- ----------------------------------------------------------------------------
INSERT INTO `document_loaders` (`loader_code`, `file_type_code`, `display_name`, `description`, `class_path`, `is_enable`, `supported_splitters`, `parameters`) VALUES
('csv_loader', 'csv', 'CSVLoader', 'LangChain CSV加载器，每行作为独立文档', 'langchain_community.document_loaders.CSVLoader', 1,
 '["no_split"]',
 '[
   {"name": "encoding", "label": "文件编码", "type": "string", "widget": "select", "default": "utf-8", "options": [{"label": "UTF-8", "value": "utf-8"}, {"label": "GBK", "value": "gbk"}]},
   {"name": "csv_args", "label": "CSV参数", "type": "object", "widget": "group", "children": [
     {"name": "delimiter", "label": "分隔符", "type": "string", "widget": "input", "default": ",", "props": {"placeholder": "默认为逗号"}},
     {"name": "quotechar", "label": "引用符", "type": "string", "widget": "input", "default": "\\"", "props": {"maxLength": 1}}
   ]}
 ]'),
('pandas_csv', 'csv', 'Pandas CSV Reader', 'Pandas读取CSV，支持复杂格式', 'pandas.read_csv', 0,
 '["no_split"]',
 '[
   {"name": "encoding", "label": "文件编码", "type": "string", "widget": "select", "default": "utf-8", "options": [{"label": "UTF-8", "value": "utf-8"}, {"label": "GBK", "value": "gbk"}]},
   {"name": "sep", "label": "分隔符", "type": "string", "widget": "input", "default": ","},
   {"name": "quotechar", "label": "引用符", "type": "string", "widget": "input", "default": "\\""}
 ]');

-- ----------------------------------------------------------------------------
-- 3. Excel 表格
-- ----------------------------------------------------------------------------
INSERT INTO `document_loaders` (`loader_code`, `file_type_code`, `display_name`, `description`, `class_path`, `is_enable`, `supported_splitters`, `parameters`) VALUES
('unstructured_excel', 'excel', 'UnstructuredExcel', '智能识别Excel结构', 'langchain_community.document_loaders.UnstructuredExcelLoader', 0,
 '["recursive_character", "character"]',
 '[
   {"name": "mode", "label": "加载模式", "type": "string", "widget": "select", "default": "elements", "options": [{"label": "按元素 (Elements)", "value": "elements"}, {"label": "单文档 (Single)", "value": "single"}]}
 ]'),
('openpyxl_excel', 'excel', 'OpenPyXL', '直接读取Excel，保留格式', 'openpyxl.load_workbook', 0,
 '["recursive_character", "character"]',
 '[
   {"name": "read_only", "label": "只读模式", "type": "boolean", "widget": "switch", "default": true},
   {"name": "data_only", "label": "只读数值", "type": "boolean", "widget": "switch", "default": false, "props": {"helper": "开启后不读取公式，只读取计算结果"}}
 ]'),
('pandas_excel', 'excel', 'Pandas Excel', 'Pandas读取Excel，支持多sheet', 'pandas.read_excel', 0,
 '["recursive_character"]',
 '[
   {"name": "sheet_name", "label": "Sheet名称", "type": "string", "widget": "input", "default": null, "props": {"placeholder": "留空读取所有Sheet"}}
 ]');

-- ----------------------------------------------------------------------------
-- 4. JSON 数据
-- ----------------------------------------------------------------------------
INSERT INTO `document_loaders` (`loader_code`, `file_type_code`, `display_name`, `description`, `class_path`, `is_enable`, `supported_splitters`, `parameters`) VALUES
('json_loader', 'json', 'JSONLoader', '支持jq查询提取JSON内容', 'langchain_community.document_loaders.JSONLoader', 0,
 '["recursive_character", "character"]',
 '[
   {"name": "jq_schema", "label": "jq查询语句", "type": "string", "widget": "input", "default": ".", "props": {"placeholder": "例如: .messages[].content"}},
   {"name": "text_content", "label": "纯文本处理", "type": "boolean", "widget": "switch", "default": false}
 ]'),
('python_json', 'json', 'Python JSON', 'Python标准库JSON解析', 'json.load', 0,
 '["recursive_character", "character"]',
 '[]'); -- 无参数

-- ----------------------------------------------------------------------------
-- 5. JSONL 数据
-- ----------------------------------------------------------------------------
INSERT INTO `document_loaders` (`loader_code`, `file_type_code`, `display_name`, `description`, `class_path`, `is_enable`, `supported_splitters`, `parameters`) VALUES
('jsonl_loader', 'jsonl', 'JSONLinesLoader', '每行一个JSON对象', 'langchain_community.document_loaders.JSONLoader', 0,
 '["recursive_character", "character"]',
 '[
   {"name": "jq_schema", "label": "jq查询语句", "type": "string", "widget": "input", "default": "."},
   {"name": "json_lines", "label": "JSONL模式", "type": "boolean", "widget": "switch", "default": true, "props": {"disabled": true}}
 ]');

-- ----------------------------------------------------------------------------
-- 6. Markdown 文档
-- ----------------------------------------------------------------------------
INSERT INTO `document_loaders` (`loader_code`, `file_type_code`, `display_name`, `description`, `class_path`, `is_enable`, `supported_splitters`, `parameters`) VALUES
('text_loader_markdown', 'markdown', 'TextLoader (Markdown)', '保留原始Markdown格式', 'langchain_community.document_loaders.TextLoader', 1,
 '["markdown_header", "recursive_character", "character", "token"]',
 '[
   {"name": "encoding", "label": "文件编码", "type": "string", "widget": "select", "default": "utf-8", "options": [{"label": "UTF-8", "value": "utf-8"}]},
   {"name": "autodetect_encoding", "label": "自动检测编码", "type": "boolean", "widget": "switch", "default": true}
 ]'),
('unstructured_markdown', 'markdown', 'UnstructuredMarkdown', '智能Markdown结构识别', 'langchain_community.document_loaders.UnstructuredMarkdownLoader', 1,
 '["recursive_character", "character", "token"]',
 '[
   {"name": "mode", "label": "加载模式", "type": "string", "widget": "select", "default": "single", "options": [{"label": "单文档", "value": "single"}, {"label": "按元素", "value": "elements"}]},
   {"name": "unstructured_kwargs", "label": "解析配置", "type": "object", "widget": "group", "children": [
      {"name": "strategy", "label": "策略", "type": "string", "widget": "select", "default": "fast", "options": [{"label": "快速", "value": "fast"}, {"label": "高精度", "value": "hi_res"}]}
   ]}
 ]');

-- ----------------------------------------------------------------------------
-- 7. XML 文档
-- ----------------------------------------------------------------------------
INSERT INTO `document_loaders` (`loader_code`, `file_type_code`, `display_name`, `description`, `class_path`, `is_enable`, `supported_splitters`, `parameters`) VALUES
('unstructured_xml', 'xml', 'UnstructuredXML', 'Unstructured XML加载器', 'langchain_community.document_loaders.UnstructuredXMLLoader', 0,
 '["recursive_character", "character", "token"]',
 '[{"name": "mode", "label": "加载模式", "type": "string", "widget": "select", "default": "elements", "options": [{"label": "按元素", "value": "elements"}, {"label": "单文档", "value": "single"}]}]'),
('lxml_etree', 'xml', 'lxml', '高性能XML解析', 'lxml.etree.parse', 0,
 '["recursive_character", "character", "token"]', '[]'),
('beautifulsoup_xml', 'xml', 'BeautifulSoup', '容错性强的XML解析', 'bs4.BeautifulSoup', 0,
 '["recursive_character", "character", "token"]',
 '[{"name": "features", "label": "解析器特性", "type": "string", "widget": "input", "default": "xml"}]');

-- ----------------------------------------------------------------------------
-- 8. YAML / 9. TOML / 10. Properties / 11. Log / 12. Env
-- ----------------------------------------------------------------------------
INSERT INTO `document_loaders` (`loader_code`, `file_type_code`, `display_name`, `description`, `class_path`, `is_enable`, `supported_splitters`, `parameters`) VALUES
('text_loader_yaml', 'yaml', 'TextLoader (YAML)', '文本方式加载YAML', 'langchain_community.document_loaders.TextLoader', 0,
 '["recursive_character", "character"]',
 '[{"name": "encoding", "label": "编码", "type": "string", "widget": "select", "default": "utf-8", "options": [{"label": "UTF-8", "value": "utf-8"}]}]'),
('pyyaml', 'yaml', 'PyYAML', 'Python标准YAML解析', 'yaml.safe_load', 0,
 '["recursive_character", "character"]', '[]'),

('toml_loader', 'toml', 'TomlLoader', 'LangChain TOML加载器', 'langchain_community.document_loaders.TomlLoader', 0,
 '["recursive_character", "token"]', '[]'),
('tomli', 'toml', 'Tomli', 'Python TOML解析器', 'tomllib.load', 0,
 '["recursive_character", "token"]', '[]'),

('text_loader_properties', 'properties', 'TextLoader (Properties)', '文本方式加载', 'langchain_community.document_loaders.TextLoader', 0,
 '["recursive_character", "character"]',
 '[{"name": "encoding", "label": "编码", "type": "string", "widget": "select", "default": "utf-8", "options": [{"label": "UTF-8", "value": "utf-8"}]}]'),
('jproperties', 'properties', 'jProperties', 'Java Properties解析', 'jproperties.Properties', 0,
 '["recursive_character", "token"]', '[]'),

('text_loader_log', 'log', 'TextLoader (Log)', '文本方式加载日志', 'langchain_community.document_loaders.TextLoader', 0,
 '["recursive_character", "token"]',
 '[{"name": "encoding", "label": "编码", "type": "string", "widget": "select", "default": "utf-8", "options": [{"label": "UTF-8", "value": "utf-8"}]}]'),

('text_loader_env', 'env', 'TextLoader (Env)', '文本方式加载环境变量', 'langchain_community.document_loaders.TextLoader', 0,
 '["recursive_character", "token"]',
 '[{"name": "encoding", "label": "编码", "type": "string", "widget": "select", "default": "utf-8", "options": [{"label": "UTF-8", "value": "utf-8"}]}]'),
('python_dotenv', 'env', 'Python-dotenv', 'Dotenv解析', 'dotenv.dotenv_values', 0,
 '["recursive_character", "token"]', '[]');

-- ----------------------------------------------------------------------------
-- 13. PDF 文档
-- ----------------------------------------------------------------------------
INSERT INTO `document_loaders` (`loader_code`, `file_type_code`, `display_name`, `description`, `class_path`, `is_enable`, `supported_splitters`, `parameters`) VALUES
('pymupdf_loader', 'pdf', 'PyMuPDF', '快速PDF加载器，按页提取', 'langchain_community.document_loaders.PyMuPDFLoader', 1,
 '["recursive_character", "character", "token"]',
 '[{"name": "extract_images", "label": "提取图片", "type": "boolean", "widget": "switch", "default": false}]'),
('pdfplumber_loader', 'pdf', 'PDFPlumber', '高精度PDF解析，支持表格', 'pdfplumber.open', 0,
 '["recursive_character", "character", "token"]', '[]'),
('pypdf2_loader', 'pdf', 'PyPDF2', '纯Python PDF解析', 'PyPDF2.PdfReader', 0,
 '["recursive_character", "character", "token"]', '[]'),
('pdfminer_loader', 'pdf', 'PDFMiner', '详细布局分析', 'pdfminer.high_level.extract_text', 0,
 '["recursive_character", "character", "token"]', '[]'),
('unstructured_pdf', 'pdf', 'UnstructuredPDF', '智能PDF结构识别', 'langchain_community.document_loaders.UnstructuredPDFLoader', 0,
 '["recursive_character", "character", "token"]',
 '[{"name": "mode", "label": "加载模式", "type": "string", "widget": "select", "default": "elements", "options": [{"label": "按元素", "value": "elements"}, {"label": "单文档", "value": "single"}]}]');

-- ----------------------------------------------------------------------------
-- 14. RTF / 15. Word / 16. PPT
-- ----------------------------------------------------------------------------
INSERT INTO `document_loaders` (`loader_code`, `file_type_code`, `display_name`, `description`, `class_path`, `is_enable`, `supported_splitters`, `parameters`) VALUES
('unstructured_rtf', 'rtf', 'UnstructuredRTF', 'Unstructured RTF加载', 'langchain_community.document_loaders.UnstructuredRTFLoader', 0,
 '["recursive_character", "token"]',
 '[{"name": "mode", "label": "加载模式", "type": "string", "widget": "select", "default": "single", "options": [{"label": "单文档", "value": "single"}]}]'),
('striprtf', 'rtf', 'striprtf', '轻量级RTF转文本', 'striprtf.rtf_to_text', 0,
 '["recursive_character", "token"]', '[]'),

('docx2txt_loader', 'docx', 'Docx2txt', '快速Word转文本', 'langchain_community.document_loaders.Docx2txtLoader', 0,
 '["recursive_character", "token"]', '[]'),
('python_docx', 'docx', 'Python-docx', '完整Word解析', 'docx.Document', 0,
 '["recursive_character", "token"]', '[]'),
('unstructured_word', 'docx', 'UnstructuredWord', '智能Word结构识别', 'langchain_community.document_loaders.UnstructuredWordDocumentLoader', 0,
 '["recursive_character", "token"]',
 '[{"name": "mode", "label": "加载模式", "type": "string", "widget": "select", "default": "elements", "options": [{"label": "按元素", "value": "elements"}]}]'),

('unstructured_pptx', 'pptx', 'UnstructuredPowerPoint', '智能PPT结构识别', 'langchain_community.document_loaders.UnstructuredPowerPointLoader', 0,
 '["recursive_character", "token"]',
 '[{"name": "mode", "label": "加载模式", "type": "string", "widget": "select", "default": "elements", "options": [{"label": "按元素", "value": "elements"}]}]'),
('python_pptx', 'pptx', 'Python-pptx', '完整PPT解析', 'pptx.Presentation', 0,
 '["recursive_character", "token"]', '[]');


-- ============================================================================
-- C. 初始化分块策略 (chunking_strategies)
-- ============================================================================

-- 1. 智能分块
INSERT INTO `chunking_strategies` (`strategy_code`, `category`, `display_name`, `icon`, `description`, `use_cases`, `is_enable`, `parameters`) VALUES
('smart', 'basic', '智能分块', '🧠',
 '系统根据文档类型自动选择最佳解析器和分块策略',
 '["不确定使用哪种策略时的首选", "混合文档类型批量处理"]',
 1,
 '[
    {"name": "quality_mode", "label": "质量模式", "type": "string", "widget": "select", "default": "balanced", "options": [{"label": "快速模式", "value": "fast"}, {"label": "平衡模式", "value": "balanced"}, {"label": "高精度", "value": "high_quality"}]},
    {"name": "chunk_size", "label": "块大小", "type": "integer", "widget": "slider", "default": 1000, "props": {"min": 100, "max": 5000, "step": 100, "showInput": true}},
    {"name": "chunk_overlap", "label": "重叠大小", "type": "integer", "widget": "slider", "default": 200, "props": {"min": 0, "max": 500, "step": 50, "showInput": true}},
    {"name": "preserve_code_blocks", "label": "保护代码块", "type": "boolean", "widget": "switch", "default": true},
    {"name": "preserve_tables", "label": "保护表格", "type": "boolean", "widget": "switch", "default": true},
    {"name": "enable_ocr", "label": "启用 OCR", "type": "boolean", "widget": "switch", "default": false, "props": {"helper": "针对扫描件或图片"}}
 ]'
);

-- 2. 简单分块
INSERT INTO `chunking_strategies` (`strategy_code`, `category`, `display_name`, `icon`, `description`, `use_cases`, `is_enable`, `parameters`) VALUES
('simple', 'basic', '简单分块', '✂️',
 '按照固定字符数进行切分，支持自定义分隔符',
 '["纯文本", "日志文件", "快速处理"]',
 1,
 '[
    {"name": "separator", "label": "分隔符", "type": "string", "widget": "select", "default": "\\n\\n", "props": {"allowCreate": true, "placeholder": "选择或输入"}, "options": [{"label": "双换行 (段落)", "value": "\\n\\n"}, {"label": "单换行", "value": "\\n"}, {"label": "中文句号", "value": "。"}]},
    {"name": "chunk_size", "label": "块大小", "type": "integer", "widget": "slider", "default": 1000, "props": {"min": 100, "max": 10000, "step": 100}},
    {"name": "chunk_overlap", "label": "重叠大小", "type": "integer", "widget": "slider", "default": 200, "props": {"min": 0, "max": 1000, "step": 10}}
 ]'
);

-- 3. 按页分块
INSERT INTO `chunking_strategies` (`strategy_code`, `category`, `display_name`, `icon`, `description`, `use_cases`, `is_enable`, `parameters`) VALUES
('by_page', 'basic', '按页分块', '🔖',
 '按照页面进行切分，保持页面完整性',
 '["PDF文档", "PPT演示文稿"]',
 1,
 '[
    {"name": "min_chunk_size", "label": "最小块大小", "type": "integer", "widget": "slider", "default": 50, "props": {"min": 0, "max": 500, "step": 10}},
    {"name": "max_chunk_size", "label": "最大块大小", "type": "integer", "widget": "slider", "default": 5000, "props": {"min": 1000, "max": 20000, "step": 500}},
    {"name": "merge_small_pages", "label": "合并小页", "type": "boolean", "widget": "switch", "default": true},
    {"name": "include_page_number", "label": "包含页码", "type": "boolean", "widget": "switch", "default": true}
 ]'
);

-- 4. 自定义分块
INSERT INTO `chunking_strategies` (`strategy_code`, `category`, `display_name`, `icon`, `description`, `use_cases`, `is_enable`, `parameters`) VALUES
('by_hierarchy', 'basic', '自定义分块', '📚',
 '完全自定义分隔符和块大小',
 '["特殊格式文档", "精细控制"]',
 1,
 '[
    {"name": "separator", "label": "自定义分隔符", "type": "string", "widget": "input", "default": "\\n\\n", "props": {"placeholder": "支持转义字符"}},
    {"name": "chunk_size", "label": "块大小", "type": "integer", "widget": "slider", "default": 1000, "props": {"min": 100, "max": 10000, "step": 100}},
    {"name": "chunk_overlap", "label": "重叠大小", "type": "integer", "widget": "slider", "default": 200, "props": {"min": 0, "max": 1000, "step": 10}}
 ]'
);

-- 5. 不分块
INSERT INTO `chunking_strategies` (`strategy_code`, `category`, `display_name`, `icon`, `description`, `use_cases`, `is_enable`, `parameters`) VALUES
('no_chunk', 'basic', '不分块', '🚫',
 '保留原始文档结构，不进行二次切分',
 '["已切片的文档", "CSV行数据"]',
 1,
 '[]'
);

-- 6. Token分块
INSERT INTO `chunking_strategies` (`strategy_code`, `category`, `display_name`, `icon`, `description`, `use_cases`, `is_enable`, `parameters`) VALUES
('token', 'precise_control', 'Token精确分块', '🎯',
 '基于Token数量切分，适配LLM窗口',
 '["严格控制Token消耗", "API调用"]',
 1,
 '[
    {"name": "encoding_name", "label": "编码模型", "type": "string", "widget": "select", "default": "cl100k_base", "options": [{"label": "GPT-4 (cl100k_base)", "value": "cl100k_base"}, {"label": "Codex (p50k_base)", "value": "p50k_base"}]},
    {"name": "chunk_size", "label": "Token数量", "type": "integer", "widget": "slider", "default": 1000, "props": {"min": 100, "max": 8000, "step": 100}},
    {"name": "chunk_overlap", "label": "Token重叠", "type": "integer", "widget": "slider", "default": 100, "props": {"min": 0, "max": 1000, "step": 10}}
 ]'
);

-- 7. 语义分块
INSERT INTO `chunking_strategies` (`strategy_code`, `category`, `display_name`, `icon`, `description`, `use_cases`, `is_enable`, `parameters`) VALUES
('semantic', 'experimental', '语义分块', '🧪',
 '基于Embedding相似度，在语义边界切分',
 '["长文主题分割", "高质量知识库"]',
 1,
 '[
    {"name": "breakpoint_threshold_type", "label": "阈值类型", "type": "string", "widget": "select", "default": "percentile", "options": [{"label": "百分位数", "value": "percentile"}, {"label": "标准差", "value": "standard_deviation"}, {"label": "四分位数", "value": "interquartile"}]},
    {"name": "breakpoint_threshold_amount", "label": "阈值强度", "type": "float", "widget": "slider", "default": null, "props": {"min": 0.0, "max": 1.0, "step": 0.05, "placeholder": "自动 (null)"}},
    {"name": "number_of_chunks", "label": "目标块数", "type": "integer", "widget": "number-input", "default": null, "props": {"min": 1, "placeholder": "自动"}},
    {"name": "buffer_size", "label": "缓冲区", "type": "integer", "widget": "slider", "default": 1, "props": {"min": 1, "max": 5}}
 ]'
);
-- ============================================================
-- 父子切块 Small-to-Big（功能迭代计划 1.2）— doc_studio 存量库迁移
--
-- 幂等：可重复执行。新库直接执行 init.sql 即可，无需本文件。
-- ============================================================

INSERT INTO platform.chunking_strategies
    (strategy_code, category, display_name, icon, class_path, description, use_cases, parameters, is_enable, created_at, updated_at, deleted_flag)
VALUES (
    'parent_child',
    'advanced',
    '父子切块',
    '🪆',
    'services.pipeline.engine.chunk.strategies.parent_child_chunk.ParentChildChunk',
    '父子切块（Small-to-Big）：子块入向量索引负责精准召回，命中后注入父块提供完整生成上下文',
    '["小说", "法律法规", "政策文件", "操作手册", "长文档问答"]'::jsonb,
    '[{"name": "parent_mode", "type": "string", "label": "父层切分模式", "widget": "select", "default": "recursive", "required": true, "options": [{"label": "递归切分（小说/通用）", "value": "recursive"}, {"label": "结构分隔符（法律法规/政策）", "value": "separator"}, {"label": "Markdown 标题（操作手册）", "value": "markdown_header"}]}, {"max": 20000, "min": 256, "name": "parent_chunk_size", "step": 128, "type": "number", "label": "父块大小", "widget": "input", "default": 2048, "required": true}, {"max": 2000, "min": 0, "name": "parent_chunk_overlap", "step": 16, "type": "number", "label": "父块重叠", "widget": "input", "default": 0, "required": false}, {"max": 4000, "min": 64, "name": "child_chunk_size", "step": 64, "type": "number", "label": "子块大小", "widget": "input", "default": 512, "required": true}, {"max": 1000, "min": 0, "name": "child_chunk_overlap", "step": 8, "type": "number", "label": "子块重叠", "widget": "input", "default": 64, "required": false}, {"name": "parent_separators", "type": "string", "label": "父层分隔符（separator 模式）", "widget": "input", "default": "", "required": false, "placeholder": "例：第[一二三四五六七八九十百千零0-9]+条", "description": "separator 模式必填；支持正则，每个匹配处开启一个父块（如每条法条）"}, {"name": "is_separator_regex", "type": "boolean", "label": "分隔符为正则表达式", "widget": "switch", "default": true, "required": false}, {"name": "headers_to_split_on", "type": "array", "label": "标题层级（markdown_header 模式）", "widget": "array", "default": [{"name": "Header 1", "symbol": "#"}, {"name": "Header 2", "symbol": "##"}, {"name": "Header 3", "symbol": "###"}], "required": false}, {"name": "parent_vector_mode", "type": "string", "label": "父块向量生成", "widget": "select", "default": "mean", "required": false, "options": [{"label": "子块均值聚合（推荐，零 API 成本）", "value": "mean"}, {"label": "独立嵌入（父块也调用 embed API）", "value": "embed"}], "description": "父块默认不参与召回，均值聚合即可；如需父级召回可选独立嵌入"}]'::jsonb,
    true,
    now(),
    now(),
    false
)
ON CONFLICT (strategy_code) DO NOTHING;

-- ============================================================
-- 回滚（如需回退到旧代码版本，先执行以下语句）
-- ============================================================
-- UPDATE platform.chunking_strategies SET deleted_flag = true, is_enable = false
--   WHERE strategy_code = 'parent_child';

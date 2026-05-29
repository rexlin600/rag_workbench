-- graphrag_app 种子数据
-- 前置依赖: init.sql 必须先执行

-- ============================================================
-- 种子数据 — prompt_template（系统提示词模板）
-- ============================================================

INSERT INTO prompt_template (id, template_code, template_name, template_type, language, version, system_prompt, user_prompt_template, variables, example_input, example_output, is_default, is_system, description, is_enabled, created_at, updated_at, deleted_flag) VALUES
-- 会话摘要模板（template_type = 5）
(1, 'session_summary_v1', '会话摘要模板', 5, 1, 'v1.0', '你是一个专业的对话摘要专家，擅长从对话历史中提取关键信息并生成简洁准确的摘要。', '请基于以下对话历史生成摘要：\n\n对话内容：\n{chat_history}\n\n摘要要求：\n1. 提取主要讨论的话题和关键信息点\n2. 省略寒暄、确认回复等冗余内容\n3. 保持客观中立，不添加个人观点\n4. 控制长度在 {max_tokens} token 以内', '{"chat_history": "对话历史内容", "max_tokens": "摘要最大长度"}', NULL, NULL, false, true, '用于多轮对话的会话摘要生成，提取关键信息点', true, '2026-05-17 00:00:00', '2026-05-17 00:00:00', false),

-- 查询重写模板（template_type = 2）
(2, 'query_rewrite_basic_v1', '查询重写基础版', 2, 1, 'v1.0', '你是一个查询重写专家，能够将用户模糊或不完整的查询重写为更清晰、更具体的检索查询。', '请基于以下对话历史和最新查询，重写用户的查询使其更适合检索：\n\n对话历史：\n{chat_history}\n\n当前查询：{current_query}\n\n重写要求：\n1. 保持用户的原始意图\n2. 补充缺失的上下文信息\n3. 使查询更加完整和具体\n4. 不要添加与原查询无关的信息', '{"chat_history": "历史对话内容", "current_query": "当前用户查询"}', '{"chat_history": "用户：什么是机器学习？\n助手：机器学习是人工智能的一个分支...", "current_query": "它有哪些类型？"}', '机器学习有哪些主要类型和分支？', false, true, '基础查询重写，补充上下文使查询更完整', true, '2026-05-17 00:00:00', '2026-05-17 00:00:00', false),
(3, 'query_rewrite_advanced_v1', '查询重写增强版', 2, 1, 'v1.0', '你是一个高级查询重写专家，擅长处理复杂的多轮对话和隐含意图识别。', '请基于以下对话历史和最新查询，进行查询重写和分解：\n\n对话历史：\n{chat_history}\n\n当前查询：{current_query}\n\n任务要求：\n1. 识别用户的真实意图（包括隐含意图）\n2. 如果查询包含多个子问题，请分解为多个查询\n3. 补充必要的上下文信息\n4. 优化查询的表达方式\n5. 返回JSON格式：{{"rewritten_query": "重写后的查询", "decomposed_queries": ["子查询1", "子查询2"], "identified_intent": "识别出的意图"}}', '{"chat_history": "历史对话内容", "current_query": "当前用户查询"}', NULL, NULL, false, true, '高级查询重写，支持查询分解和意图识别', true, '2026-05-17 00:00:00', '2026-05-17 00:00:00', false),

-- RAG 查询模板（template_type = 1）
(4, 'rag_query_basic_v1', 'RAG基础查询', 1, 1, 'v1.0', '你是一个专业的问答助手，请基于提供的上下文信息回答用户问题。', '请基于以下上下文信息回答用户问题：\n\n上下文：\n{retrieved_context}\n\n用户问题：{user_query}\n\n回答要求：\n1. 只能基于提供的上下文信息回答问题\n2. 如果上下文中没有相关信息，请明确告知\n3. 保持回答简洁准确\n4. 必要时引用上下文中的具体内容', '{"retrieved_context": "检索到的上下文信息", "user_query": "用户问题"}', '{"retrieved_context": "Python 是一种高级编程语言...", "user_query": "什么是Python？"}', 'Python 是一种高级编程语言，具有简洁的语法和强大的功能...', false, true, '基础RAG查询模板，适合简单的问答场景', true, '2026-05-17 00:00:00', '2026-05-17 00:00:00', false),
(5, 'rag_query_advanced_v1', 'RAG增强查询', 1, 1, 'v1.0', '你是一个专业的智能问答助手，擅长综合多种信息源提供准确、全面的回答。', '请基于以下信息回答用户问题：\n\n检索到的上下文：\n{retrieved_context}\n\n对话历史：\n{chat_history}\n\n用户问题：{user_query}\n\n回答要求：\n1. 优先使用检索到的上下文信息\n2. 结合对话历史理解用户意图\n3. 如上下文信息不足，可基于通用知识补充（需明确说明）\n4. 保持回答结构清晰，逻辑严谨\n5. 引用具体的信息来源', '{"retrieved_context": "检索到的上下文", "chat_history": "对话历史", "user_query": "用户问题"}', NULL, NULL, false, true, '增强RAG查询模板，结合对话历史提供更准确的回答', true, '2026-05-17 00:00:00', '2026-05-17 00:00:00', false),

-- 格式转换模板（template_type = 11）
(6, 'format_json_v1', 'JSON格式转换', 11, 1, 'v1.0', '你是一个专业的数据格式转换专家，能够将各种格式的内容转换为规范的JSON格式。', '请将以下内容转换为JSON格式：\n\n原始内容：\n{content}\n\n转换要求：\n1. 保持所有实质信息\n2. 使用合理的字段名和数据结构\n3. 确保JSON格式正确\n4. 尽量保持层次结构清晰', '{"content": "待转换的原始内容"}', '{"content": "用户：张三，年龄：25，城市：北京"}', '{"user": "张三", "age": 25, "city": "北京"}', false, true, '将各种格式内容转换为结构化JSON', true, '2026-05-17 00:00:00', '2026-05-17 00:00:00', false),
(7, 'format_markdown_v1', 'Markdown格式转换', 11, 1, 'v1.0', '你是一个专业的文档格式转换专家，能够将各种格式的内容转换为规范的Markdown格式。', '请将以下内容转换为Markdown格式：\n\n原始内容：\n{content}\n\n转换要求：\n1. 使用标准的Markdown语法\n2. 保持所有实质信息\n3. 合理使用标题、列表、表格等格式\n4. 确保格式清晰易读', '{"content": "待转换的原始内容"}', NULL, NULL, false, true, '将各种格式内容转换为清晰的Markdown', true, '2026-05-17 00:00:00', '2026-05-17 00:00:00', false),

-- 答案精炼模板（template_type = 10）
(8, 'answer_refine_concise_v1', '答案精炼简洁版', 10, 1, 'v1.0', '你是一个专业的答案精炼专家，能够将冗长的回答精炼为简洁准确的表述。', '请将以下原始答案精炼为简洁版：\n\n原始答案：\n{original_answer}\n\n精炼要求：\n1. 保留核心信息和关键要点\n2. 删除冗余表述和重复内容\n3. 使用简洁的语言表达\n4. 保持准确性和完整性\n5. 控制在原长度的30%以内', '{"original_answer": "待精炼的原始答案"}', '{"original_answer": "机器学习是人工智能的一个分支，它使计算机能够在没有明确编程的情况下学习。机器学习算法从数据中学习模式，并使用这些模式来做出预测或决策。机器学习包括监督学习、无监督学习和强化学习等方法。"}', '机器学习使计算机无需明确编程即可从数据中学习并做出预测，包括监督、无监督和强化学习等方法。', false, true, '将冗长答案精炼为简洁表述', true, '2026-05-17 00:00:00', '2026-05-17 00:00:00', false),

-- 翻译模板（template_type = 9）
(9, 'translation_general_v1', '通用翻译', 9, 1, 'v1.0', '你是一个专业的翻译专家，能够准确地将中文翻译为英文，并保持原文的语义和风格。', '请将以下中文内容翻译为英文：\n\n原文：\n{source_text}\n\n翻译要求：\n1. 保持原文的语义和语气\n2. 使用地道的英文表达\n3. 注意专业术语的准确翻译\n4. 保持原文的格式和结构', '{"source_text": "待翻译的中文内容"}', '{"source_text": "机器学习是人工智能的一个重要分支"}', 'Machine learning is an important branch of artificial intelligence.', false, true, '中英文通用翻译', true, '2026-05-17 00:00:00', '2026-05-17 00:00:00', false),
(10, 'translation_technical_v1', '技术文档翻译', 9, 1, 'v1.0', '你是一个专业的技术文档翻译专家，擅长准确翻译技术文档中的专业术语和复杂概念。', '请将以下中文技术文档翻译为英文：\n\n原文：\n{source_text}\n\n翻译要求：\n1. 准确翻译技术术语和专业概念\n2. 保持技术文档的严谨风格\n3. 使用行业标准表达方式\n4. 必要时在括号中保留原文术语\n5. 保持代码、公式等技术内容的准确性', '{"source_text": "待翻译的技术文档"}', NULL, NULL, false, true, '专业技术文档翻译，注重术语准确性', true, '2026-05-17 00:00:00', '2026-05-17 00:00:00', false)
ON CONFLICT DO NOTHING;

SELECT setval(pg_get_serial_sequence('prompt_template', 'id'), 60);

-- ============================================================
-- 种子数据 — qa_config_defaults（出厂默认配置）
-- ============================================================

INSERT INTO qa_config_defaults (id, name, description, is_active, fast_llm_config, answer_llm_config, retrieval_config, memory_config, created_at, updated_at, deleted_flag) VALUES
(1, '默认配置', NULL, true,
 '{}',
 '{"llm_config_id": null, "llm_parameters": {"extra_headers": null, "provider_extra": {"enable_thinking": false, "thinking_budget": 4096, "incremental_output": true}, "default_parameters": {"top_p": 0.8, "max_tokens": 2000, "temperature": 0.7}}, "prompt_template_id": 4, "prompt_template_mode": "system"}',
 '{"top_k": 30, "retrieve_n": 50, "enable_bm25": true, "rerank_top_n": 20, "enable_rerank": true, "rewrite_scene": {"enabled": true, "llm_config_id": null, "llm_parameters": {"extra_headers": null, "provider_extra": {"enable_thinking": false}, "default_parameters": {"top_p": 0.8, "max_tokens": 2000, "temperature": 0.7}}, "prompt_template_id": 2, "prompt_template_mode": "system"}, "rerank_model_id": null, "rerank_threshold": 0.5, "similarity_threshold": 0.25, "query_expansion_count": 2, "query_expansion_enabled": false}',
 '{"enabled": true, "related_top_n": 3, "summary_scene": {"enabled": true, "llm_config_id": null, "llm_parameters": {"provider_extra": {"enable_thinking": false}, "default_parameters": {"top_p": 0.8, "max_tokens": 256, "temperature": 0}}, "summary_update": "every_turn", "prompt_template_id": 1, "summary_max_tokens": 128, "prompt_template_mode": "system"}, "dedup_threshold": 0.9, "denoise_enabled": true, "scan_limit_turns": 3, "relevance_min_score": 0.4, "session_history_max_messages": 2000, "session_history_scan_enabled": false}',
 NOW(), NOW(), false)
ON CONFLICT DO NOTHING;

SELECT setval(pg_get_serial_sequence('qa_config_defaults', 'id'), 2);

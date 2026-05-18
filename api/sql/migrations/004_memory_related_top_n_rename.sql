-- 004: memory_config 字段重命名 recent_turns -> related_top_n（不做兼容）

UPDATE qa_config_defaults
SET memory_config = (memory_config - 'recent_turns') || jsonb_build_object('related_top_n', COALESCE((memory_config->>'recent_turns')::int, 6))
WHERE deleted_flag = FALSE
  AND memory_config ? 'recent_turns';

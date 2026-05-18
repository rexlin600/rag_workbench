-- 004: memory_config 字段重命名 recent_turns -> related_top_n
-- 兼容性说明：
-- 1) 同时迁移 deleted_flag=FALSE 与 TRUE 的行，避免历史已软删除行被恢复后因仍残留
--    `recent_turns` 触发新 schema 的 extra="forbid" 校验失败。
-- 2) 使用 jsonb_typeof + 正则校验，保证非数字（如 ""、"abc"、"5.5"）不会让 ::int 抛错中断整次迁移；
--    异常值统一回退默认值 6。

UPDATE qa_config_defaults
SET memory_config = (memory_config - 'recent_turns') || jsonb_build_object(
    'related_top_n',
    CASE
        WHEN jsonb_typeof(memory_config->'recent_turns') = 'number'
            THEN floor((memory_config->>'recent_turns')::numeric)::int
        WHEN jsonb_typeof(memory_config->'recent_turns') = 'string'
             AND (memory_config->>'recent_turns') ~ '^-?\d+$'
            THEN (memory_config->>'recent_turns')::int
        ELSE 6
    END
)
WHERE memory_config ? 'recent_turns';

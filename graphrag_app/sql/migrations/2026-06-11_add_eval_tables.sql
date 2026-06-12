-- Phase 3.4 评估子系统 — 新增 5 张评估表
-- 幂等：使用 IF NOT EXISTS，可重复执行

-- 评估配置
CREATE TABLE IF NOT EXISTS graphrag.eval_config (
    id                  SERIAL PRIMARY KEY,
    llm_config_id       INTEGER NOT NULL,
    embedding_config_id INTEGER,
    embedding_dimension INTEGER NOT NULL DEFAULT 1024,
    sampling_rate       NUMERIC(4,3) NOT NULL DEFAULT 1.0,
    daily_token_budget  INTEGER NOT NULL DEFAULT 500000,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_flag        BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TRIGGER tr_eval_config_updated
    BEFORE UPDATE ON graphrag.eval_config
    FOR EACH ROW EXECUTE FUNCTION graphrag.update_updated_at_column();

-- 在线评估结果
CREATE TABLE IF NOT EXISTS graphrag.online_eval_metrics (
    id                       BIGSERIAL PRIMARY KEY,
    message_id               BIGINT NOT NULL,
    session_id               BIGINT NOT NULL,
    faithfulness             NUMERIC(6,4),
    answer_relevancy         NUMERIC(6,4),
    context_precision_wo_ref NUMERIC(6,4),
    eval_latency_ms          INTEGER,
    eval_tokens_used         INTEGER,
    error_message            TEXT,
    created_at               TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_online_eval_message_id ON graphrag.online_eval_metrics(message_id);
CREATE INDEX IF NOT EXISTS idx_online_eval_session_id ON graphrag.online_eval_metrics(session_id);
CREATE INDEX IF NOT EXISTS idx_online_eval_created_at ON graphrag.online_eval_metrics(created_at);

-- 评测集
CREATE TABLE IF NOT EXISTS graphrag.eval_sets (
    id           SERIAL PRIMARY KEY,
    name         VARCHAR(128) NOT NULL,
    description  TEXT,
    item_count   INTEGER NOT NULL DEFAULT 0,
    deleted_flag BOOLEAN NOT NULL DEFAULT FALSE,
    created_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TRIGGER tr_eval_sets_updated
    BEFORE UPDATE ON graphrag.eval_sets
    FOR EACH ROW EXECUTE FUNCTION graphrag.update_updated_at_column();

-- 评测集条目
CREATE TABLE IF NOT EXISTS graphrag.eval_set_items (
    id           BIGSERIAL PRIMARY KEY,
    eval_set_id  INTEGER NOT NULL,
    question     TEXT NOT NULL,
    ground_truth TEXT NOT NULL,
    deleted_flag BOOLEAN NOT NULL DEFAULT FALSE,
    created_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_eval_set_items_set_id ON graphrag.eval_set_items(eval_set_id);

CREATE TRIGGER tr_eval_set_items_updated
    BEFORE UPDATE ON graphrag.eval_set_items
    FOR EACH ROW EXECUTE FUNCTION graphrag.update_updated_at_column();

-- 评估运行
CREATE TABLE IF NOT EXISTS graphrag.eval_runs (
    id                     BIGSERIAL PRIMARY KEY,
    eval_set_id            INTEGER NOT NULL,
    name                   VARCHAR(128),
    status                 VARCHAR(32) NOT NULL DEFAULT 'pending',
    total_items            INTEGER NOT NULL DEFAULT 0,
    scored_items           INTEGER NOT NULL DEFAULT 0,
    avg_context_precision  NUMERIC(6,4),
    avg_context_recall     NUMERIC(6,4),
    avg_answer_correctness NUMERIC(6,4),
    eval_tokens_used       INTEGER NOT NULL DEFAULT 0,
    error_message          TEXT,
    started_at             TIMESTAMP,
    finished_at            TIMESTAMP,
    deleted_flag           BOOLEAN NOT NULL DEFAULT FALSE,
    created_at             TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at             TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_eval_runs_set_id ON graphrag.eval_runs(eval_set_id);

CREATE TRIGGER tr_eval_runs_updated
    BEFORE UPDATE ON graphrag.eval_runs
    FOR EACH ROW EXECUTE FUNCTION graphrag.update_updated_at_column();

-- 每题结果
CREATE TABLE IF NOT EXISTS graphrag.eval_run_items (
    id                BIGSERIAL PRIMARY KEY,
    eval_run_id       BIGINT NOT NULL,
    eval_set_item_id  BIGINT NOT NULL,
    question          TEXT NOT NULL,
    ground_truth      TEXT NOT NULL,
    generated_answer  TEXT,
    retrieved_contexts JSONB,
    context_precision  NUMERIC(6,4),
    context_recall     NUMERIC(6,4),
    answer_correctness NUMERIC(6,4),
    item_tokens_used   INTEGER NOT NULL DEFAULT 0,
    error_message      TEXT,
    created_at         TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_eval_run_items_run_id ON graphrag.eval_run_items(eval_run_id);

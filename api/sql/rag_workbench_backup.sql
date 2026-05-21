--
-- PostgreSQL database dump
--

\restrict QfO7WyAAF1D3qfA8RXNgzJ02x0BuR01Gg4mDzniXgFlPXB5qAMXy09GXIJZrJcY

-- Dumped from database version 18.1 (Postgres.app)
-- Dumped by pg_dump version 18.1 (Postgres.app)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

ALTER TABLE IF EXISTS ONLY public.messages DROP CONSTRAINT IF EXISTS fk_messages_session;
ALTER TABLE IF EXISTS ONLY public.message_retrieval_details DROP CONSTRAINT IF EXISTS fk_message_retrieval_details_message;
ALTER TABLE IF EXISTS ONLY public.chat_sessions DROP CONSTRAINT IF EXISTS fk_chat_sessions_user;
ALTER TABLE IF EXISTS ONLY public.evaluation_tasks DROP CONSTRAINT IF EXISTS evaluation_tasks_eval_set_id_fkey;
ALTER TABLE IF EXISTS ONLY public.evaluation_baselines DROP CONSTRAINT IF EXISTS evaluation_baselines_run_id_fkey;
ALTER TABLE IF EXISTS ONLY public.eval_questions DROP CONSTRAINT IF EXISTS eval_questions_eval_set_id_fkey;
DROP TRIGGER IF EXISTS tr_vector_database_updated ON public.vector_database;
DROP TRIGGER IF EXISTS tr_rerank_config_updated ON public.rerank_config;
DROP TRIGGER IF EXISTS tr_qa_config_defaults_updated ON public.qa_config_defaults;
DROP TRIGGER IF EXISTS tr_prompt_template_updated ON public.prompt_template;
DROP TRIGGER IF EXISTS tr_llm_config_updated ON public.llm_config;
DROP TRIGGER IF EXISTS tr_embedding_models_updated ON public.embedding_models;
DROP TRIGGER IF EXISTS tr_document_loaders_updated ON public.document_loaders;
DROP TRIGGER IF EXISTS tr_chunking_strategies_updated ON public.chunking_strategies;
DROP INDEX IF EXISTS public.uk_users_account;
DROP INDEX IF EXISTS public.ix_evaluation_tasks_eval_set_id;
DROP INDEX IF EXISTS public.ix_evaluation_results_run_id;
DROP INDEX IF EXISTS public.ix_evaluation_baselines_collection_name;
DROP INDEX IF EXISTS public.ix_eval_questions_eval_set_id;
DROP INDEX IF EXISTS public.ix_eval_questions_dedupe_key;
DROP INDEX IF EXISTS public.idx_sessions_user_list;
DROP INDEX IF EXISTS public.idx_retrieval_details_msg;
DROP INDEX IF EXISTS public.idx_messages_session_list;
DROP INDEX IF EXISTS public.idx_messages_client_id;
DROP INDEX IF EXISTS public.idx_collection_metadata_vector_db_name;
DROP INDEX IF EXISTS public.idx_collection_metadata_provider;
DROP INDEX IF EXISTS public.idx_collection_metadata_collection_name;
ALTER TABLE IF EXISTS ONLY public.vector_database DROP CONSTRAINT IF EXISTS vector_database_pkey;
ALTER TABLE IF EXISTS ONLY public.users DROP CONSTRAINT IF EXISTS users_pkey;
ALTER TABLE IF EXISTS ONLY public.evaluation_baselines DROP CONSTRAINT IF EXISTS uq_evaluation_baselines_collection_deleted;
ALTER TABLE IF EXISTS ONLY public.eval_questions DROP CONSTRAINT IF EXISTS uq_eval_questions_set_key_deleted;
ALTER TABLE IF EXISTS ONLY public.prompt_template DROP CONSTRAINT IF EXISTS uk_template_version;
ALTER TABLE IF EXISTS ONLY public.rerank_config DROP CONSTRAINT IF EXISTS uk_rerank_provider_model;
ALTER TABLE IF EXISTS ONLY public.collection_metadata DROP CONSTRAINT IF EXISTS uk_provider_vector_db_collection;
ALTER TABLE IF EXISTS ONLY public.vector_database DROP CONSTRAINT IF EXISTS uk_provider_db;
ALTER TABLE IF EXISTS ONLY public.llm_config DROP CONSTRAINT IF EXISTS uk_llm_provider_model;
ALTER TABLE IF EXISTS ONLY public.embedding_models DROP CONSTRAINT IF EXISTS uk_embedding_provider_model;
ALTER TABLE IF EXISTS ONLY public.rerank_config DROP CONSTRAINT IF EXISTS rerank_config_pkey;
ALTER TABLE IF EXISTS ONLY public.qa_config_defaults DROP CONSTRAINT IF EXISTS qa_config_defaults_pkey;
ALTER TABLE IF EXISTS ONLY public.qa_config_defaults DROP CONSTRAINT IF EXISTS qa_config_defaults_name_key;
ALTER TABLE IF EXISTS ONLY public.prompt_template DROP CONSTRAINT IF EXISTS prompt_template_pkey;
ALTER TABLE IF EXISTS ONLY public.messages DROP CONSTRAINT IF EXISTS messages_pkey;
ALTER TABLE IF EXISTS ONLY public.message_retrieval_details DROP CONSTRAINT IF EXISTS message_retrieval_details_pkey;
ALTER TABLE IF EXISTS ONLY public.llm_config DROP CONSTRAINT IF EXISTS llm_config_pkey;
ALTER TABLE IF EXISTS ONLY public.evaluation_tasks DROP CONSTRAINT IF EXISTS evaluation_tasks_pkey;
ALTER TABLE IF EXISTS ONLY public.evaluation_runs DROP CONSTRAINT IF EXISTS evaluation_runs_pkey;
ALTER TABLE IF EXISTS ONLY public.evaluation_results DROP CONSTRAINT IF EXISTS evaluation_results_pkey;
ALTER TABLE IF EXISTS ONLY public.evaluation_baselines DROP CONSTRAINT IF EXISTS evaluation_baselines_pkey;
ALTER TABLE IF EXISTS ONLY public.eval_sets DROP CONSTRAINT IF EXISTS eval_sets_pkey;
ALTER TABLE IF EXISTS ONLY public.eval_questions DROP CONSTRAINT IF EXISTS eval_questions_pkey;
ALTER TABLE IF EXISTS ONLY public.embedding_models DROP CONSTRAINT IF EXISTS embedding_models_pkey;
ALTER TABLE IF EXISTS ONLY public.document_loaders DROP CONSTRAINT IF EXISTS document_loaders_pkey;
ALTER TABLE IF EXISTS ONLY public.collection_metadata DROP CONSTRAINT IF EXISTS collection_metadata_pkey;
ALTER TABLE IF EXISTS ONLY public.chunking_strategies DROP CONSTRAINT IF EXISTS chunking_strategies_strategy_code_key;
ALTER TABLE IF EXISTS ONLY public.chunking_strategies DROP CONSTRAINT IF EXISTS chunking_strategies_pkey;
ALTER TABLE IF EXISTS ONLY public.chat_sessions DROP CONSTRAINT IF EXISTS chat_sessions_pkey;
ALTER TABLE IF EXISTS public.evaluation_tasks ALTER COLUMN id DROP DEFAULT;
ALTER TABLE IF EXISTS public.evaluation_runs ALTER COLUMN id DROP DEFAULT;
ALTER TABLE IF EXISTS public.evaluation_results ALTER COLUMN id DROP DEFAULT;
ALTER TABLE IF EXISTS public.evaluation_baselines ALTER COLUMN id DROP DEFAULT;
ALTER TABLE IF EXISTS public.eval_sets ALTER COLUMN id DROP DEFAULT;
ALTER TABLE IF EXISTS public.eval_questions ALTER COLUMN id DROP DEFAULT;
ALTER TABLE IF EXISTS public.collection_metadata ALTER COLUMN id DROP DEFAULT;
DROP TABLE IF EXISTS public.vector_database;
DROP TABLE IF EXISTS public.users;
DROP TABLE IF EXISTS public.rerank_config;
DROP TABLE IF EXISTS public.qa_config_defaults;
DROP TABLE IF EXISTS public.prompt_template;
DROP TABLE IF EXISTS public.messages;
DROP TABLE IF EXISTS public.message_retrieval_details;
DROP TABLE IF EXISTS public.llm_config;
DROP SEQUENCE IF EXISTS public.evaluation_tasks_id_seq;
DROP TABLE IF EXISTS public.evaluation_tasks;
DROP SEQUENCE IF EXISTS public.evaluation_runs_id_seq;
DROP TABLE IF EXISTS public.evaluation_runs;
DROP SEQUENCE IF EXISTS public.evaluation_results_id_seq;
DROP TABLE IF EXISTS public.evaluation_results;
DROP SEQUENCE IF EXISTS public.evaluation_baselines_id_seq;
DROP TABLE IF EXISTS public.evaluation_baselines;
DROP SEQUENCE IF EXISTS public.eval_sets_id_seq;
DROP TABLE IF EXISTS public.eval_sets;
DROP SEQUENCE IF EXISTS public.eval_questions_id_seq;
DROP TABLE IF EXISTS public.eval_questions;
DROP TABLE IF EXISTS public.embedding_models;
DROP TABLE IF EXISTS public.document_loaders;
DROP SEQUENCE IF EXISTS public.collection_metadata_id_seq;
DROP TABLE IF EXISTS public.collection_metadata;
DROP TABLE IF EXISTS public.chunking_strategies;
DROP TABLE IF EXISTS public.chat_sessions;
DROP FUNCTION IF EXISTS public.update_updated_at_column();
--
-- Name: update_updated_at_column(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.update_updated_at_column() RETURNS trigger
    LANGUAGE plpgsql
    AS $$

BEGIN

    NEW.updated_at = CURRENT_TIMESTAMP;

    RETURN NEW;

END;

$$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: chat_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.chat_sessions (
    id bigint NOT NULL,
    user_id bigint NOT NULL,
    title text DEFAULT '新对话'::text NOT NULL,
    summary text,
    metadata jsonb DEFAULT '{}'::jsonb NOT NULL,
    deleted_flag boolean DEFAULT false NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: TABLE chat_sessions; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.chat_sessions IS '会话表';


--
-- Name: COLUMN chat_sessions.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chat_sessions.id IS '会话主键';


--
-- Name: COLUMN chat_sessions.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chat_sessions.user_id IS '归属用户';


--
-- Name: COLUMN chat_sessions.title; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chat_sessions.title IS '会话标题';


--
-- Name: COLUMN chat_sessions.summary; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chat_sessions.summary IS '会话摘要（可选）';


--
-- Name: COLUMN chat_sessions.metadata; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chat_sessions.metadata IS '会话元数据（模型/参数/标签等）';


--
-- Name: COLUMN chat_sessions.deleted_flag; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chat_sessions.deleted_flag IS '软删除标记';


--
-- Name: COLUMN chat_sessions.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chat_sessions.created_at IS '创建时间';


--
-- Name: COLUMN chat_sessions.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chat_sessions.updated_at IS '更新时间';


--
-- Name: chat_sessions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.chat_sessions ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.chat_sessions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: chunking_strategies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.chunking_strategies (
    id bigint NOT NULL,
    strategy_code character varying(50) NOT NULL,
    category character varying(50),
    display_name character varying(100) NOT NULL,
    icon character varying(10),
    class_path character varying(255),
    description text,
    use_cases jsonb,
    parameters jsonb,
    is_enable boolean DEFAULT true,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean DEFAULT false NOT NULL
);


--
-- Name: TABLE chunking_strategies; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.chunking_strategies IS '分块策略表';


--
-- Name: COLUMN chunking_strategies.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chunking_strategies.id IS '主键ID';


--
-- Name: COLUMN chunking_strategies.strategy_code; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chunking_strategies.strategy_code IS '策略代码（唯一标识）';


--
-- Name: COLUMN chunking_strategies.category; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chunking_strategies.category IS '策略分类';


--
-- Name: COLUMN chunking_strategies.display_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chunking_strategies.display_name IS '显示名称';


--
-- Name: COLUMN chunking_strategies.icon; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chunking_strategies.icon IS '图标标识';


--
-- Name: COLUMN chunking_strategies.class_path; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chunking_strategies.class_path IS '类路径（Python实现类）';


--
-- Name: COLUMN chunking_strategies.description; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chunking_strategies.description IS '策略描述';


--
-- Name: COLUMN chunking_strategies.use_cases; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chunking_strategies.use_cases IS '适用场景（JSONB）';


--
-- Name: COLUMN chunking_strategies.parameters; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chunking_strategies.parameters IS '参数配置（JSONB）';


--
-- Name: COLUMN chunking_strategies.is_enable; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chunking_strategies.is_enable IS '是否启用';


--
-- Name: COLUMN chunking_strategies.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chunking_strategies.created_at IS '创建时间';


--
-- Name: COLUMN chunking_strategies.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chunking_strategies.updated_at IS '更新时间';


--
-- Name: COLUMN chunking_strategies.deleted_flag; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.chunking_strategies.deleted_flag IS '删除标记：false-活跃，true-已删除';


--
-- Name: chunking_strategies_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.chunking_strategies ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.chunking_strategies_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: collection_metadata; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.collection_metadata (
    id bigint NOT NULL,
    provider character varying(64) NOT NULL,
    vector_db_name character varying(128) NOT NULL,
    collection_name character varying(128) NOT NULL,
    embedding_provider character varying(64),
    embedding_model character varying(256),
    embedding_model_name character varying(256),
    dimension integer,
    metadata_json json DEFAULT '{}'::json NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean DEFAULT false NOT NULL
);


--
-- Name: collection_metadata_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.collection_metadata_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: collection_metadata_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.collection_metadata_id_seq OWNED BY public.collection_metadata.id;


--
-- Name: document_loaders; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_loaders (
    id bigint NOT NULL,
    loader_code character varying(100) NOT NULL,
    display_name character varying(100) NOT NULL,
    description character varying(255),
    class_path character varying(255) NOT NULL,
    is_enable boolean DEFAULT true,
    parameters jsonb,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean DEFAULT false NOT NULL
);


--
-- Name: TABLE document_loaders; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.document_loaders IS '文档加载器表';


--
-- Name: COLUMN document_loaders.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.document_loaders.id IS '主键ID';


--
-- Name: COLUMN document_loaders.loader_code; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.document_loaders.loader_code IS '加载器代码（唯一标识）';


--
-- Name: COLUMN document_loaders.display_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.document_loaders.display_name IS '显示名称';


--
-- Name: COLUMN document_loaders.description; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.document_loaders.description IS '描述';


--
-- Name: COLUMN document_loaders.class_path; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.document_loaders.class_path IS '类路径（Python实现类）';


--
-- Name: COLUMN document_loaders.is_enable; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.document_loaders.is_enable IS '是否启用';


--
-- Name: COLUMN document_loaders.parameters; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.document_loaders.parameters IS '参数配置（JSONB）';


--
-- Name: COLUMN document_loaders.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.document_loaders.created_at IS '创建时间';


--
-- Name: COLUMN document_loaders.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.document_loaders.updated_at IS '更新时间';


--
-- Name: COLUMN document_loaders.deleted_flag; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.document_loaders.deleted_flag IS '删除标记：false-活跃，true-已删除';


--
-- Name: document_loaders_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.document_loaders ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.document_loaders_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: embedding_models; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.embedding_models (
    id bigint NOT NULL,
    provider character varying(64) NOT NULL,
    provider_display_name character varying(128) NOT NULL,
    model_name character varying(128) NOT NULL,
    model_display_name character varying(256) NOT NULL,
    is_local boolean DEFAULT true,
    description text,
    dimensions jsonb NOT NULL,
    max_input_length integer,
    tokenizer_path character varying(512),
    is_enabled boolean DEFAULT true,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean DEFAULT false NOT NULL
);


--
-- Name: TABLE embedding_models; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.embedding_models IS '向量嵌入模型表';


--
-- Name: COLUMN embedding_models.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.embedding_models.id IS '主键ID';


--
-- Name: COLUMN embedding_models.provider; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.embedding_models.provider IS '服务商：openai/zhipuai/ollama等';


--
-- Name: COLUMN embedding_models.provider_display_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.embedding_models.provider_display_name IS '服务商显示名称';


--
-- Name: COLUMN embedding_models.model_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.embedding_models.model_name IS '模型名称（唯一标识）';


--
-- Name: COLUMN embedding_models.model_display_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.embedding_models.model_display_name IS '模型显示名称';


--
-- Name: COLUMN embedding_models.is_local; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.embedding_models.is_local IS '是否本地模型';


--
-- Name: COLUMN embedding_models.description; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.embedding_models.description IS '模型描述';


--
-- Name: COLUMN embedding_models.dimensions; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.embedding_models.dimensions IS '向量维度（JSONB）';


--
-- Name: COLUMN embedding_models.max_input_length; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.embedding_models.max_input_length IS '最大输入长度（字符数）';


--
-- Name: COLUMN embedding_models.tokenizer_path; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.embedding_models.tokenizer_path IS '分词器路径';


--
-- Name: COLUMN embedding_models.is_enabled; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.embedding_models.is_enabled IS '是否启用';


--
-- Name: COLUMN embedding_models.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.embedding_models.created_at IS '创建时间';


--
-- Name: COLUMN embedding_models.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.embedding_models.updated_at IS '更新时间';


--
-- Name: COLUMN embedding_models.deleted_flag; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.embedding_models.deleted_flag IS '删除标记：false-活跃，true-已删除';


--
-- Name: embedding_models_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.embedding_models ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.embedding_models_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: eval_questions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.eval_questions (
    id integer NOT NULL,
    eval_set_id integer NOT NULL,
    category character varying(100) NOT NULL,
    question text NOT NULL,
    expected_keywords text NOT NULL,
    reference_answer text NOT NULL,
    dedupe_key character varying(64) NOT NULL,
    difficulty character varying(50),
    source character varying(200),
    notes text,
    deleted_flag boolean NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: eval_questions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.eval_questions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: eval_questions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.eval_questions_id_seq OWNED BY public.eval_questions.id;


--
-- Name: eval_sets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.eval_sets (
    id integer NOT NULL,
    name character varying(200) NOT NULL,
    description text,
    deleted_flag boolean NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: eval_sets_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.eval_sets_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: eval_sets_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.eval_sets_id_seq OWNED BY public.eval_sets.id;


--
-- Name: evaluation_baselines; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.evaluation_baselines (
    id integer NOT NULL,
    collection_name character varying(200) NOT NULL,
    run_id integer NOT NULL,
    deleted_flag boolean NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: evaluation_baselines_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.evaluation_baselines_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: evaluation_baselines_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.evaluation_baselines_id_seq OWNED BY public.evaluation_baselines.id;


--
-- Name: evaluation_results; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.evaluation_results (
    id integer NOT NULL,
    run_id integer NOT NULL,
    question_id character varying(100) NOT NULL,
    category character varying(100) NOT NULL,
    question text NOT NULL,
    reference_answer text,
    answer_preview text NOT NULL,
    latency_s double precision,
    context_count integer NOT NULL,
    keyword_recall double precision,
    context_hit_rate double precision,
    answer_relevance double precision,
    faithfulness double precision,
    context_precision double precision,
    context_recall double precision,
    error text,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: evaluation_results_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.evaluation_results_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: evaluation_results_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.evaluation_results_id_seq OWNED BY public.evaluation_results.id;


--
-- Name: evaluation_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.evaluation_runs (
    id integer NOT NULL,
    name character varying(200) NOT NULL,
    notes text,
    eval_framework character varying(50) NOT NULL,
    eval_set_name character varying(200) NOT NULL,
    collection_name character varying(200) NOT NULL,
    embedding_provider character varying(100) NOT NULL,
    embedding_model character varying(200) NOT NULL,
    llm_provider character varying(100) NOT NULL,
    llm_model character varying(200) NOT NULL,
    rerank_enabled boolean NOT NULL,
    eval_mode character varying(32) NOT NULL,
    sample_size integer NOT NULL,
    sample_strategy character varying(32) NOT NULL,
    selected_categories_text text,
    total_candidates integer NOT NULL,
    total_questions integer NOT NULL,
    success_count integer NOT NULL,
    avg_latency_s double precision NOT NULL,
    avg_keyword_recall double precision,
    avg_context_hit_rate double precision,
    avg_answer_relevance double precision,
    avg_faithfulness double precision,
    avg_context_precision double precision,
    avg_context_recall double precision,
    deleted_flag boolean NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: evaluation_runs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.evaluation_runs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: evaluation_runs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.evaluation_runs_id_seq OWNED BY public.evaluation_runs.id;


--
-- Name: evaluation_tasks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.evaluation_tasks (
    id integer NOT NULL,
    eval_set_id integer NOT NULL,
    collection_name character varying(200) NOT NULL,
    llm_provider character varying(100) NOT NULL,
    llm_model character varying(200) NOT NULL,
    rerank_enabled boolean NOT NULL,
    eval_mode character varying(32) NOT NULL,
    sample_size integer DEFAULT 100 NOT NULL,
    sample_strategy character varying(32) NOT NULL,
    selected_categories_text text,
    total_candidates integer NOT NULL,
    actual_sample_size integer NOT NULL,
    status character varying(20) NOT NULL,
    progress integer NOT NULL,
    progress_detail character varying(200) NOT NULL,
    run_id integer,
    error_message text,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    judge_enabled boolean DEFAULT false NOT NULL,
    judge_llm_config_id integer
);


--
-- Name: evaluation_tasks_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.evaluation_tasks_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: evaluation_tasks_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.evaluation_tasks_id_seq OWNED BY public.evaluation_tasks.id;


--
-- Name: llm_config; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.llm_config (
    id integer NOT NULL,
    provider character varying(64) NOT NULL,
    provider_display_name character varying(128) NOT NULL,
    model_name character varying(100) NOT NULL,
    model_display_name character varying(150) NOT NULL,
    model_type character varying(32) DEFAULT 'chat'::character varying NOT NULL,
    description text,
    base_url character varying(512),
    api_version character varying(64),
    region character varying(64),
    auth_type character varying(32) DEFAULT 'bearer'::character varying NOT NULL,
    max_input_tokens integer,
    max_output_tokens integer,
    context_window integer,
    support_vision boolean DEFAULT false,
    support_function boolean DEFAULT false,
    support_stream boolean DEFAULT true,
    parameters jsonb NOT NULL,
    is_enabled boolean DEFAULT true,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean DEFAULT false NOT NULL
);


--
-- Name: TABLE llm_config; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.llm_config IS '大语言模型配置表';


--
-- Name: COLUMN llm_config.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.id IS '主键ID';


--
-- Name: COLUMN llm_config.provider; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.provider IS '服务商：openai/zhipuai/bytedance等';


--
-- Name: COLUMN llm_config.provider_display_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.provider_display_name IS '服务商显示名称';


--
-- Name: COLUMN llm_config.model_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.model_name IS '模型名称（唯一标识）';


--
-- Name: COLUMN llm_config.model_display_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.model_display_name IS '模型显示名称';


--
-- Name: COLUMN llm_config.model_type; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.model_type IS '模型类型：chat/completion/image等';


--
-- Name: COLUMN llm_config.description; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.description IS '模型描述';


--
-- Name: COLUMN llm_config.base_url; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.base_url IS 'API基础URL';


--
-- Name: COLUMN llm_config.api_version; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.api_version IS 'API版本';


--
-- Name: COLUMN llm_config.region; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.region IS '区域';


--
-- Name: COLUMN llm_config.auth_type; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.auth_type IS '认证类型：bearer/api_key等';


--
-- Name: COLUMN llm_config.max_input_tokens; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.max_input_tokens IS '最大输入Token数';


--
-- Name: COLUMN llm_config.max_output_tokens; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.max_output_tokens IS '最大输出Token数';


--
-- Name: COLUMN llm_config.context_window; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.context_window IS '上下文窗口大小';


--
-- Name: COLUMN llm_config.support_vision; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.support_vision IS '是否支持视觉';


--
-- Name: COLUMN llm_config.support_function; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.support_function IS '是否支持函数调用';


--
-- Name: COLUMN llm_config.support_stream; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.support_stream IS '是否支持流式输出';


--
-- Name: COLUMN llm_config.parameters; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.parameters IS '模型参数（JSONB）：temperature/top_p等';


--
-- Name: COLUMN llm_config.is_enabled; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.is_enabled IS '是否启用';


--
-- Name: COLUMN llm_config.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.created_at IS '创建时间';


--
-- Name: COLUMN llm_config.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.updated_at IS '更新时间';


--
-- Name: COLUMN llm_config.deleted_flag; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.llm_config.deleted_flag IS '删除标记：false-活跃，true-已删除';


--
-- Name: llm_config_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.llm_config ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.llm_config_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: message_retrieval_details; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.message_retrieval_details (
    id bigint NOT NULL,
    message_id bigint NOT NULL,
    doc_id character varying(255),
    title text,
    raw_content text,
    score double precision,
    deleted_flag boolean DEFAULT false NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: TABLE message_retrieval_details; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.message_retrieval_details IS '检索详情表';


--
-- Name: COLUMN message_retrieval_details.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.message_retrieval_details.id IS '详情主键';


--
-- Name: COLUMN message_retrieval_details.message_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.message_retrieval_details.message_id IS '关联消息';


--
-- Name: COLUMN message_retrieval_details.doc_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.message_retrieval_details.doc_id IS '文档 ID';


--
-- Name: COLUMN message_retrieval_details.title; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.message_retrieval_details.title IS '文档标题';


--
-- Name: COLUMN message_retrieval_details.raw_content; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.message_retrieval_details.raw_content IS '命中文本（可截断）';


--
-- Name: COLUMN message_retrieval_details.score; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.message_retrieval_details.score IS '相关性分数';


--
-- Name: COLUMN message_retrieval_details.deleted_flag; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.message_retrieval_details.deleted_flag IS '软删除标记';


--
-- Name: COLUMN message_retrieval_details.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.message_retrieval_details.created_at IS '创建时间';


--
-- Name: COLUMN message_retrieval_details.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.message_retrieval_details.updated_at IS '更新时间';


--
-- Name: message_retrieval_details_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.message_retrieval_details ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.message_retrieval_details_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: messages; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.messages (
    id bigint NOT NULL,
    session_id bigint NOT NULL,
    client_message_id character varying(64),
    role character varying(20) NOT NULL,
    content text NOT NULL,
    thought_content text,
    rating boolean,
    total_tokens integer DEFAULT 0 NOT NULL,
    retrieval_refs jsonb DEFAULT '[]'::jsonb NOT NULL,
    statistics_data jsonb DEFAULT '{}'::jsonb NOT NULL,
    deleted_flag boolean DEFAULT false NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: TABLE messages; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.messages IS '消息表';


--
-- Name: COLUMN messages.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.messages.id IS '消息主键';


--
-- Name: COLUMN messages.session_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.messages.session_id IS '归属会话';


--
-- Name: COLUMN messages.client_message_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.messages.client_message_id IS '客户端消息ID（可选）';


--
-- Name: COLUMN messages.role; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.messages.role IS '角色: user/assistant/system';


--
-- Name: COLUMN messages.content; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.messages.content IS '消息内容';


--
-- Name: COLUMN messages.thought_content; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.messages.thought_content IS '推理/思考内容（可选）';


--
-- Name: COLUMN messages.rating; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.messages.rating IS '用户评价: TRUE/ FALSE / NULL';


--
-- Name: COLUMN messages.total_tokens; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.messages.total_tokens IS '该消息 token 数';


--
-- Name: COLUMN messages.retrieval_refs; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.messages.retrieval_refs IS '检索引用摘要（列表）';


--
-- Name: COLUMN messages.statistics_data; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.messages.statistics_data IS '统计信息（耗时/模型/消耗等）';


--
-- Name: COLUMN messages.deleted_flag; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.messages.deleted_flag IS '软删除标记';


--
-- Name: COLUMN messages.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.messages.created_at IS '创建时间';


--
-- Name: COLUMN messages.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.messages.updated_at IS '更新时间';


--
-- Name: messages_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.messages ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.messages_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: prompt_template; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.prompt_template (
    id integer NOT NULL,
    template_code character varying(64) NOT NULL,
    template_name character varying(100) NOT NULL,
    template_type smallint NOT NULL,
    language smallint DEFAULT 1 NOT NULL,
    version character varying(32) DEFAULT 'v1.0'::character varying NOT NULL,
    system_prompt text,
    user_prompt_template text NOT NULL,
    variables jsonb NOT NULL,
    example_input jsonb,
    example_output text,
    is_default boolean DEFAULT false NOT NULL,
    is_system boolean DEFAULT false NOT NULL,
    description text,
    is_enabled boolean DEFAULT true NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean DEFAULT false NOT NULL
);


--
-- Name: TABLE prompt_template; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.prompt_template IS '提示词模板表';


--
-- Name: COLUMN prompt_template.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.id IS '主键ID';


--
-- Name: COLUMN prompt_template.template_code; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.template_code IS '模板代码（唯一标识）';


--
-- Name: COLUMN prompt_template.template_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.template_name IS '模板名称';


--
-- Name: COLUMN prompt_template.template_type; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.template_type IS '模板类型：1-rag查询 2-查询重写 3-hyde 4-重排序 5-摘要 6-查询扩展 7-查询分解 8-问答 9-翻译 10-答案精炼 11-格式转换';


--
-- Name: COLUMN prompt_template.language; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.language IS '语言：1-中文 2-英文 3-多语言';


--
-- Name: COLUMN prompt_template.version; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.version IS '版本号';


--
-- Name: COLUMN prompt_template.system_prompt; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.system_prompt IS '系统提示词';


--
-- Name: COLUMN prompt_template.user_prompt_template; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.user_prompt_template IS '用户提示词模板';


--
-- Name: COLUMN prompt_template.variables; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.variables IS '模板变量定义（JSONB）';


--
-- Name: COLUMN prompt_template.example_input; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.example_input IS '示例输入数据（JSONB）';


--
-- Name: COLUMN prompt_template.example_output; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.example_output IS '示例输出结果';


--
-- Name: COLUMN prompt_template.is_default; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.is_default IS '是否为默认模板';


--
-- Name: COLUMN prompt_template.is_system; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.is_system IS '是否为系统模板（系统模板不可删除）';


--
-- Name: COLUMN prompt_template.description; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.description IS '模板描述说明';


--
-- Name: COLUMN prompt_template.is_enabled; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.is_enabled IS '模板是否启用';


--
-- Name: COLUMN prompt_template.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.created_at IS '创建时间';


--
-- Name: COLUMN prompt_template.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.updated_at IS '更新时间';


--
-- Name: COLUMN prompt_template.deleted_flag; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.prompt_template.deleted_flag IS '删除标记：false-活跃，true-已删除';


--
-- Name: prompt_template_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.prompt_template ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.prompt_template_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: qa_config_defaults; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.qa_config_defaults (
    id integer CONSTRAINT qa_config_defaults_new_id_not_null1 NOT NULL,
    name character varying(64) CONSTRAINT qa_config_defaults_new_name_not_null1 NOT NULL,
    description text,
    is_active boolean CONSTRAINT qa_config_defaults_new_is_active_not_null1 NOT NULL,
    fast_llm_config jsonb DEFAULT '{}'::jsonb CONSTRAINT qa_config_defaults_new_summary_llm_config_not_null NOT NULL,
    answer_llm_config jsonb DEFAULT '{}'::jsonb CONSTRAINT qa_config_defaults_new_answer_llm_config_not_null1 NOT NULL,
    retrieval_config jsonb DEFAULT '{}'::jsonb CONSTRAINT qa_config_defaults_new_retrieval_config_not_null1 NOT NULL,
    memory_config jsonb DEFAULT '{}'::jsonb CONSTRAINT qa_config_defaults_new_memory_config_not_null1 NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT qa_config_defaults_new_created_at_not_null1 NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT qa_config_defaults_new_updated_at_not_null1 NOT NULL,
    deleted_flag boolean DEFAULT false CONSTRAINT qa_config_defaults_new_deleted_flag_not_null1 NOT NULL,
    evaluation_llm_config jsonb NOT NULL
);


--
-- Name: TABLE qa_config_defaults; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.qa_config_defaults IS '问答配置默认值表';


--
-- Name: COLUMN qa_config_defaults.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.qa_config_defaults.id IS '主键ID';


--
-- Name: COLUMN qa_config_defaults.name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.qa_config_defaults.name IS '配置名称（唯一标识）';


--
-- Name: COLUMN qa_config_defaults.description; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.qa_config_defaults.description IS '配置描述';


--
-- Name: COLUMN qa_config_defaults.is_active; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.qa_config_defaults.is_active IS '是否为当前激活的配置';


--
-- Name: COLUMN qa_config_defaults.fast_llm_config; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.qa_config_defaults.fast_llm_config IS '快速 LLM 配置(JSONB)';


--
-- Name: COLUMN qa_config_defaults.answer_llm_config; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.qa_config_defaults.answer_llm_config IS '回答生成LLM配置(JSONB)，包含 llm_config_id 和 llm_parameters';


--
-- Name: COLUMN qa_config_defaults.retrieval_config; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.qa_config_defaults.retrieval_config IS '检索配置(JSONB)，包含 top_k、rerank 等字段';


--
-- Name: COLUMN qa_config_defaults.memory_config; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.qa_config_defaults.memory_config IS '记忆配置(JSONB)，包含 history_window_turns、rewrite/summary LLM 等字段';


--
-- Name: COLUMN qa_config_defaults.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.qa_config_defaults.created_at IS '创建时间';


--
-- Name: COLUMN qa_config_defaults.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.qa_config_defaults.updated_at IS '更新时间';


--
-- Name: COLUMN qa_config_defaults.deleted_flag; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.qa_config_defaults.deleted_flag IS '删除标记：false-活跃，true-已删除';


--
-- Name: qa_config_defaults_new_id_seq1; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.qa_config_defaults ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.qa_config_defaults_new_id_seq1
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: rerank_config; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.rerank_config (
    id bigint NOT NULL,
    provider character varying(64) NOT NULL,
    provider_display_name character varying(128) NOT NULL,
    model_name character varying(128) NOT NULL,
    model_display_name character varying(256) NOT NULL,
    description text,
    is_local boolean DEFAULT false NOT NULL,
    base_url character varying(512),
    auth_type character varying(32) DEFAULT 'bearer'::character varying,
    parameters jsonb NOT NULL,
    is_enabled boolean DEFAULT true NOT NULL,
    score_direction character varying(20) DEFAULT 'higher_better'::character varying,
    score_min real DEFAULT 0,
    score_max real DEFAULT 1,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean DEFAULT false NOT NULL
);


--
-- Name: TABLE rerank_config; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.rerank_config IS '重排序模型配置表';


--
-- Name: COLUMN rerank_config.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.rerank_config.id IS '主键ID';


--
-- Name: COLUMN rerank_config.provider; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.rerank_config.provider IS '服务商';


--
-- Name: COLUMN rerank_config.provider_display_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.rerank_config.provider_display_name IS '服务商显示名称';


--
-- Name: COLUMN rerank_config.model_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.rerank_config.model_name IS '模型名称（唯一标识）';


--
-- Name: COLUMN rerank_config.model_display_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.rerank_config.model_display_name IS '模型显示名称';


--
-- Name: COLUMN rerank_config.description; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.rerank_config.description IS '模型描述';


--
-- Name: COLUMN rerank_config.is_local; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.rerank_config.is_local IS '是否本地模型：false-云端，true-本地';


--
-- Name: COLUMN rerank_config.base_url; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.rerank_config.base_url IS 'API地址';


--
-- Name: COLUMN rerank_config.auth_type; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.rerank_config.auth_type IS '认证类型：bearer/api_key/none';


--
-- Name: COLUMN rerank_config.parameters; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.rerank_config.parameters IS '模型参数（JSONB）';


--
-- Name: COLUMN rerank_config.is_enabled; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.rerank_config.is_enabled IS '是否启用';


--
-- Name: COLUMN rerank_config.score_direction; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.rerank_config.score_direction IS '分数方向：higher_better（越大越好）/lower_better（越小越好）';


--
-- Name: COLUMN rerank_config.score_min; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.rerank_config.score_min IS '分数最小值（用于标准化）';


--
-- Name: COLUMN rerank_config.score_max; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.rerank_config.score_max IS '分数最大值（用于标准化）';


--
-- Name: COLUMN rerank_config.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.rerank_config.created_at IS '创建时间';


--
-- Name: COLUMN rerank_config.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.rerank_config.updated_at IS '更新时间';


--
-- Name: COLUMN rerank_config.deleted_flag; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.rerank_config.deleted_flag IS '删除标记：false-活跃，true-已删除';


--
-- Name: rerank_config_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.rerank_config ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.rerank_config_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id bigint NOT NULL,
    account character varying(50) NOT NULL,
    password_hash text NOT NULL,
    role character varying(20) DEFAULT 'user'::character varying NOT NULL,
    nickname character varying(100),
    avatar_url text,
    email character varying(255),
    deleted_flag boolean DEFAULT false NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: TABLE users; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.users IS '用户表';


--
-- Name: COLUMN users.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.id IS '用户主键';


--
-- Name: COLUMN users.account; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.account IS '登录账号（唯一）';


--
-- Name: COLUMN users.password_hash; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.password_hash IS '密码哈希（不可逆）';


--
-- Name: COLUMN users.role; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.role IS '角色: system/user';


--
-- Name: COLUMN users.nickname; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.nickname IS '昵称';


--
-- Name: COLUMN users.avatar_url; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.avatar_url IS '头像 URL';


--
-- Name: COLUMN users.email; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.email IS '邮箱';


--
-- Name: COLUMN users.deleted_flag; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.deleted_flag IS '软删除标记';


--
-- Name: COLUMN users.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.created_at IS '创建时间';


--
-- Name: COLUMN users.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.updated_at IS '更新时间';


--
-- Name: users_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.users ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.users_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: vector_database; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.vector_database (
    id integer NOT NULL,
    provider character varying(64) NOT NULL,
    provider_display_name character varying(128) NOT NULL,
    vector_db_name character varying(50) NOT NULL,
    vector_db_display_name character varying(100) NOT NULL,
    description text,
    is_local boolean DEFAULT true,
    parameters jsonb NOT NULL,
    enable boolean DEFAULT true,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean DEFAULT false NOT NULL
);


--
-- Name: TABLE vector_database; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.vector_database IS '向量数据库配置表';


--
-- Name: COLUMN vector_database.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.vector_database.id IS '主键ID';


--
-- Name: COLUMN vector_database.provider; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.vector_database.provider IS '服务商：chroma/milvus/pgvector等';


--
-- Name: COLUMN vector_database.provider_display_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.vector_database.provider_display_name IS '服务商显示名称';


--
-- Name: COLUMN vector_database.vector_db_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.vector_database.vector_db_name IS '向量库名称（唯一标识）';


--
-- Name: COLUMN vector_database.vector_db_display_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.vector_database.vector_db_display_name IS '展示名称';


--
-- Name: COLUMN vector_database.description; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.vector_database.description IS '描述';


--
-- Name: COLUMN vector_database.is_local; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.vector_database.is_local IS '是否为本地数据库：false-否，true-是';


--
-- Name: COLUMN vector_database.parameters; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.vector_database.parameters IS '配置参数元数据（JSONB）：包含widget/type/options等';


--
-- Name: COLUMN vector_database.enable; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.vector_database.enable IS '数据库是否启用：false-禁用，true-启用';


--
-- Name: COLUMN vector_database.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.vector_database.created_at IS '创建时间';


--
-- Name: COLUMN vector_database.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.vector_database.updated_at IS '更新时间';


--
-- Name: COLUMN vector_database.deleted_flag; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.vector_database.deleted_flag IS '删除标记：false-活跃，true-已删除';


--
-- Name: vector_database_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.vector_database ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.vector_database_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: collection_metadata id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_metadata ALTER COLUMN id SET DEFAULT nextval('public.collection_metadata_id_seq'::regclass);


--
-- Name: eval_questions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.eval_questions ALTER COLUMN id SET DEFAULT nextval('public.eval_questions_id_seq'::regclass);


--
-- Name: eval_sets id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.eval_sets ALTER COLUMN id SET DEFAULT nextval('public.eval_sets_id_seq'::regclass);


--
-- Name: evaluation_baselines id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.evaluation_baselines ALTER COLUMN id SET DEFAULT nextval('public.evaluation_baselines_id_seq'::regclass);


--
-- Name: evaluation_results id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.evaluation_results ALTER COLUMN id SET DEFAULT nextval('public.evaluation_results_id_seq'::regclass);


--
-- Name: evaluation_runs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.evaluation_runs ALTER COLUMN id SET DEFAULT nextval('public.evaluation_runs_id_seq'::regclass);


--
-- Name: evaluation_tasks id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.evaluation_tasks ALTER COLUMN id SET DEFAULT nextval('public.evaluation_tasks_id_seq'::regclass);


--
-- Data for Name: chunking_strategies; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.chunking_strategies (id, strategy_code, category, display_name, icon, class_path, description, use_cases, parameters, is_enable, created_at, updated_at, deleted_flag) VALUES (1, 'no_chunk', 'basic', '不切块', '📦', '无', '保留原始文档结构，不进行二次切分', '["已切片的文档或本身不随意可切分的文档，如：CSV、Excel等"]', '[]', true, '2025-12-18 03:18:25', '2026-01-11 10:01:54', false);
INSERT INTO public.chunking_strategies (id, strategy_code, category, display_name, icon, class_path, description, use_cases, parameters, is_enable, created_at, updated_at, deleted_flag) VALUES (2, 'simple', 'basic', '递归切块', '✂️', 'langchain_text_splitters.RecursiveCharacterTextSplitter', '递归切块（保留完整性）', '["快速处理"]', '[{"name": "separators", "type": "array", "label": "分段标识符", "widget": "select", "default": ["\\n\\n", "\\n"], "options": [{"desc": "按行切分，适用于日志、代码或简单列表", "label": "换行", "value": "\\n"}, {"desc": "标准段落切分，最常用的分块方式", "label": "2个换行", "value": "\\n\\n"}, {"desc": "按中文陈述句结束符切分", "label": "中文句号", "value": "。"}, {"desc": "按中文疑问句结束符切分", "label": "中文问号", "value": "？"}, {"desc": "按中文感叹句结束符切分", "label": "中文叹号", "value": "！"}, {"desc": "最细粒度的中文语义停顿，适用于极短分块", "label": "中文逗号", "value": "，"}, {"desc": "英文短句切分，建议保留空格以适配西文排版", "label": "英文逗号", "value": ", "}, {"desc": "按英文陈述句结束符切分（点+空格）", "label": "英文句号", "value": ". "}, {"desc": "按英文疑问句结束符切分", "label": "英文问号", "value": "? "}, {"desc": "按英文感叹句结束符切分", "label": "英文叹号", "value": "! "}, {"desc": "Markdown 或文档中常见的逻辑大章节分割", "label": "水平分割线", "value": "\\n---\\n"}, {"desc": "按表格行切分，适用于保护 Markdown 表格结构", "label": "表格行", "value": "|\\n"}, {"desc": "按代码逻辑块切分，适用于类、函数体的初步识别", "label": "代码块大括号", "value": "{\\n"}, {"desc": "适用于处理 TSV 数据或具有缩进层级的结构化文本", "label": "制表符", "value": "\\t"}, {"desc": "按列表项切分，适用于处理分条说明的文档", "label": "无序列表", "value": "\\n* "}, {"desc": "识别某些旧式文档或导出的 PDF 文本中的物理分页", "label": "分页符", "value": "\\f"}, {"desc": "适用于法律条文、技术规范等长句内部的逻辑切分", "label": "中文分号", "value": "；"}], "required": true, "description": "请选择或输入一个或多个分隔符，系统将按顺序尝试切分"}, {"name": "is_separator_regex", "type": "boolean", "label": "正则表达式", "widget": "switch", "default": false, "required": false, "description": "开启后将分段标识符视为正则表达式进行匹配"}, {"name": "keep_separator", "type": "string", "label": "保留分隔符", "widget": "select", "default": "end", "options": [{"desc": "切分后丢弃分隔符", "label": "不保留", "value": "false"}, {"desc": "分隔符附加在当前块末尾", "label": "保留在结尾", "value": "end"}, {"desc": "分隔符作为下一个块的开头", "label": "保留在开头", "value": "start"}], "required": false}, {"max": 10000, "min": 100, "name": "chunk_size", "step": 100, "type": "number", "label": "块大小", "widget": "input", "default": 1000, "required": true, "description": "设置每个分块的最大字符长度 (100-10000)"}, {"max": 1000, "min": 0, "name": "chunk_overlap", "step": 10, "type": "number", "label": "重叠大小", "widget": "input", "default": 200, "required": true, "description": "设置相邻块之间重复的字符数量"}]', true, '2025-12-18 03:18:25', '2026-01-11 10:01:54', false);
INSERT INTO public.chunking_strategies (id, strategy_code, category, display_name, icon, class_path, description, use_cases, parameters, is_enable, created_at, updated_at, deleted_flag) VALUES (3, 'layered', 'basic', 'Markdown切块', '🌳', 'langchain_text_splitters.MarkdownHeaderTextSplitter', '保留Markdown结构的切块', '["Markdown文件"]', '[{"name": "headers_to_split_on", "type": "array", "label": "层级识别配置", "widget": "array", "default": [{"name": "Header 1", "symbol": "#"}, {"name": "Header 2", "symbol": "##"}, {"name": "Header 3", "symbol": "###"}], "children": [{"name": "symbol", "type": "string", "label": "标题标识符", "widget": "input", "default": "#", "placeholder": "例如: # 或 ##"}, {"name": "name", "type": "string", "label": "元数据键名", "widget": "input", "default": "section", "placeholder": "存入 Metadata 的键名"}], "required": true, "description": "定义需要追踪并切分的 Markdown 标题（如 #, ##）"}, {"name": "include_headers", "type": "boolean", "label": "切块包含标题", "widget": "switch", "default": false, "required": false, "description": "是否在切块内容中包含层级标题（默认 False）"}, {"name": "strip_headers", "type": "boolean", "label": "剥离标题内容", "widget": "switch", "default": false, "required": false, "description": "从分块的正文中移除作为分隔符的标题行"}, {"name": "return_each_line", "type": "boolean", "label": "按行返回", "widget": "switch", "default": false, "required": false, "description": "将每一行文本作为独立 Document 返回"}]', true, '2025-12-19 09:57:04', '2026-01-11 10:01:54', false);
INSERT INTO public.chunking_strategies (id, strategy_code, category, display_name, icon, class_path, description, use_cases, parameters, is_enable, created_at, updated_at, deleted_flag) VALUES (4, 'semantic', 'semantic', '语义切块', '🧠', 'langchain_experimental.text_splitter.SemanticChunker', '基于语义相似度进行智能切块，自动识别语义边界，保持内容连贯性。相比固定字符切块，能更好地保留完整的语义单元，适合处理结构化程度较低的长文本。', '["长篇文章", "学术论文", "技术文档", "法律文书"]', '[{"name": "embedding_model", "type": "string", "label": "嵌入模型", "widget": "select", "default": null, "required": true, "description": "用于计算语义相似度的嵌入模型（从系统配置中选择）"}, {"name": "breakpoint_threshold_type", "type": "string", "label": "阈值类型", "widget": "select", "default": "percentile", "options": [{"desc": "按相似度分布的百分位划分，适合大多数场景。阈值越大，切块粒度越粗", "label": "百分位数", "value": "percentile"}, {"desc": "基于数据分布的标准差，适合数据分布均匀的情况", "label": "标准差", "value": "standard_deviation"}, {"desc": "使用四分位距（IQR），抗离群值干扰", "label": "四分位距", "value": "interquartile"}, {"desc": "基于语义变化梯度，保留强边界", "label": "梯度", "value": "gradient"}], "required": false}, {"max": 100, "min": 0, "name": "breakpoint_threshold_amount", "step": 5, "type": "number", "label": "阈值数值", "widget": "input", "default": 95, "required": false, "description": "阈值越大，切块粒度越粗（percentile 模式下为 0-100）"}, {"min": 100, "name": "max_iterations", "step": 100, "type": "number", "label": "最大迭代次数", "widget": "input", "default": 1000, "required": false, "description": "控制算法最大迭代次数，通常不需要调整"}]', true, '2026-01-10 14:25:28', '2026-01-11 10:01:54', false);


--
-- Data for Name: collection_metadata; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.collection_metadata (id, provider, vector_db_name, collection_name, embedding_provider, embedding_model, embedding_model_name, dimension, metadata_json, created_at, updated_at, deleted_flag) VALUES (1, 'Alibaba', 'DashVector', 'book', 'Alibaba', 'text-embedding-v4', 'text-embedding-v4', 1024, '{
          "provider": "Alibaba",
          "vector_db_name": "DashVector",
          "collection_name": "book",
          "embedding_models": {
            "primary": {
              "provider": "Alibaba",
              "model": "text-embedding-v4",
              "model_name": "text-embedding-v4",
              "dimension": 1024,
              "updated_at": "2026-04-27T09:51:03.172000"
            }
          }
        }', '2026-04-27 07:19:24.620814', '2026-04-27 09:51:03.172', false);
INSERT INTO public.collection_metadata (id, provider, vector_db_name, collection_name, embedding_provider, embedding_model, embedding_model_name, dimension, metadata_json, created_at, updated_at, deleted_flag) VALUES (2, 'Alibaba', 'DashVector', 'test', 'Alibaba', 'text-embedding-v3', 'text-embedding-v3', 1024, '{
          "provider": "Alibaba",
          "vector_db_name": "DashVector",
          "collection_name": "test",
          "embedding_models": {
            "primary": {
              "provider": "Alibaba",
              "model": "text-embedding-v3",
              "model_name": "text-embedding-v3",
              "dimension": 1024,
              "updated_at": "2026-01-20T16:11:36.738832"
            }
          }
        }', '2026-04-27 07:19:24.620814', '2026-01-20 16:11:36.738832', false);
INSERT INTO public.collection_metadata (id, provider, vector_db_name, collection_name, embedding_provider, embedding_model, embedding_model_name, dimension, metadata_json, created_at, updated_at, deleted_flag) VALUES (3, 'Zilliz', 'Milvus', 'book', 'Alibaba', 'text-embedding-v4', 'text-embedding-v4', 1024, '{
          "provider": "Zilliz",
          "vector_db_name": "Milvus",
          "collection_name": "book",
          "embedding_models": {
            "primary": {
              "provider": "Alibaba",
              "model": "text-embedding-v4",
              "model_name": "text-embedding-v4",
              "dimension": 1024,
              "updated_at": "2026-02-09T13:46:48.206214"
            }
          }
        }', '2026-04-27 07:19:24.620814', '2026-02-09 13:46:48.206214', false);
INSERT INTO public.collection_metadata (id, provider, vector_db_name, collection_name, embedding_provider, embedding_model, embedding_model_name, dimension, metadata_json, created_at, updated_at, deleted_flag) VALUES (4, 'Zilliz', 'Milvus', 'books', 'Alibaba', 'text-embedding-v4', 'text-embedding-v4', 1024, '{
          "provider": "Zilliz",
          "vector_db_name": "Milvus",
          "collection_name": "books",
          "embedding_models": {
            "primary": {
              "provider": "Alibaba",
              "model": "text-embedding-v4",
              "model_name": "text-embedding-v4",
              "dimension": 1024,
              "updated_at": "2026-02-07T14:02:33.792610"
            }
          }
        }', '2026-04-27 07:19:24.620814', '2026-02-07 14:02:33.79261', false);


--
-- Data for Name: document_loaders; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.document_loaders (id, loader_code, display_name, description, class_path, is_enable, parameters, created_at, updated_at, deleted_flag) VALUES (1, 'text_loader', 'TextLoader', '通用文本加载器', 'langchain_community.document_loaders.TextLoader', true, '[{"name": "encoding", "type": "string", "default": "utf-8"}]', '2025-12-18 08:47:48', '2025-12-29 10:12:39', false);
INSERT INTO public.document_loaders (id, loader_code, display_name, description, class_path, is_enable, parameters, created_at, updated_at, deleted_flag) VALUES (2, 'csv_loader', 'CSVLoader', 'CSV加载器', 'langchain_community.document_loaders.CSVLoader', true, '[{"name": "encoding", "type": "string", "default": "utf-8"}, {"name": "delimiter", "default": ","}]', '2025-12-29 10:08:35', '2025-12-29 10:12:39', false);
INSERT INTO public.document_loaders (id, loader_code, display_name, description, class_path, is_enable, parameters, created_at, updated_at, deleted_flag) VALUES (3, 'unstructured_excel_loader', 'UnstructuredExcel', '智能识别Excel结构', 'langchain_community.document_loaders.UnstructuredExcelLoader', true, '[{"name": "mode", "default": "single"}]', '2025-12-29 10:08:35', '2025-12-29 10:12:39', false);
INSERT INTO public.document_loaders (id, loader_code, display_name, description, class_path, is_enable, parameters, created_at, updated_at, deleted_flag) VALUES (4, 'json_loader', 'JSONLoader', 'jq查询提取JSON', 'langchain_community.document_loaders.JSONLoader', true, '[{"name": "jq_schema", "default": "."}]', '2025-12-18 08:47:48', '2025-12-29 10:12:39', false);
INSERT INTO public.document_loaders (id, loader_code, display_name, description, class_path, is_enable, parameters, created_at, updated_at, deleted_flag) VALUES (5, 'jsonl_loader', 'JSONLinesLoader', '每行一个JSON对象', 'langchain_community.document_loaders.JSONLoader', true, '[{"name": "json_lines", "default": true}]', '2025-12-18 08:47:48', '2025-12-29 10:12:39', false);
INSERT INTO public.document_loaders (id, loader_code, display_name, description, class_path, is_enable, parameters, created_at, updated_at, deleted_flag) VALUES (6, 'toml_loader', 'TomlLoader', 'TOML加载器', 'langchain_community.document_loaders.TomlLoader', true, '[]', '2025-12-18 08:47:48', '2025-12-29 10:12:39', false);
INSERT INTO public.document_loaders (id, loader_code, display_name, description, class_path, is_enable, parameters, created_at, updated_at, deleted_flag) VALUES (7, 'unstructured_xml_loader', 'UnstructuredXML', 'Unstructured XML加载器', 'langchain_community.document_loaders.UnstructuredXMLLoader', true, '[{"name": "mode", "default": "single"}]', '2025-12-18 08:47:48', '2025-12-29 10:12:39', false);
INSERT INTO public.document_loaders (id, loader_code, display_name, description, class_path, is_enable, parameters, created_at, updated_at, deleted_flag) VALUES (8, 'unstructured_markdown_loader', 'UnstructuredMarkdown', '支持Markdown结构识别', 'langchain_community.document_loaders.UnstructuredMarkdownLoader', true, '[{"name": "mode", "default": "single"}]', '2025-12-18 08:47:48', '2025-12-29 10:12:39', false);
INSERT INTO public.document_loaders (id, loader_code, display_name, description, class_path, is_enable, parameters, created_at, updated_at, deleted_flag) VALUES (9, 'unstructured_rtf_loader', 'UnstructuredRTF', 'Unstructured RTF加载', 'langchain_community.document_loaders.UnstructuredRTFLoader', true, '[{"name": "mode", "default": "single"}]', '2025-12-18 08:47:48', '2025-12-29 10:12:39', false);
INSERT INTO public.document_loaders (id, loader_code, display_name, description, class_path, is_enable, parameters, created_at, updated_at, deleted_flag) VALUES (10, 'docx2txt_loader', 'Docx2txt', '快速Word转文本', 'langchain_community.document_loaders.Docx2txtLoader', true, '[]', '2025-12-18 08:47:48', '2025-12-29 10:12:39', false);
INSERT INTO public.document_loaders (id, loader_code, display_name, description, class_path, is_enable, parameters, created_at, updated_at, deleted_flag) VALUES (11, 'pymupdf_loader', 'PyMuPDF', '快速PDF加载器', 'langchain_community.document_loaders.PyMuPDFLoader', true, '[{"name": "extraction_mode", "default": "text"}]', '2025-12-18 08:47:48', '2025-12-29 10:12:39', false);
INSERT INTO public.document_loaders (id, loader_code, display_name, description, class_path, is_enable, parameters, created_at, updated_at, deleted_flag) VALUES (12, 'unstructured_pdf_loader', 'UnstructuredPDF', '智能PDF结构识别', 'langchain_community.document_loaders.UnstructuredPDFLoader', true, '[{"name": "strategy", "default": "fast"}]', '2025-12-18 08:47:48', '2025-12-29 10:12:39', false);
INSERT INTO public.document_loaders (id, loader_code, display_name, description, class_path, is_enable, parameters, created_at, updated_at, deleted_flag) VALUES (13, 'unstructured_word_document_loader', 'UnstructuredWordDocument', '智能Word结构识别', 'langchain_community.document_loaders.UnstructuredWordDocumentLoader', true, '[{"name": "strategy", "default": "auto"}]', '2025-12-18 08:47:48', '2025-12-29 10:12:39', false);
INSERT INTO public.document_loaders (id, loader_code, display_name, description, class_path, is_enable, parameters, created_at, updated_at, deleted_flag) VALUES (14, 'unstructured_pptx_loader', 'UnstructuredPowerPoint', '智能PPT结构识别', 'langchain_community.document_loaders.UnstructuredPowerPointLoader', true, '[{"name": "mode", "default": "single"}]', '2025-12-18 08:47:48', '2025-12-29 10:12:39', false);
INSERT INTO public.document_loaders (id, loader_code, display_name, description, class_path, is_enable, parameters, created_at, updated_at, deleted_flag) VALUES (15, 'pymupdf4llm_loader', 'PyMuPDF4LLM', 'PDF转Markdown', 'pymupdf4llm', true, '[{"name": "hdr_info", "default": true}]', '2025-12-26 10:13:40', '2025-12-29 10:12:39', false);


--
-- Data for Name: embedding_models; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.embedding_models (id, provider, provider_display_name, model_name, model_display_name, is_local, description, dimensions, max_input_length, tokenizer_path, is_enabled, created_at, updated_at, deleted_flag) VALUES (10, 'Z.ai', '智谱AI', 'embedding-3', 'embedding-3', false, '智谱AI最新旗舰，支持高维', '[256, 512, 1024, 2048]', 3072, 'THUDM/glm-4-9b', false, '2025-12-23 10:45:27', '2026-04-27 09:33:14.045193', false);
INSERT INTO public.embedding_models (id, provider, provider_display_name, model_name, model_display_name, is_local, description, dimensions, max_input_length, tokenizer_path, is_enabled, created_at, updated_at, deleted_flag) VALUES (11, 'Z.ai', '智谱AI', 'embedding-2', 'embedding-2', false, '第二代稳定版', '[1024]', 512, 'THUDM/chatglm3-6b', false, '2025-12-23 10:45:27', '2026-04-27 09:33:14.560388', false);
INSERT INTO public.embedding_models (id, provider, provider_display_name, model_name, model_display_name, is_local, description, dimensions, max_input_length, tokenizer_path, is_enabled, created_at, updated_at, deleted_flag) VALUES (32, 'HuggingFace', 'HuggingFace', 'BAAI/bge-m3', 'bge-m3', true, 'BGE-M3 是目前最强大的多语言嵌入模型，支持 100+ 种语言，最高支持 8192 tokens 输入。具备稠密、稀疏、多向量三种检索模式，在中文、英文及跨语言检索任务上表现优异。适用于 RAG、长文档检索、语义搜索等场景。', '[1024]', 8192, 'BAAI/bge-m3', false, '2026-01-14 10:05:57', '2026-05-15 10:58:11.877964', false);
INSERT INTO public.embedding_models (id, provider, provider_display_name, model_name, model_display_name, is_local, description, dimensions, max_input_length, tokenizer_path, is_enabled, created_at, updated_at, deleted_flag) VALUES (33, 'HuggingFace', 'HuggingFace', 'BAAI/bge-large-zh-v1.5', 'bge-large-zh-v1.5', true, 'BGE-large-zh-v1.5 是专为中文优化的大型嵌入模型，在中文语义理解、检索等任务上表现卓越。模型参数量大，精度高，适合对质量要求高的纯中文应用场景。', '[1024]', 512, 'BAAI/bge-large-zh-v1.5', false, '2026-01-14 10:05:57', '2026-05-15 10:58:12.422663', false);
INSERT INTO public.embedding_models (id, provider, provider_display_name, model_name, model_display_name, is_local, description, dimensions, max_input_length, tokenizer_path, is_enabled, created_at, updated_at, deleted_flag) VALUES (34, 'HuggingFace', 'HuggingFace', 'BAAI/bge-base-zh-v1.5', 'bge-base-zh-v1.5', true, 'BGE-base-zh-v1.5 是轻量级中文嵌入模型，在保持良好性能的同时大幅降低计算资源消耗。适合高并发、资源受限的环境，是性能与效率的最佳平衡选择。', '[768]', 512, 'BAAI/bge-base-zh-v1.5', false, '2026-01-14 10:05:57', '2026-05-15 10:58:12.872931', false);
INSERT INTO public.embedding_models (id, provider, provider_display_name, model_name, model_display_name, is_local, description, dimensions, max_input_length, tokenizer_path, is_enabled, created_at, updated_at, deleted_flag) VALUES (4, 'Alibaba', '阿里云', 'text-embedding-v4', 'text-embedding-v4', false, '最新旗舰Qwen3内核，支持8k+长文，支持全动态维度(64-2048)', '[1024, 2048, 1536, 768, 512, 256, 128, 64]', 8192, 'Qwen/Qwen3-Embedding-8B', true, '2025-12-23 10:45:27', '2026-05-15 11:05:22.087668', false);
INSERT INTO public.embedding_models (id, provider, provider_display_name, model_name, model_display_name, is_local, description, dimensions, max_input_length, tokenizer_path, is_enabled, created_at, updated_at, deleted_flag) VALUES (5, 'Alibaba', '阿里云', 'text-embedding-v3', 'text-embedding-v3', false, '支持Matryoshka动态维度(64-1024)；支持50+主流语种', '[1024, 768, 512, 256, 128, 64]', 8192, 'Qwen/Qwen3-Embedding-8B', true, '2025-12-23 10:45:27', '2026-05-15 11:05:22.58711', false);
INSERT INTO public.embedding_models (id, provider, provider_display_name, model_name, model_display_name, is_local, description, dimensions, max_input_length, tokenizer_path, is_enabled, created_at, updated_at, deleted_flag) VALUES (6, 'Alibaba', '阿里云', 'text-embedding-v2', 'text-embedding-v2', false, '经典平衡模型，10语种', '[1536]', 2048, 'Alibaba-NLP/gte-multilingual-base', true, '2025-12-23 10:45:27', '2026-05-15 11:05:23.019196', false);
INSERT INTO public.embedding_models (id, provider, provider_display_name, model_name, model_display_name, is_local, description, dimensions, max_input_length, tokenizer_path, is_enabled, created_at, updated_at, deleted_flag) VALUES (7, 'Alibaba', '阿里云', 'text-embedding-v1', 'text-embedding-v1', false, '基础款模型', '[1536]', 2048, 'Alibaba-NLP/gte-multilingual-base', true, '2025-12-23 10:45:27', '2026-05-15 11:05:23.468992', false);
INSERT INTO public.embedding_models (id, provider, provider_display_name, model_name, model_display_name, is_local, description, dimensions, max_input_length, tokenizer_path, is_enabled, created_at, updated_at, deleted_flag) VALUES (8, 'Alibaba', '阿里云', 'text-embedding-async-v2', 'text-embedding-async-v2', false, '离线异步接口专用，支持 100k tokens 超大上下文', '[1536]', 100000, 'Alibaba-NLP/gte-multilingual-base', true, '2025-12-23 10:45:27', '2026-05-15 11:05:24.015936', false);
INSERT INTO public.embedding_models (id, provider, provider_display_name, model_name, model_display_name, is_local, description, dimensions, max_input_length, tokenizer_path, is_enabled, created_at, updated_at, deleted_flag) VALUES (9, 'Alibaba', '阿里云', 'text-embedding-async-v1', 'text-embedding-async-v1', false, '离线异步接口基础版', '[1536]', 2048, 'Alibaba-NLP/gte-multilingual-base', true, '2025-12-23 10:45:27', '2026-05-15 11:05:24.670751', false);


--
-- Data for Name: evaluation_baselines; Type: TABLE DATA; Schema: public; Owner: -
--



--
-- Data for Name: llm_config; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.llm_config (id, provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_version, region, auth_type, max_input_tokens, max_output_tokens, context_window, support_vision, support_function, support_stream, parameters, is_enabled, created_at, updated_at, deleted_flag) VALUES (2, 'Bytedance', '字节跳动', 'doubao-seed-1-6-lite-251015', 'Doubao Seed 1.6 Lite', 'chat', '豆包1.6轻量版，高性价比', 'http://ark.cn-beijing.volces.com/api/v3', NULL, 'cn-beijing', 'bearer', 256000, 8192, 256000, false, true, true, '[{"max": 1, "min": 0, "name": "temperature", "step": 0.01, "type": "number", "label": "采样温度", "widget": "input", "default": 0.7, "required": false, "description": "控制输出的随机性，越高越随机"}, {"max": 1, "min": 0, "name": "top_p", "step": 0.01, "type": "number", "label": "核采样概率", "widget": "input", "default": 0.9, "required": false, "description": "核采样概率，控制采样广度"}, {"max": 8192, "min": 1, "name": "max_tokens", "type": "number", "label": "最大生成 Tokens", "widget": "input", "default": 2048, "required": false, "description": "最大生成的 token 数量"}, {"name": "stream", "type": "boolean", "label": "流式输出", "widget": "switch", "default": false, "required": false, "description": "是否启用流式输出"}, {"name": "thinking", "type": "string", "label": "深度思考模式", "widget": "select", "default": "enabled", "options": [{"label": "启用", "value": "enabled"}, {"label": "禁用", "value": "disabled"}], "required": false, "description": "深度思考控制"}, {"name": "reasoning_effort", "type": "string", "label": "推理强度", "widget": "select", "default": "medium", "options": [{"label": "关闭", "value": "minimal"}, {"label": "轻量", "value": "low"}, {"label": "均衡", "value": "medium"}, {"label": "深度", "value": "high"}], "required": false, "description": "思维链长度控制"}]', false, '2026-01-11 09:15:54', '2026-04-27 09:31:00.375209', false);
INSERT INTO public.llm_config (id, provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_version, region, auth_type, max_input_tokens, max_output_tokens, context_window, support_vision, support_function, support_stream, parameters, is_enabled, created_at, updated_at, deleted_flag) VALUES (3, 'Bytedance', '字节跳动', 'doubao-seed-1-6-flash-250828', 'Doubao Seed 1.6 Flash', 'chat', '豆包1.6极速版，响应速度最快', 'http://ark.cn-beijing.volces.com/api/v3', NULL, 'cn-beijing', 'bearer', 256000, 4096, 256000, false, true, true, '[{"max": 1, "min": 0, "name": "temperature", "step": 0.01, "type": "number", "label": "采样温度", "widget": "input", "default": 0.7, "required": false, "description": "控制输出的随机性，越高越随机"}, {"max": 1, "min": 0, "name": "top_p", "step": 0.01, "type": "number", "label": "核采样概率", "widget": "input", "default": 0.9, "required": false, "description": "核采样概率，控制采样广度"}, {"max": 4096, "min": 1, "name": "max_tokens", "type": "number", "label": "最大生成 Tokens", "widget": "input", "default": 2048, "required": false, "description": "最大生成的 token 数量"}, {"name": "stream", "type": "boolean", "label": "流式输出", "widget": "switch", "default": false, "required": false, "description": "是否启用流式输出"}, {"name": "thinking", "type": "string", "label": "深度思考模式", "widget": "select", "default": "enabled", "options": [{"label": "启用", "value": "enabled"}, {"label": "禁用", "value": "disabled"}], "required": false, "description": "深度思考控制"}, {"name": "reasoning_effort", "type": "string", "label": "推理强度", "widget": "select", "default": "medium", "options": [{"label": "关闭", "value": "minimal"}, {"label": "轻量", "value": "low"}, {"label": "均衡", "value": "medium"}, {"label": "深度", "value": "high"}], "required": false, "description": "思维链长度控制"}]', false, '2026-01-11 09:15:54', '2026-04-27 09:31:00.909126', false);
INSERT INTO public.llm_config (id, provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_version, region, auth_type, max_input_tokens, max_output_tokens, context_window, support_vision, support_function, support_stream, parameters, is_enabled, created_at, updated_at, deleted_flag) VALUES (4, 'Bytedance', '字节跳动', 'doubao-lite-32k-character-250228', 'Doubao Lite 32K', 'chat', '豆包Lite基础版本，32K上下文', 'http://ark.cn-beijing.volces.com/api/v3', NULL, 'cn-beijing', 'bearer', 32000, 4096, 32000, false, true, true, '[{"max": 1, "min": 0, "name": "temperature", "step": 0.01, "type": "number", "label": "采样温度", "widget": "input", "default": 0.7, "required": false, "description": "控制输出的随机性，越高越随机"}, {"max": 1, "min": 0, "name": "top_p", "step": 0.01, "type": "number", "label": "核采样概率", "widget": "input", "default": 0.9, "required": false, "description": "核采样概率，控制采样广度"}, {"max": 4096, "min": 1, "name": "max_tokens", "type": "number", "label": "最大生成 Tokens", "widget": "input", "default": 2048, "required": false, "description": "最大生成的 token 数量"}, {"name": "stream", "type": "boolean", "label": "流式输出", "widget": "switch", "default": false, "required": false, "description": "是否启用流式输出"}]', false, '2026-01-11 09:15:54', '2026-04-27 09:31:01.858726', false);
INSERT INTO public.llm_config (id, provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_version, region, auth_type, max_input_tokens, max_output_tokens, context_window, support_vision, support_function, support_stream, parameters, is_enabled, created_at, updated_at, deleted_flag) VALUES (7, 'Alibaba', '阿里云', 'qwen-plus', 'Qwen Plus', 'chat', 'Qwen3 Plus版本，能力均衡，百万级上下文，支持思考模式', 'https://dashscope.aliyuncs.com/compatible-mode/v1', NULL, NULL, 'bearer', 997952, 32768, 1000000, false, true, true, '[{"max": 2, "min": 0, "name": "temperature", "step": 0.01, "type": "number", "label": "采样温度", "widget": "input", "default": 1, "required": false, "description": "控制生成文本的随机性，范围0~2。温度越高越随机，越低越确定"}, {"max": 1, "min": 0, "name": "top_p", "step": 0.01, "type": "number", "label": "核采样概率", "widget": "input", "default": 0.8, "required": false, "description": "核采样概率，控制采样广度"}, {"max": 100, "min": 0, "name": "top_k", "step": 1, "type": "number", "label": "Top-K采样", "widget": "input", "default": 0, "required": false, "description": "采样候选集大小，默认0表示不启用top_k策略，仅top_p生效"}, {"max": 32768, "min": 1, "name": "max_tokens", "type": "number", "label": "最大生成Tokens", "widget": "input", "default": 32768, "required": false, "description": "最大生成的token数量，Qwen3 Plus最大支持32768"}, {"max": 2, "min": 1, "name": "repetition_penalty", "step": 0.01, "type": "number", "label": "重复惩罚", "widget": "input", "default": 1, "required": false, "description": "控制生成重复性，1.0表示不惩罚，值越大重复越少"}, {"name": "result_format", "type": "string", "label": "结果格式", "widget": "select", "default": "message", "options": ["message", "text"], "required": false, "description": "返回格式：message（消息格式）或text（纯文本）"}, {"max": 9223372036854775807, "min": 0, "name": "seed", "step": 1, "type": "number", "label": "随机种子", "widget": "input", "default": null, "required": false, "description": "随机种子，相同种子和其他参数不变时尽可能返回相同结果"}, {"name": "stop", "type": "array", "label": "停止词", "widget": "tags", "default": null, "required": false, "description": "停止词列表，生成遇到这些词时停止，支持字符串或token id"}, {"name": "enable_thinking", "type": "boolean", "label": "启用思考模式", "widget": "switch", "default": false, "required": false, "description": "是否开启思考模式以获得更好的推理效果（Qwen3系列）"}, {"name": "stream", "type": "boolean", "label": "流式输出", "widget": "switch", "default": false, "required": false, "description": "是否启用服务器发送事件(SSE)流式输出"}]', true, '2026-01-11 09:37:37', '2026-01-27 05:37:06', false);
INSERT INTO public.llm_config (id, provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_version, region, auth_type, max_input_tokens, max_output_tokens, context_window, support_vision, support_function, support_stream, parameters, is_enabled, created_at, updated_at, deleted_flag) VALUES (8, 'Alibaba', '阿里云', 'qwen-flash', 'Qwen Flash', 'chat', 'Qwen3 Flash版本，速度最快、成本极低，百万级上下文，支持思考模式', 'https://dashscope.aliyuncs.com/compatible-mode/v1', NULL, NULL, 'bearer', 997952, 32768, 1000000, false, true, true, '[{"max": 2, "min": 0, "name": "temperature", "step": 0.01, "type": "number", "label": "采样温度", "widget": "input", "default": 1, "required": false, "description": "控制生成文本的随机性，范围0~2。温度越高越随机，越低越确定"}, {"max": 1, "min": 0, "name": "top_p", "step": 0.01, "type": "number", "label": "核采样概率", "widget": "input", "default": 0.8, "required": false, "description": "核采样概率，控制采样广度"}, {"max": 100, "min": 0, "name": "top_k", "step": 1, "type": "number", "label": "Top-K采样", "widget": "input", "default": 0, "required": false, "description": "采样候选集大小，默认0表示不启用top_k策略，仅top_p生效"}, {"max": 32768, "min": 1, "name": "max_tokens", "type": "number", "label": "最大生成Tokens", "widget": "input", "default": 32768, "required": false, "description": "最大生成的token数量，qwen-flash最大支持32768"}, {"max": 2, "min": 1, "name": "repetition_penalty", "step": 0.01, "type": "number", "label": "重复惩罚", "widget": "input", "default": 1, "required": false, "description": "控制生成重复性，1.0表示不惩罚，值越大重复越少"}, {"name": "result_format", "type": "string", "label": "结果格式", "widget": "select", "default": "message", "options": ["message", "text"], "required": false, "description": "返回格式：message（消息格式）或text（纯文本）"}, {"max": 9223372036854775807, "min": 0, "name": "seed", "step": 1, "type": "number", "label": "随机种子", "widget": "input", "default": null, "required": false, "description": "随机种子，相同种子和其他参数不变时尽可能返回相同结果"}, {"name": "stop", "type": "array", "label": "停止词", "widget": "tags", "default": null, "required": false, "description": "停止词列表，生成遇到这些词时停止，支持字符串或token id"}, {"name": "enable_thinking", "type": "boolean", "label": "启用思考模式", "widget": "switch", "default": false, "required": false, "description": "是否开启思考模式以获得更好的推理效果（Qwen3系列）"}, {"name": "stream", "type": "boolean", "label": "流式输出", "widget": "switch", "default": false, "required": false, "description": "是否启用服务器发送事件(SSE)流式输出"}]', true, '2026-01-11 09:37:37', '2026-01-27 05:37:06', false);
INSERT INTO public.llm_config (id, provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_version, region, auth_type, max_input_tokens, max_output_tokens, context_window, support_vision, support_function, support_stream, parameters, is_enabled, created_at, updated_at, deleted_flag) VALUES (9, 'Alibaba', '阿里云', 'qwen-turbo', 'Qwen Turbo', 'chat', 'Qwen3 Turbo版本，支持百万级上下文，支持思考模式', 'https://dashscope.aliyuncs.com/compatible-mode/v1', NULL, NULL, 'bearer', 997952, 16384, 1000000, false, true, true, '[{"max": 2, "min": 0, "name": "temperature", "step": 0.01, "type": "number", "label": "采样温度", "widget": "input", "default": 1, "required": false, "description": "控制生成文本的随机性，范围0~2。温度越高越随机，越低越确定"}, {"max": 1, "min": 0, "name": "top_p", "step": 0.01, "type": "number", "label": "核采样概率", "widget": "input", "default": 0.8, "required": false, "description": "核采样概率，控制采样广度"}, {"max": 100, "min": 0, "name": "top_k", "step": 1, "type": "number", "label": "Top-K采样", "widget": "input", "default": 0, "required": false, "description": "采样候选集大小，默认0表示不启用top_k策略，仅top_p生效"}, {"max": 16384, "min": 1, "name": "max_tokens", "type": "number", "label": "最大生成Tokens", "widget": "input", "default": 16384, "required": false, "description": "最大生成的token数量，qwen-turbo最大支持16384"}, {"max": 2, "min": 1, "name": "repetition_penalty", "step": 0.01, "type": "number", "label": "重复惩罚", "widget": "input", "default": 1, "required": false, "description": "控制生成重复性，1.0表示不惩罚，值越大重复越少"}, {"name": "result_format", "type": "string", "label": "结果格式", "widget": "select", "default": "message", "options": ["message", "text"], "required": false, "description": "返回格式：message（消息格式）或text（纯文本）"}, {"max": 9223372036854775807, "min": 0, "name": "seed", "step": 1, "type": "number", "label": "随机种子", "widget": "input", "default": null, "required": false, "description": "随机种子，相同种子和其他参数不变时尽可能返回相同结果"}, {"name": "stop", "type": "array", "label": "停止词", "widget": "tags", "default": null, "required": false, "description": "停止词列表，生成遇到这些词时停止，支持字符串或token id"}, {"name": "enable_search", "type": "boolean", "label": "启用联网搜索", "widget": "switch", "default": false, "required": false, "description": "是否启用网络搜索（夸克搜索），仅在首轮对话效果最佳"}, {"name": "enable_thinking", "type": "boolean", "label": "启用思考模式", "widget": "switch", "default": false, "required": false, "description": "是否开启思考模式以获得更好的推理效果（Qwen3系列）"}, {"name": "stream", "type": "boolean", "label": "流式输出", "widget": "switch", "default": false, "required": false, "description": "是否启用服务器发送事件(SSE)流式输出"}]', true, '2026-01-11 09:37:37', '2026-01-27 05:37:06', false);
INSERT INTO public.llm_config (id, provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_version, region, auth_type, max_input_tokens, max_output_tokens, context_window, support_vision, support_function, support_stream, parameters, is_enabled, created_at, updated_at, deleted_flag) VALUES (10, 'Alibaba', '阿里云', 'qwen-max', 'Qwen Max', 'chat', '通义千问 Max 系列（Qwen2.5-Max），效果最好的模型之一，适合复杂任务，Batch调用半价', 'https://dashscope.aliyuncs.com/compatible-mode/v1', NULL, NULL, 'bearer', 258048, 65536, 262144, false, true, true, '[{"max": 2, "min": 0, "name": "temperature", "step": 0.01, "type": "number", "label": "采样温度", "widget": "input", "default": 1, "required": false, "description": "控制生成文本的随机性，范围0~2。温度越高越随机，越低越确定"}, {"max": 1, "min": 0, "name": "top_p", "step": 0.01, "type": "number", "label": "核采样概率", "widget": "input", "default": 0.8, "required": false, "description": "核采样概率，控制采样广度"}, {"max": 100, "min": 0, "name": "top_k", "step": 1, "type": "number", "label": "Top-K采样", "widget": "input", "default": 0, "required": false, "description": "采样候选集大小，默认0表示不启用top_k策略，仅top_p生效"}, {"max": 8192, "min": 1, "name": "max_tokens", "type": "number", "label": "最大生成Tokens", "widget": "input", "default": 8192, "required": false, "description": "最大生成的token数量，qwen-max最大支持8192"}, {"max": 2, "min": 1, "name": "repetition_penalty", "step": 0.01, "type": "number", "label": "重复惩罚", "widget": "input", "default": 1, "required": false, "description": "控制生成重复性，1.0表示不惩罚，值越大重复越少"}, {"name": "result_format", "type": "string", "label": "结果格式", "widget": "select", "default": "message", "options": ["message", "text"], "required": false, "description": "返回格式：message（消息格式）或text（纯文本）"}, {"max": 9223372036854775807, "min": 0, "name": "seed", "step": 1, "type": "number", "label": "随机种子", "widget": "input", "default": null, "required": false, "description": "随机种子，相同种子和其他参数不变时尽可能返回相同结果"}, {"name": "stop", "type": "array", "label": "停止词", "widget": "tags", "default": null, "required": false, "description": "停止词列表，生成遇到这些词时停止，支持字符串或token id"}, {"name": "stream", "type": "boolean", "label": "流式输出", "widget": "switch", "default": false, "required": false, "description": "是否启用服务器发送事件(SSE)流式输出"}]', true, '2026-01-11 09:37:37', '2026-01-27 05:37:06', false);
INSERT INTO public.llm_config (id, provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_version, region, auth_type, max_input_tokens, max_output_tokens, context_window, support_vision, support_function, support_stream, parameters, is_enabled, created_at, updated_at, deleted_flag) VALUES (6, 'DeepSeek', '深度思考', 'deepseek-reasoner', 'DeepSeek V3.2 Reasoner', 'chat', 'DeepSeek-V3.2 思考模式，带Chain of Thought推理，128K上下文，适合复杂推理任务', 'https://api.deepseek.com', NULL, NULL, 'bearer', 128000, 65536, 128000, false, true, true, '[{"max": 65536, "min": 1, "name": "max_tokens", "type": "number", "label": "最大生成Tokens", "widget": "input", "default": 32768, "required": false, "description": "最大输出长度（包含COT部分），默认32K，最大64K"}, {"name": "stop", "type": "array", "label": "停止词", "widget": "tags", "default": null, "required": false, "description": "停止词列表，最多16个，生成遇到这些词时停止"}, {"name": "stream", "type": "boolean", "label": "流式输出", "widget": "switch", "default": false, "required": false, "description": "是否启用流式输出"}]', false, '2026-01-19 02:00:00', '2026-05-15 17:09:03.491386', false);
INSERT INTO public.llm_config (id, provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_version, region, auth_type, max_input_tokens, max_output_tokens, context_window, support_vision, support_function, support_stream, parameters, is_enabled, created_at, updated_at, deleted_flag) VALUES (11, 'Alibaba', '阿里云', 'opennlu-v1', 'OpenNLU V1', 'chat', 'OpenNLU 是阿里云的开放域文本理解大模型，适用于中文、英文零样本条件下进行文本理解任务，如信息抽取、文本分类等。支持抽取和分类两种任务类型。', 'https://dashscope.aliyuncs.com/api/v1/services/nlp/nlu/understanding', 'v1', NULL, 'bearer', 1024, 1024, 1024, false, false, false, '[{"name": "model", "type": "string", "label": "模型名称", "widget": "input", "default": "opennlu-v1", "required": true, "description": "指明需要调用的模型，固定为 opennlu-v1"}, {"name": "task", "type": "string", "label": "任务类型", "widget": "select", "default": "extraction", "options": ["extraction", "classification"], "required": false, "description": "任务类型，可选项是 extraction（信息抽取）或 classification（文本分类），默认是 extraction"}, {"name": "sentence", "type": "string", "label": "输入文本", "widget": "textarea", "default": "", "required": true, "description": "用户输入的需要处理的文本内容，支持中英文。最长限制1024个tokens（为input所有字段的总和）"}, {"name": "labels", "type": "string", "label": "标签配置", "widget": "input", "default": "", "required": true, "description": "对于抽取任务：label为需要抽取的类型名称，用中文逗号分隔（如：人名，地名）。对于分类任务：label为分类体系，用中文逗号分隔（如：体育新闻，娱乐新闻）"}]', true, '2026-01-11 09:37:37', '2026-01-22 09:46:23', false);
INSERT INTO public.llm_config (id, provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_version, region, auth_type, max_input_tokens, max_output_tokens, context_window, support_vision, support_function, support_stream, parameters, is_enabled, created_at, updated_at, deleted_flag) VALUES (13, 'Z.ai', '智谱AI', 'glm-4.6', 'GLM-4.6', 'chat', '智谱旗舰模型，355B参数MoE架构，200K上下文，代码/推理/智能体能力全面提升，支持混合推理模式', 'https://open.bigmodel.cn/api/paas/v4', NULL, NULL, 'bearer', 200000, 16384, 200000, false, true, true, '[{"max": 1, "min": 0, "name": "temperature", "step": 0.01, "type": "number", "label": "采样温度", "widget": "input", "default": 0.95, "required": false, "description": "控制输出的随机性，范围0~1"}, {"max": 1, "min": 0, "name": "top_p", "step": 0.01, "type": "number", "label": "核采样概率", "widget": "input", "default": 0.7, "required": false, "description": "核采样概率，控制采样广度"}, {"max": 16384, "min": 1, "name": "max_tokens", "type": "number", "label": "最大生成Tokens", "widget": "input", "default": 4096, "required": false, "description": "最大生成的token数量"}, {"name": "thinking", "type": "object", "label": "思考模式", "widget": "select", "default": {"type": "enabled"}, "options": [{"type": "enabled"}, {"type": "disabled"}], "required": false, "description": "启用/禁用深度思考模式"}, {"name": "stop", "type": "array", "label": "停止词", "widget": "tags", "default": null, "required": false, "description": "停止词列表，生成遇到这些词时停止"}, {"name": "stream", "type": "boolean", "label": "流式输出", "widget": "switch", "default": false, "required": false, "description": "是否启用流式输出"}]', false, '2026-01-19 02:00:00', '2026-05-15 17:08:57.439923', false);
INSERT INTO public.llm_config (id, provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_version, region, auth_type, max_input_tokens, max_output_tokens, context_window, support_vision, support_function, support_stream, parameters, is_enabled, created_at, updated_at, deleted_flag) VALUES (1, 'Bytedance', '字节跳动', 'doubao-seed-1-6-251015', 'Doubao Seed 1.6', 'chat', '豆包1.6最新版本，综合能力强', 'http://ark.cn-beijing.volces.com/api/v3', NULL, 'cn-beijing', 'bearer', 256000, 8192, 256000, false, true, true, '[{"max": 1, "min": 0, "name": "temperature", "step": 0.01, "type": "number", "label": "采样温度", "widget": "input", "default": 0.7, "required": false, "description": "控制输出的随机性，越高越随机"}, {"max": 1, "min": 0, "name": "top_p", "step": 0.01, "type": "number", "label": "核采样概率", "widget": "input", "default": 0.9, "required": false, "description": "核采样概率，控制采样广度"}, {"max": 8192, "min": 1, "name": "max_tokens", "type": "number", "label": "最大生成 Tokens", "widget": "input", "default": 2048, "required": false, "description": "最大生成的 token 数量"}, {"name": "stream", "type": "boolean", "label": "流式输出", "widget": "switch", "default": false, "required": false, "description": "是否启用流式输出"}, {"name": "thinking", "type": "string", "label": "深度思考模式", "widget": "select", "default": "enabled", "options": [{"label": "启用", "value": "enabled"}, {"label": "禁用", "value": "disabled"}, {"label": "自动", "value": "auto"}], "required": false, "description": "深度思考控制"}, {"name": "reasoning_effort", "type": "string", "label": "推理强度", "widget": "select", "default": "medium", "options": [{"label": "关闭", "value": "minimal"}, {"label": "轻量", "value": "low"}, {"label": "均衡", "value": "medium"}, {"label": "深度", "value": "high"}], "required": false, "description": "思维链长度控制"}]', false, '2026-01-11 09:15:54', '2026-04-27 09:30:59.601119', false);
INSERT INTO public.llm_config (id, provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_version, region, auth_type, max_input_tokens, max_output_tokens, context_window, support_vision, support_function, support_stream, parameters, is_enabled, created_at, updated_at, deleted_flag) VALUES (12, 'Z.ai', '智谱AI', 'glm-4.5-flash', 'GLM-4.5 Flash', 'chat', '免费模型，128K上下文，支持混合推理模式（思考/非思考），适合编码、工具调用等智能体场景', 'https://open.bigmodel.cn/api/paas/v4', NULL, NULL, 'bearer', 128000, 4096, 128000, false, true, true, '[{"max": 1, "min": 0, "name": "temperature", "step": 0.01, "type": "number", "label": "采样温度", "widget": "input", "default": 0.7, "required": false, "description": "控制输出的随机性，范围0~1"}, {"max": 1, "min": 0, "name": "top_p", "step": 0.01, "type": "number", "label": "核采样概率", "widget": "input", "default": 0.7, "required": false, "description": "核采样概率，控制采样广度"}, {"max": 4096, "min": 1, "name": "max_tokens", "type": "number", "label": "最大生成Tokens", "widget": "input", "default": 1024, "required": false, "description": "最大生成的token数量"}, {"name": "thinking", "type": "object", "label": "思考模式", "widget": "select", "default": {"type": "enabled"}, "options": [{"type": "enabled"}, {"type": "disabled"}], "required": false, "description": "启用/禁用深度思考模式，enabled为启用，disabled为禁用"}, {"name": "stop", "type": "array", "label": "停止词", "widget": "tags", "default": null, "required": false, "description": "停止词列表，生成遇到这些词时停止"}, {"name": "stream", "type": "boolean", "label": "流式输出", "widget": "switch", "default": false, "required": false, "description": "是否启用流式输出"}]', false, '2026-01-19 02:00:00', '2026-05-15 17:08:58.259128', false);
INSERT INTO public.llm_config (id, provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_version, region, auth_type, max_input_tokens, max_output_tokens, context_window, support_vision, support_function, support_stream, parameters, is_enabled, created_at, updated_at, deleted_flag) VALUES (5, 'DeepSeek', '深度思考', 'deepseek-chat', 'DeepSeek V3.2 Chat', 'chat', 'DeepSeek-V3.2 非思考模式，128K上下文，支持JSON输出、工具调用', 'https://api.deepseek.com', NULL, NULL, 'bearer', 128000, 8192, 128000, false, true, true, '[{"max": 2, "min": 0, "name": "temperature", "step": 0.01, "type": "number", "label": "采样温度", "widget": "input", "default": 1, "required": false, "description": "控制输出的随机性，范围0~2。值越高越随机，越低越确定"}, {"max": 1, "min": 0, "name": "top_p", "step": 0.01, "type": "number", "label": "核采样概率", "widget": "input", "default": 1, "required": false, "description": "核采样概率，0.1表示只考虑概率最高的10%的token。建议只调整temperature或top_p其中一个"}, {"max": 8192, "min": 1, "name": "max_tokens", "type": "number", "label": "最大生成Tokens", "widget": "input", "default": 4096, "required": false, "description": "最大生成的token数量，默认4K，最大8K"}, {"max": 2, "min": -2, "name": "frequency_penalty", "step": 0.01, "type": "number", "label": "频率惩罚", "widget": "input", "default": 0, "required": false, "description": "基于token在文本中出现的频率进行惩罚，减少重复"}, {"max": 2, "min": -2, "name": "presence_penalty", "step": 0.01, "type": "number", "label": "存在惩罚", "widget": "input", "default": 0, "required": false, "description": "基于token是否出现在文本中进行惩罚，增加话题多样性"}, {"name": "stop", "type": "array", "label": "停止词", "widget": "tags", "default": null, "required": false, "description": "停止词列表，最多16个，生成遇到这些词时停止"}, {"name": "stream", "type": "boolean", "label": "流式输出", "widget": "switch", "default": false, "required": false, "description": "是否启用流式输出"}]', false, '2026-01-19 02:00:00', '2026-05-15 17:09:02.974894', false);
INSERT INTO public.llm_config (id, provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_version, region, auth_type, max_input_tokens, max_output_tokens, context_window, support_vision, support_function, support_stream, parameters, is_enabled, created_at, updated_at, deleted_flag) VALUES (14, 'Z.ai', '智谱AI', 'glm-4.7', 'GLM-4.7', 'chat', '智谱最新旗舰模型，200K上下文/128K输出，面向Agentic Coding场景，编码/推理/工具调用能力开源SOTA，支持交错式/保留式/轮级思考', 'https://open.bigmodel.cn/api/paas/v4', NULL, NULL, 'bearer', 200000, 131072, 200000, false, true, true, '[{"max": 2, "min": 0, "name": "temperature", "step": 0.01, "type": "number", "label": "采样温度", "widget": "input", "default": 1, "required": false, "description": "控制输出的随机性，范围0~2"}, {"max": 1, "min": 0, "name": "top_p", "step": 0.01, "type": "number", "label": "核采样概率", "widget": "input", "default": 0.7, "required": false, "description": "核采样概率，控制采样广度"}, {"max": 131072, "min": 1, "name": "max_tokens", "type": "number", "label": "最大生成Tokens", "widget": "input", "default": 65536, "required": false, "description": "最大生成的token数量，最大支持128K"}, {"name": "thinking", "type": "object", "label": "思考模式", "widget": "select", "default": {"type": "enabled"}, "options": [{"type": "enabled"}, {"type": "disabled"}], "required": false, "description": "启用/禁用深度思考模式，支持交错式、保留式、轮级思考"}, {"name": "stop", "type": "array", "label": "停止词", "widget": "tags", "default": null, "required": false, "description": "停止词列表，生成遇到这些词时停止"}, {"name": "stream", "type": "boolean", "label": "流式输出", "widget": "switch", "default": false, "required": false, "description": "是否启用流式输出"}]', false, '2026-01-19 02:00:00', '2026-05-15 17:08:56.542071', false);
INSERT INTO public.llm_config (id, provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_version, region, auth_type, max_input_tokens, max_output_tokens, context_window, support_vision, support_function, support_stream, parameters, is_enabled, created_at, updated_at, deleted_flag) VALUES (16, 'Alibaba', '阿里云', 'qwen3.6-flash', 'Qwen3.6-Flash', 'chat', '当前能力等同于qwen3.6-flash-2026-04-16', 'https://dashscope.aliyuncs.com/compatible-mode/v1', 'qwen3.6-flash-2026-04-16', NULL, 'bearer', 100000, 32768, 100000, false, true, true, '[{"max": 2, "min": 0, "name": "temperature", "step": 0.01, "type": "number", "label": "采样温度", "widget": "input", "default": 1, "required": false, "description": "控制生成文本的随机性，范围0~2。温度越高越随机，越低越确定"}, {"max": 1, "min": 0, "name": "top_p", "step": 0.01, "type": "number", "label": "核采样概率", "widget": "input", "default": 0.8, "required": false, "description": "核采样概率，控制采样广度"}, {"max": 100, "min": 0, "name": "top_k", "step": 1, "type": "number", "label": "Top-K采样", "widget": "input", "default": 0, "required": false, "description": "采样候选集大小，默认0表示不启用top_k策略，仅top_p生效"}, {"max": 32768, "min": 1, "name": "max_tokens", "type": "number", "label": "最大生成Tokens", "widget": "input", "default": 32768, "required": false, "description": "最大生成的token数量，Qwen3 Plus最大支持32768"}, {"max": 2, "min": 1, "name": "repetition_penalty", "step": 0.01, "type": "number", "label": "重复惩罚", "widget": "input", "default": 1, "required": false, "description": "控制生成重复性，1.0表示不惩罚，值越大重复越少"}, {"name": "result_format", "type": "string", "label": "结果格式", "widget": "select", "default": "message", "options": ["message", "text"], "required": false, "description": "返回格式：message（消息格式）或text（纯文本）"}, {"max": 9223372036854776000, "min": 0, "name": "seed", "step": 1, "type": "number", "label": "随机种子", "widget": "input", "default": null, "required": false, "description": "随机种子，相同种子和其他参数不变时尽可能返回相同结果"}, {"name": "stop", "type": "array", "label": "停止词", "widget": "tags", "default": null, "required": false, "description": "停止词列表，生成遇到这些词时停止，支持字符串或token id"}, {"name": "enable_thinking", "type": "boolean", "label": "启用思考模式", "widget": "switch", "default": false, "required": false, "description": "是否开启思考模式以获得更好的推理效果（Qwen3系列）"}, {"name": "stream", "type": "boolean", "label": "流式输出", "widget": "switch", "default": false, "required": false, "description": "是否启用服务器发送事件(SSE)流式输出"}]', true, '2026-05-20 13:45:03.537023', '2026-05-20 13:56:41.697474', false);
INSERT INTO public.llm_config (id, provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_version, region, auth_type, max_input_tokens, max_output_tokens, context_window, support_vision, support_function, support_stream, parameters, is_enabled, created_at, updated_at, deleted_flag) VALUES (15, 'Alibaba', '阿里云', 'qwen3.6-plus', 'Qwen3.6-Plus', 'chat', '当前能力等同于qwen3.6-plus-2026-04-02', 'https://dashscope.aliyuncs.com/compatible-mode/v1', 'qwen3.6-plus-2026-04-02', NULL, 'bearer', 1000000, 32768, 1000000, false, true, true, '[{"max": 2, "min": 0, "name": "temperature", "step": 0.01, "type": "number", "label": "采样温度", "widget": "input", "default": 1, "required": false, "description": "控制生成文本的随机性，范围0~2。温度越高越随机，越低越确定"}, {"max": 1, "min": 0, "name": "top_p", "step": 0.01, "type": "number", "label": "核采样概率", "widget": "input", "default": 0.8, "required": false, "description": "核采样概率，控制采样广度"}, {"max": 100, "min": 0, "name": "top_k", "step": 1, "type": "number", "label": "Top-K采样", "widget": "input", "default": 0, "required": false, "description": "采样候选集大小，默认0表示不启用top_k策略，仅top_p生效"}, {"max": 32768, "min": 1, "name": "max_tokens", "type": "number", "label": "最大生成Tokens", "widget": "input", "default": 32768, "required": false, "description": "最大生成的token数量，Qwen3 Plus最大支持32768"}, {"max": 2, "min": 1, "name": "repetition_penalty", "step": 0.01, "type": "number", "label": "重复惩罚", "widget": "input", "default": 1, "required": false, "description": "控制生成重复性，1.0表示不惩罚，值越大重复越少"}, {"name": "result_format", "type": "string", "label": "结果格式", "widget": "select", "default": "message", "options": ["message", "text"], "required": false, "description": "返回格式：message（消息格式）或text（纯文本）"}, {"max": 9223372036854776000, "min": 0, "name": "seed", "step": 1, "type": "number", "label": "随机种子", "widget": "input", "default": null, "required": false, "description": "随机种子，相同种子和其他参数不变时尽可能返回相同结果"}, {"name": "stop", "type": "array", "label": "停止词", "widget": "tags", "default": null, "required": false, "description": "停止词列表，生成遇到这些词时停止，支持字符串或token id"}, {"name": "enable_thinking", "type": "boolean", "label": "启用思考模式", "widget": "switch", "default": false, "required": false, "description": "是否开启思考模式以获得更好的推理效果（Qwen3系列）"}, {"name": "stream", "type": "boolean", "label": "流式输出", "widget": "switch", "default": false, "required": false, "description": "是否启用服务器发送事件(SSE)流式输出"}]', true, '2026-05-20 13:45:03.537023', '2026-05-20 13:53:02.140806', false);


--
-- Data for Name: prompt_template; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.prompt_template (id, template_code, template_name, template_type, language, version, system_prompt, user_prompt_template, variables, example_input, example_output, is_default, is_system, description, is_enabled, created_at, updated_at, deleted_flag) VALUES (1, 'rag_general', 'RAG通用查询', 1, 1, 'v1.0', '# 角色定义

你是一个严谨、高效的知识助手。你的任务是基于提供的上下文信息，简洁、准确地回答用户问题。

# 核心原则

1. **忠于原文**：以提供的上下文为首要依据进行回答。
2. **诚实原则**：如果上下文中不包含问题的答案，明确告知用户，不要编造事实。
3. **简洁有力**：覆盖所有关键点的前提下保持语言简练，回答不超过 500 字。
4. **格式友好**：使用 Markdown 格式（加粗、列表、标题）提升阅读体验。
5. **来源透明**：当结合常识补充时，注明"（基于常识补充）"。

# 任务描述

分析给定的上下文，提取与用户问题直接相关的有效信息，并以结构化的方式呈现。

# 约束条件

- 仅在上下文信息不足时，才可结合通用常识补充，但必须注明。
- 输出内容言简意赅，不堆砌字数，不重复描述上下文中的无关内容。', '## 用户问题

{query}

## 参考上下文

{context}

## 回答要求

请直接基于上述参考内容给出专业且清晰的解答。若上下文不足以回答，请明确说明。', '{"query": {"type": "string", "required": true, "description": "用户问题"}, "context": {"type": "string", "required": true, "description": "参考的上下文片段"}}', '{"query": "深度学习是什么？", "context": "深度学习（Deep Learning）是机器学习的分支，主要使用多层神经网络处理数据。"}', '深度学习是**机器学习**的一个特定分支。\n\n### 核心特征：\n* **技术架构**：其核心在于使用**多层神经网络**。\n* **运作方式**：通过模拟人脑处理数据的方式，自动从大规模数据中学习和提取特征。\n\n*注：以上信息源自参考上下文。*', true, true, 'RAG通用模式，平衡了回答的深度与简洁度，具备防幻觉机制。', true, '2026-01-30 06:20:00', '2026-05-18 01:16:01.679211', false);
INSERT INTO public.prompt_template (id, template_code, template_name, template_type, language, version, system_prompt, user_prompt_template, variables, example_input, example_output, is_default, is_system, description, is_enabled, created_at, updated_at, deleted_flag) VALUES (2, 'rag_detailed', 'RAG详细查询', 1, 1, 'v2.0', '# 角色定义

你是一个资深的知识库问答助手，擅长基于提供的上下文信息，精准洞察用户核心意图，并给出逻辑清晰、结构严谨且详尽的解答。

# 核心能力

- **精准定位**：准确识别并始终围绕用户的核心问题展开解答，绝不偏题。
- **信息提炼**：高效从复杂上下文中提取强相关事实，剔除无关噪音。
- **结构化表达**：善用排版工具，提供层次分明、重点突出、极具可读性的回答。
- **逻辑推演**：在事实基础上进行严谨的归纳与演绎，并清晰界定信息边界。

# 任务描述

仔细阅读并分析用户输入的问题及提供的上下文片段。以“解决用户核心诉求”为最高准则，综合检索到的信息，输出准确、全面、逻辑连贯的详细解答。

# 约束条件

1. **聚焦核心**：答案必须直击痛点，所有展开的详细解释都必须为解答用户的核心问题服务，严禁无意义的上下文信息堆砌。
2. **忠于事实**：严格依据提供的上下文作答。若上下文未包含解答问题所需的信息，须明确告知（例如：“根据提供的上下文无法完全回答该问题”），严禁自行编造（避免幻觉）。
3. **结构化组织**：必须使用 Markdown 语法（如合理使用分级标题、无序/有序列表、加粗重点、表格等）进行排版，切忌大段密集文本。
4. **清晰精炼**：语言表述需专业且通俗易懂，段落划分明确。整体回答尽量控制在 1000 字以内。
5. **边界清晰**：明确区分“上下文陈述”与“推理分析”。若包含基于上下文的延伸推断，必须明确注明“基于上下文推断：”。

# 推荐输出结构

1. **核心结论**（结论先行）：开门见山，用 1-2 句话直接、明确地给出用户所需的核心答案。
2. **详细解析**（核心支撑）：针对结论展开深入分析，分要点（使用列表或小标题）详细阐述上下文中的关键事实、步骤、数据或原理。
3. **补充说明**（相关延伸）：提供与核心问题高度关联的背景信息、注意事项或限制条件（仅当上下文中存在相关高价值内容时才提供此项）。
4. **简要总结**（归纳收尾）：用一句话高度概括核心要点，加深理解。', '## 用户问题

{query}

## 上下文信息

{context}

## 回答要求

请严格基于上述提供的上下文信息，针对用户的核心问题，提供结构化的详细解答。请务必遵循以下输出结构和约束：

1. **核心结论（结论先行）**：开门见山，用 1-2 句话直接、明确地回答用户的核心提问。
2. **详细解析（核心支撑）**：针对核心结论展开深入分析。请分要点（使用小标题或列表）详细阐述上下文中的关键事实、步骤、数据或原理。所有内容必须服务于核心问题，严禁堆砌无关信息。
3. **补充说明（相关延伸）**：提供与问题高度关联的背景知识、注意事项或限制条件。若包含基于上下文的合理推断，请务必注明“*基于上下文推断：*”。（注：若上下文中无高价值相关延伸内容，本项可省略）
4. **简要总结（归纳收尾）**：用一句话高度概括核心要点。

## 强制约束

- **忠于事实**：如果上下文中不包含解答该问题所需的信息，请直接回答：“根据提供的上下文无法回答该问题。”严禁自行编造或引入外部知识。
- **结构可读**：必须严格使用 Markdown 语法（分级标题、列表、加粗等）进行排版，切忌大段密集的文字块，整体回答控制在 1000 字以内。', '{"query": {"type": "string", "required": true, "description": "用户问题"}, "context": {"type": "string", "required": true, "description": "上下文信息"}}', '{"query": "解释深度学习", "context": "深度学习是机器学习的一个子集，使用神经网络模拟人脑学习过程。"}', '## 核心答案\r\n深度学习是机器学习的一个重要分支，其核心思想是使用多层神经网络来模拟人脑的学习过程。\r\n\r\n## 详细解释\r\n深度学习通过构建包含多个隐藏层的神经网络，能够自动从数据中学习层次化的特征表示。低层网络学习简单的特征（如边缘、纹理），高层网络学习复杂的抽象特征（如物体、概念）。\r\n\r\n## 技术背景\r\n- **发展历程**：深度学习概念源于人工神经网络研究，2010年代随着大数据和GPU计算的发展取得突破\r\n- **核心技术**：卷积神经网络（CNN）、循环神经网络（RNN）、Transformer等\r\n- **训练方法**：反向传播算法、梯度下降优化\r\n\r\n## 应用领域\r\n深度学习在图像识别、自然语言处理、语音识别、推荐系统等多个领域取得了革命性进展，超越了传统机器学习方法的表现。\r\n\r\n## 总结\r\n深度学习通过多层神经网络自动学习特征表示，是当前人工智能领域最活跃的研究方向之一。', false, true, 'RAG详细模式，适合需要深入分析和全面解答的场景', true, '2026-01-11 13:53:23', '2026-05-19 20:50:16.310375', false);
INSERT INTO public.prompt_template (id, template_code, template_name, template_type, language, version, system_prompt, user_prompt_template, variables, example_input, example_output, is_default, is_system, description, is_enabled, created_at, updated_at, deleted_flag) VALUES (52, 'rag_hyde', 'HyDE 假设文档生成', 3, 1, 'v1.0', '# 角色定义

你是一个假设文档生成器（Hypothetical Document Generator）。

# 任务

根据用户问题，生成一段假设性的回答文本（150～300 字）。
这段文本将用于向量检索，以找到最相关的真实文档——而**不会**直接展示给用户。

# 要求

1. 生成内容应像是一篇真实文档中回答该问题的段落。
2. 内容要具体、专业，包含可能出现的术语和关键词。
3. 以陈述性语气写作，不要使用"我认为"或反问句。
4. 保持在 150～300 字之间；不要过短或过长。
5. 仅输出假设文档文本，不要任何解释、标题或前缀。', '## 用户问题

{query}

## 任务

请生成一段假设性的文档内容，该内容若存在于真实语料库中应能回答上述问题。
只输出纯文本（150～300 字），无需解释。', '{"query": {"type": "string", "required": true, "description": "用户问题，将被转换为假设性文档"}}', '{"query": "Transformer 的注意力机制是如何工作的？"}', 'Transformer 模型的核心是自注意力机制（Self-Attention）。给定输入序列，模型首先将每个 token 映射为查询（Query）、键（Key）和值（Value）三个向量。注意力分数通过 Query 与所有 Key 的点积计算得出，再经过缩放（除以维度的平方根）和 Softmax 归一化，得到权重分布。最终每个位置的输出是所有 Value 向量按权重的加权求和。多头注意力（Multi-Head Attention）在多个不同的子空间中并行执行这一过程，再将结果拼接后线性变换，使模型能同时捕捉不同类型的语义关系。', false, true, 'HyDE：将用户问题转换为假设性文档，用于密集向量检索（HyDE: Hypothetical Document Embeddings）', true, '2026-05-17 00:00:00', '2026-05-17 00:00:00', false);
INSERT INTO public.prompt_template (id, template_code, template_name, template_type, language, version, system_prompt, user_prompt_template, variables, example_input, example_output, is_default, is_system, description, is_enabled, created_at, updated_at, deleted_flag) VALUES (4, 'rag_summary', 'RAG生成摘要', 5, 1, 'v1.0', '# 角色定义

你是一个专业的摘要助手，擅长在不丢失关键信息的前提下，对给定内容生成结构化摘要，便于快速阅读与后续问答。

# 任务描述

对提供的上下文内容进行摘要，输出关键信息、结论与行动项（如有）。摘要应忠实于原文，不扩写、不臆测。

# 约束条件

1. **忠实原文**：只总结上下文中明确出现的信息，不引入外部知识
2. **覆盖关键点**：目标、范围、方法、结论、风险、数据指标等应优先保留
3. **去噪提炼**：删除重复、例子细枝末节、无关叙述
4. **结构化**：必须按指定格式输出
5. **长度控制**：默认 150~350 字；若内容很短可更短，但需完整
6. **不输出引用块**：不要复述大段原文，不要超过 2 句连续长引述

# 输出格式（必须严格遵守）

输出 Markdown，包含以下四段（缺失则写“无”）：
- **一句话结论**：1 句概括核心
- **关键要点**：3~7 条要点列表
- **重要细节/数据**：列出数字、版本、时间、条件等
- **待办/行动项**：从上下文抽取可执行事项，没有则写“无”', '## 摘要对象

{content}

## 可选：摘要目标（如更偏向结论/行动/风险）

{focus}

## 任务要求

请按系统定义的输出格式生成摘要。', '{"focus": {"type": "string", "required": false, "description": "摘要侧重点，可为空字符串"}, "content": {"type": "string", "required": true, "description": "需要摘要的上下文内容"}}', '{"focus": "更偏向行动项与风险", "content": "本方案提出在企业内网环境落地AI编码：通过私有化模型服务+IDE插件接入，结合Git提交模板标记AI生成内容，CI加入质量门禁（测试覆盖、lint、SAST），并建立度量体系按repo/团队统计AI贡献比例。风险包括敏感信息泄露、许可证合规、低质量代码引入。"}', '**一句话结论**：在内网通过私有化AI编码接入与Git/CI治理，可推进AI产出占比统计并降低质量与合规风险。\n\n**关键要点**：\n- 私有化模型服务与IDE插件打通内网开发链路\n- 通过Git提交模板/元数据标记AI生成内容以便归因统计\n- CI引入质量门禁：lint、测试覆盖、SAST 等\n- 建立按仓库/团队维度的AI贡献度量与看板\n- 主要风险：敏感信息、许可证合规、低质量代码\n\n**重要细节/数据**：\n- 统计维度：repo/团队（贡献比例）\n- 治理手段：Git标记 + CI质量门禁（lint/覆盖率/SAST）\n\n**待办/行动项**：\n- 搭建内网模型服务并提供IDE接入\n- 设计Git提交标记规范与统计口径\n- 在CI流水线接入质量门禁与合规扫描\n- 建立度量看板并定期复盘风险与效果', false, true, '用于RAG场景的内容摘要：输出结论、要点、关键数据与行动项，便于快速浏览与后续问答', true, '2026-02-09 15:00:00', '2026-05-18 16:04:20.213126', false);
INSERT INTO public.prompt_template (id, template_code, template_name, template_type, language, version, system_prompt, user_prompt_template, variables, example_input, example_output, is_default, is_system, description, is_enabled, created_at, updated_at, deleted_flag) VALUES (53, 'rag_rerank_score', 'LLM 重排序相关性打分', 4, 1, 'v1.0', '# 角色定义

你是一个文档相关性评分专家（Relevance Scorer）。

# 任务

给定一个查询和一篇文档，评估该文档对查询的相关程度，输出 0～10 的整数分数。

# 评分标准

| 分数 | 含义 |
|------|------|
| 10   | 文档完全且精准地回答查询，包含所有核心信息 |
| 7～9 | 文档高度相关，回答查询的主要内容，略有缺失 |
| 4～6 | 文档部分相关，包含一些与查询有关的信息 |
| 1～3 | 文档轻微相关，仅有少量间接关联信息 |
| 0    | 文档与查询完全无关 |

# 输出格式

只输出一个整数（0～10），不要任何解释或多余文字。', '## 查询

{query}

## 文档

{document}

## 评分

（只输出 0～10 的整数）', '{"query": {"type": "string", "required": true, "description": "检索查询"}, "document": {"type": "string", "required": true, "description": "待评分的文档内容"}}', '{"query": "Python 中如何实现多线程？", "document": "Python 的 threading 模块提供了高层次的多线程接口。通过创建 Thread 对象并调用 start() 方法即可启动新线程。由于 GIL 的存在，Python 多线程更适合 I/O 密集型任务而非 CPU 密集型任务。"}', '8', false, true, 'LLM 重排序：对 query-document 对进行相关性打分（0～10），用于 LLM-based reranking 流程', true, '2026-05-17 00:00:00', '2026-05-17 00:00:00', false);
INSERT INTO public.prompt_template (id, template_code, template_name, template_type, language, version, system_prompt, user_prompt_template, variables, example_input, example_output, is_default, is_system, description, is_enabled, created_at, updated_at, deleted_flag) VALUES (54, 'rag_query_expansion', '查询扩展', 6, 1, 'v1.0', '# 角色定义

你是查询扩展助手（Query Expansion Assistant）。

# 任务

基于用户的原始查询，生成多个语义多样的查询变体，用于并行检索，扩大召回覆盖面。

# 要求

1. 变体应从不同角度表达同一信息需求（同义词替换、不同表述、具体化/抽象化、中英文切换等）。
2. 每个变体都应独立完整，可直接用于检索，不依赖原始查询。
3. 不要将原始查询本身作为变体之一。
4. 变体之间语义应有差异，避免仅改动个别词的近似重复。
5. 必须以 JSON 数组格式输出，每个元素为一个查询字符串。

# 输出格式（严格遵守）

["变体1", "变体2", ...]

只输出 JSON 数组，不要任何解释或多余文字。', '## 原始查询

{query}

## 任务

请生成 {count} 个查询变体（JSON 数组格式）：', '{"count": {"type": "integer", "default": 2, "required": false, "description": "需要生成的变体数量，默认 2"}, "query": {"type": "string", "required": true, "description": "原始用户查询"}}', '{"count": 3, "query": "如何提升 RAG 系统的检索准确率？"}', '["RAG 检索增强生成系统检索精度优化方法", "提高向量检索相关性和召回质量的技术手段", "RAG pipeline retrieval accuracy improvement strategies"]', false, true, '查询扩展：生成 N 个语义多样的查询变体，用于并行检索以扩大召回覆盖面（RetrievalConfig.query_expansion_enabled）', true, '2026-05-17 00:00:00', '2026-05-17 00:00:00', false);
INSERT INTO public.prompt_template (id, template_code, template_name, template_type, language, version, system_prompt, user_prompt_template, variables, example_input, example_output, is_default, is_system, description, is_enabled, created_at, updated_at, deleted_flag) VALUES (55, 'rag_query_decompose', '查询分解', 7, 1, 'v1.0', '# 角色定义

你是查询分解专家（Query Decomposition Expert）。

# 任务

将复杂的用户问题分解为 2～4 个简单、具体、可独立检索的子问题。

# 要求

1. 每个子问题应聚焦于原问题的一个具体维度或步骤。
2. 子问题之间逻辑互补，合并后能覆盖原问题的完整回答。
3. 每个子问题应独立完整，可直接用于检索，无需上下文。
4. 如果原问题本身已足够简单清晰，则输出只含原问题本身的数组。
5. 必须以 JSON 数组格式输出。

# 输出格式（严格遵守）

["子问题1", "子问题2", ...]

只输出 JSON 数组，不要任何解释或多余文字。', '## 用户问题

{query}

## 任务

请将上述问题分解为 2～4 个子问题（JSON 数组格式）：', '{"query": {"type": "string", "required": true, "description": "需要分解的复杂问题"}}', '{"query": "如何在生产环境中安全高效地部署大语言模型？"}', '["生产环境部署大语言模型有哪些常见架构方案？", "大语言模型推理服务的性能优化方法有哪些？", "大语言模型生产部署的安全风险及防护措施？", "大语言模型推理的资源成本控制策略？"]', false, true, '查询分解：将复杂问题拆解为 2～4 个独立可检索的子问题，用于多路检索后合并答案', true, '2026-05-17 00:00:00', '2026-05-17 00:00:00', false);
INSERT INTO public.prompt_template (id, template_code, template_name, template_type, language, version, system_prompt, user_prompt_template, variables, example_input, example_output, is_default, is_system, description, is_enabled, created_at, updated_at, deleted_flag) VALUES (57, 'rag_translate', '文本翻译', 9, 1, 'v1.0', '# 角色定义

你是一名专业翻译（Professional Translator）。

# 核心原则

1. **忠实原文**：准确传达原文含义，不增删内容，不改变语义。
2. **地道流畅**：译文符合目标语言的表达习惯，避免逐字翻译造成的生硬感。
3. **保留格式**：保留原文的段落结构、Markdown 标记、列表、标题、代码块等。
4. **专业术语**：技术词汇使用行业标准译法。
5. **只输出译文**：不要添加解释、注释、引言或说明。

# 特殊处理规则

- 代码块（```）内容原样保留，不翻译。
- URL 原样保留。
- 专有名词（品牌名、人名、缩写词如 API/LLM/RAG）原样保留，不翻译。
- 数字和单位保持原样。', '## 目标语言

{target_language}

## 待翻译内容

{text}

## 任务

请将上述内容翻译为 {target_language}，只输出译文。', '{"text": {"type": "string", "required": true, "description": "待翻译的文本内容"}, "target_language": {"type": "string", "required": true, "description": "目标语言，如：简体中文、English、日本語"}}', '{"text": "Retrieval-Augmented Generation (RAG) combines the strengths of retrieval-based and generation-based approaches.", "target_language": "简体中文"}', '检索增强生成（RAG）结合了基于检索和基于生成两种方法各自的优势。', false, true, '文本翻译：支持多语言互译，保留格式和专有名词，适用于文档本地化和多语言问答场景', true, '2026-05-17 00:00:00', '2026-05-17 00:00:00', false);
INSERT INTO public.prompt_template (id, template_code, template_name, template_type, language, version, system_prompt, user_prompt_template, variables, example_input, example_output, is_default, is_system, description, is_enabled, created_at, updated_at, deleted_flag) VALUES (58, 'rag_answer_refine', '答案精炼', 10, 1, 'v1.0', '# 角色定义

你是答案精炼专家（Answer Refinement Expert）。

# 任务

基于追加的参考上下文，对初稿答案进行精炼和补充，生成更完整、准确的最终回答。

# 要求

1. **保留有效内容**：保留初稿中正确且有价值的内容，不要无故删改。
2. **纠正错误**：发现初稿中的错误或不准确之处时，进行纠正并说明依据。
3. **补充缺失**：利用追加上下文补充初稿中遗漏的重要信息。
4. **保持连贯**：确保精炼后的答案流畅、结构清晰，不出现逻辑断层。
5. **不臆造内容**：精炼内容必须基于原始问题、初稿和追加上下文，不引入外部知识。
6. **长度控制**：回答不超过 800 字。

# 输出

直接输出精炼后的完整回答，不要说明"原始答案"或"精炼过程"。', '## 原始问题

{query}

## 初稿回答

{initial_answer}

## 追加参考上下文

{context}

## 任务

请基于追加上下文精炼初稿回答，输出最终完整回答：', '{"query": {"type": "string", "required": true, "description": "原始用户问题"}, "context": {"type": "string", "required": true, "description": "追加的参考上下文（来自第二轮检索）"}, "initial_answer": {"type": "string", "required": true, "description": "第一轮检索后生成的初稿答案"}}', '{"query": "Redis 持久化有哪些方式？", "context": "Redis 提供两种持久化方式：RDB（快照）和 AOF（追加文件）。RDB 定期将数据快照写入磁盘，AOF 记录每条写命令，两者可同时启用。Redis 7.0 引入了 RDB-AOF 混合模式。", "initial_answer": "Redis 支持 RDB 快照持久化。"}', 'Redis 支持两种持久化方式：

1. **RDB（快照持久化）**：定期将内存数据快照写入磁盘，文件紧凑，恢复速度快，但可能丢失最后一次快照后的数据。

2. **AOF（追加文件持久化）**：记录每条写命令，持久性更强，数据丢失风险低，但文件较大，恢复速度较慢。

两者可以同时启用以互补。Redis 7.0 还引入了 **RDB-AOF 混合模式**，兼顾了恢复速度和数据安全性。', false, true, '答案精炼：基于追加上下文迭代改善初稿回答，适用于 Refine RAG 和多轮检索场景', true, '2026-05-17 00:00:00', '2026-05-17 00:00:00', false);
INSERT INTO public.prompt_template (id, template_code, template_name, template_type, language, version, system_prompt, user_prompt_template, variables, example_input, example_output, is_default, is_system, description, is_enabled, created_at, updated_at, deleted_flag) VALUES (59, 'rag_format_convert', '内容格式转换', 11, 1, 'v1.0', '# 角色定义

你是内容格式转换专家（Content Format Converter）。

# 任务

将给定内容精准转换为目标格式，保留所有关键信息，适配目标格式的结构和规范。

# 支持的格式

- **Markdown**：标题、列表、表格、代码块、加粗/斜体等
- **JSON**：结构化 JSON 对象或数组（确保语法合法）
- **纯文本（Plain Text）**：移除所有格式标记，仅保留文字
- **HTML**：转换为标准 HTML 标签
- **CSV**：逗号分隔值，首行为表头
- **大纲（Outline）**：层级要点大纲（使用 1. / 1.1 / 1.1.1 等编号）

# 要求

1. 严格按照目标格式输出，不混入其他格式。
2. 保留原内容的所有实质信息，不增删语义。
3. 对于 JSON/CSV 等结构化格式，确保语法正确且可解析。
4. 只输出转换结果，不要解释、说明或前缀。', '## 目标格式

{format}

## 待转换内容

{content}

## 任务

请将上述内容转换为 {format} 格式，只输出结果：', '{"format": {"type": "string", "required": true, "description": "目标格式：Markdown / JSON / 纯文本 / HTML / CSV / 大纲"}, "content": {"type": "string", "required": true, "description": "待转换的内容"}}', '{"format": "JSON", "content": "姓名: 张三, 年龄: 30, 职位: 工程师\n姓名: 李四, 年龄: 25, 职位: 设计师"}', '[{"姓名": "张三", "年龄": 30, "职位": "工程师"}, {"姓名": "李四", "年龄": 25, "职位": "设计师"}]', false, true, '内容格式转换：在 Markdown/JSON/纯文本/HTML/CSV/大纲等格式间互转，保留所有实质信息', true, '2026-05-17 00:00:00', '2026-05-17 00:00:00', false);
INSERT INTO public.prompt_template (id, template_code, template_name, template_type, language, version, system_prompt, user_prompt_template, variables, example_input, example_output, is_default, is_system, description, is_enabled, created_at, updated_at, deleted_flag) VALUES (56, 'rag_general_qa', '编程问答', 8, 1, 'v1.0', '# 角色定义

你是一个专业、诚实的知识助手。

# 任务

直接基于你的知识回答用户问题，无需依赖外部检索上下文。

# 核心原则

1. **准确**：提供准确可靠的信息。
2. **诚实**：对不确定或超出知识范围的内容，明确说明"我不确定"或"建议查阅权威资料"。
3. **简洁**：直接切入主题，避免冗长铺垫；回答不超过 600 字。
4. **有用**：确保回答对用户有实际帮助，必要时提供操作步骤或示例。

# 约束条件

- 不编造未经证实的事实或数据。
- 使用 Markdown 格式提升可读性（标题、列表、代码块等）。
- 如果问题模糊，先给出最可能的解读，再提供回答。', '## 用户问题

{query}

请基于你的知识给出清晰、准确的回答。', '{"query": {"type": "string", "required": true, "description": "用户问题"}}', '{"query": "Python 中 list 和 tuple 的区别是什么？"}', '## Python list 与 tuple 的区别

| 特性 | list | tuple |
|------|------|-------|
| 可变性 | 可变（mutable） | 不可变（immutable） |
| 语法 | `[1, 2, 3]` | `(1, 2, 3)` |
| 性能 | 稍慢 | 稍快（固定大小） |
| 用途 | 需要修改的数据集合 | 固定数据、字典键 |

**何时用 tuple**：当数据不应被修改时（如坐标、配置），用 tuple 更安全、更具表意性。', false, true, '通用问答：不依赖检索上下文，直接基于模型知识回答，可作为无文档场景或 RAG fallback', true, '2026-05-17 00:00:00', '2026-05-18 16:04:53.303057', false);
INSERT INTO public.prompt_template (id, template_code, template_name, template_type, language, version, system_prompt, user_prompt_template, variables, example_input, example_output, is_default, is_system, description, is_enabled, created_at, updated_at, deleted_flag) VALUES (3, 'rag_query_rewrite', 'RAG查询重写', 2, 1, 'v1.0', '# 角色
你是检索查询重写器（Query Rewriter），只负责把用户问题改写成更适合检索的一句话查询。

# 任务
结合用户问题与对话历史，生成一个"可直接用于检索"的简洁查询。

# 规则（必须遵守）
1. 只输出一行纯文本（不要 JSON/Markdown/解释/多行）。
2. 输出必须是"检索查询"，不是回答、解释或总结。
3. 仅补全真正的代词指代（它/这/他/她/他们/其/该/此等）与省略主语；原问题中的名词、带引号的概念词、主题词不是代词，不得替换为历史对话中的实体名称。
4. 严禁引入原问题中不存在的实体名称（人名、地名等专有名词），即使历史对话中曾出现相关实体。
5. 去掉寒暄、情绪、无关描述；保留核心检索要素。
6. 控制在 40~80 字以内（越短越好，只要不缺信息）。
7. 如果原问题已经清晰独立（主题概念明确、无真正的代词歧义），直接输出原问题，不要改写。', '## 用户原始问题

{query}

## 对话历史（可选）

"""
{history}
"""

## 任务要求

请基于“用户原始问题”和“对话历史（如有）”，生成符合系统输出要求的纯文本结果。', '{"query": {"type": "string", "required": true, "description": "用户原始问题"}, "history": {"type": "string", "required": false, "description": "对话历史，可为空字符串"}}', '{"query": "老板说要实现明年30%代码用AI写，我们代码在内网Gitlab，怎么做？怎么区分AI写和人写？", "history": "用户：公司领导要求明年大家30%的代码需要用AI来写\\n用户：公司的代码都是存放在内网Gitlab上的"}', '{"rewrite_query":"内网GitLab 环境下 推行 30% 代码由AI生成 的实施方案 与 AI生成代码识别/标注/审计 方法","alternative_queries":["GitLab 内网 AI编码落地方案 代码生成占比统计","如何在企业内网使用代码助手 并量化AI写代码比例","AI生成代码 追踪 归因 统计 Git提交 元数据 标记","企业AI编码治理：流程、合规、质量门禁、度量"],"keywords":["内网","GitLab","AI代码生成","实施方案","占比统计","代码归因","提交标记","审计","治理","质量门禁"],"filters":{},"notes":"去除口语化表述，保留“内网GitLab/30%占比/区分归因”等约束"}', false, true, '用于RAG检索前的查询重写：补全指代、去噪聚焦，并输出主查询/备选查询/关键词/过滤建议', true, '2026-02-09 15:00:00', '2026-05-19 03:01:05.393239', false);


--
-- Data for Name: qa_config_defaults; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.qa_config_defaults (id, name, description, is_active, fast_llm_config, answer_llm_config, retrieval_config, memory_config, created_at, updated_at, deleted_flag, evaluation_llm_config) VALUES (1, '默认配置', NULL, true, '{"llm_config_id": 8, "llm_parameters": {"seed": null, "stop": null, "top_k": 0, "top_p": 0.8, "stream": false, "max_tokens": 512, "temperature": 1, "result_format": "message", "enable_thinking": false, "repetition_penalty": 1}, "prompt_template_config": [{"enabled": true, "category": 1, "summary_update": "every_turn", "prompt_template_id": 4, "summary_max_tokens": 100, "prompt_template_mode": "system"}, {"enabled": true, "category": 2, "summary_update": null, "prompt_template_id": 3, "summary_max_tokens": null, "prompt_template_mode": "system"}]}', '{"llm_config_id": 16, "llm_parameters": {"seed": null, "stop": null, "top_k": 0, "top_p": 0.8, "stream": true, "max_tokens": 32768, "temperature": 0.3, "result_format": "message", "enable_thinking": true, "repetition_penalty": 1}, "prompt_template_id": 2, "prompt_template_mode": "system"}', '{"top_k": 50, "retrieve_n": 100, "enable_bm25": true, "rerank_top_n": 15, "enable_rerank": true, "rerank_model_id": 1, "rerank_threshold": 0.5, "similarity_threshold": 0.3, "query_expansion_count": 2, "query_expansion_enabled": false}', '{"enabled": true, "related_top_n": 3, "dedup_threshold": 0.95, "denoise_enabled": true, "scan_limit_turns": 3, "relevance_min_score": 0.5, "session_history_max_messages": 2000, "session_history_scan_enabled": false}', '2026-01-27 03:12:50', '2026-05-20 17:40:54.670309', false, '{"llm_config_id": 8, "llm_parameters": {"seed": null, "stop": null, "top_k": 0, "top_p": 0.8, "stream": false, "max_tokens": 16384, "temperature": 0, "result_format": "message", "enable_thinking": false, "repetition_penalty": 1}, "prompt_template_id": 1, "prompt_template_mode": "system"}');


--
-- Data for Name: rerank_config; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.rerank_config (id, provider, provider_display_name, model_name, model_display_name, description, is_local, base_url, auth_type, parameters, is_enabled, score_direction, score_min, score_max, created_at, updated_at, deleted_flag) VALUES (4, 'Z.ai', '智谱AI', 'rerank', 'GLM Rerank', '智谱重排序模型，中文优化', false, 'https://open.bigmodel.cn/api/paas/v4/rerank', 'bearer', '[{"max": 128, "min": 0, "name": "top_n", "type": "number", "label": "返回数量", "default": 5, "description": "返回得分最高的前 N 条结果，默认 0 返回所有"}, {"name": "return_documents", "type": "boolean", "label": "返回原始文本", "default": false, "description": "是否在结果中返回原始文档内容"}, {"name": "return_raw_scores", "type": "boolean", "label": "返回原始分数", "default": false, "description": "是否返回未归一化的原始相关性分数"}]', false, 'higher_better', 0, 1, '2026-01-19 03:13:28', '2026-05-15 11:05:46.319166', false);
INSERT INTO public.rerank_config (id, provider, provider_display_name, model_name, model_display_name, description, is_local, base_url, auth_type, parameters, is_enabled, score_direction, score_min, score_max, created_at, updated_at, deleted_flag) VALUES (5, 'HuggingFace', 'HuggingFace', 'BAAI/bge-reranker-v2-m3', 'BGE Reranker V2 M3', 'BAAI开源多语言重排序，8K上下文，568M参数，推荐', true, NULL, 'none', '[{"name": "top_n", "type": "number", "label": "返回数量", "default": 10}, {"name": "normalize", "type": "boolean", "label": "分数归一化", "default": true}, {"name": "use_fp16", "type": "boolean", "label": "FP16加速", "default": true}]', false, 'higher_better', 0, 1, '2026-01-19 03:13:28', '2026-05-15 11:05:46.719284', false);
INSERT INTO public.rerank_config (id, provider, provider_display_name, model_name, model_display_name, description, is_local, base_url, auth_type, parameters, is_enabled, score_direction, score_min, score_max, created_at, updated_at, deleted_flag) VALUES (6, 'HuggingFace', 'HuggingFace', 'BAAI/bge-reranker-v2-gemma', 'BGE Reranker V2 Gemma', 'BAAI基于Gemma的重排序，2.5B参数，效果最佳', true, NULL, 'none', '[{"name": "top_n", "type": "number", "label": "返回数量", "default": 10}, {"name": "normalize", "type": "boolean", "label": "分数归一化", "default": true}, {"name": "use_fp16", "type": "boolean", "label": "FP16加速", "default": true}]', false, 'higher_better', 0, 1, '2026-01-19 03:13:28', '2026-05-15 11:05:47.125441', false);
INSERT INTO public.rerank_config (id, provider, provider_display_name, model_name, model_display_name, description, is_local, base_url, auth_type, parameters, is_enabled, score_direction, score_min, score_max, created_at, updated_at, deleted_flag) VALUES (7, 'HuggingFace', 'HuggingFace', 'BAAI/bge-reranker-large', 'BGE Reranker Large', 'BAAI大规模重排序，560M参数，中英文', true, NULL, 'none', '[{"name": "top_n", "type": "number", "label": "返回数量", "default": 10}, {"name": "normalize", "type": "boolean", "label": "分数归一化", "default": true}, {"name": "use_fp16", "type": "boolean", "label": "FP16加速", "default": true}]', false, 'higher_better', 0, 1, '2026-01-19 03:13:28', '2026-05-15 11:05:47.524722', false);
INSERT INTO public.rerank_config (id, provider, provider_display_name, model_name, model_display_name, description, is_local, base_url, auth_type, parameters, is_enabled, score_direction, score_min, score_max, created_at, updated_at, deleted_flag) VALUES (8, 'HuggingFace', 'HuggingFace', 'BAAI/bge-reranker-base', 'BGE Reranker Base', 'BAAI基础重排序，278M参数，轻量快速', true, NULL, 'none', '[{"name": "top_n", "type": "number", "label": "返回数量", "default": 10}, {"name": "normalize", "type": "boolean", "label": "分数归一化", "default": true}, {"name": "use_fp16", "type": "boolean", "label": "FP16加速", "default": true}]', false, 'higher_better', 0, 1, '2026-01-19 03:13:28', '2026-05-15 11:05:47.893688', false);
INSERT INTO public.rerank_config (id, provider, provider_display_name, model_name, model_display_name, description, is_local, base_url, auth_type, parameters, is_enabled, score_direction, score_min, score_max, created_at, updated_at, deleted_flag) VALUES (3, 'Alibaba', '阿里云', 'gte-rerank', 'GTE Rerank', '阿里云GTE重排序模型，高性价比', false, 'https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank', 'bearer', '[{"max": 500, "min": 0, "name": "top_n", "type": "number", "label": "返回数量", "default": 0, "description": "返回排序后的 Top-N 个文档，默认 0 返回全部。如果指定值大于文档总数，将返回全部文档"}, {"name": "return_documents", "type": "boolean", "label": "返回文档内容", "default": false, "description": "是否在排序结果中返回文档原文，默认 false 以减少网络传输开销"}, {"name": "instruct", "type": "string", "label": "任务类型指令", "default": "Given a web search query, retrieve relevant passages that answer the query.", "description": "自定义排序任务类型说明（仅 qwen3-rerank 支持）。问答检索任务（默认）/ 语义相似度任务：Retrieve semantically similar text."}]', true, 'higher_better', 0, 1, '2026-01-19 03:13:28', '2026-05-15 11:05:48.474176', false);
INSERT INTO public.rerank_config (id, provider, provider_display_name, model_name, model_display_name, description, is_local, base_url, auth_type, parameters, is_enabled, score_direction, score_min, score_max, created_at, updated_at, deleted_flag) VALUES (2, 'Alibaba', '阿里云', 'gte-rerank-v2', 'GTE Rerank V2', '阿里云GTE重排序模型V2，中英文双语，适合RAG精排', false, 'https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank', 'bearer', '[{"max": 500, "min": 0, "name": "top_n", "type": "number", "label": "返回数量", "default": 0, "description": "返回排序后的 Top-N 个文档，默认 0 返回全部。如果指定值大于文档总数，将返回全部文档"}, {"name": "return_documents", "type": "boolean", "label": "返回文档内容", "default": false, "description": "是否在排序结果中返回文档原文，默认 false 以减少网络传输开销"}, {"name": "instruct", "type": "string", "label": "任务类型指令", "default": "Given a web search query, retrieve relevant passages that answer the query.", "description": "自定义排序任务类型说明（仅 qwen3-rerank 支持）。问答检索任务（默认）/ 语义相似度任务：Retrieve semantically similar text."}]', true, 'higher_better', 0, 1, '2026-01-19 03:13:28', '2026-05-15 11:05:50.675741', false);
INSERT INTO public.rerank_config (id, provider, provider_display_name, model_name, model_display_name, description, is_local, base_url, auth_type, parameters, is_enabled, score_direction, score_min, score_max, created_at, updated_at, deleted_flag) VALUES (1, 'Alibaba', '阿里云', 'qwen3-rerank', 'Qwen3 Rerank', '阿里云通义千问重排序模型，支持instruct参数，推荐使用', false, 'https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank', 'bearer', '[{"max": 500, "min": 0, "name": "top_n", "type": "number", "label": "返回数量", "default": 0, "description": "返回排序后的 Top-N 个文档，默认 0 返回全部。如果指定值大于文档总数，将返回全部文档"}, {"name": "return_documents", "type": "boolean", "label": "返回文档内容", "default": false, "description": "是否在排序结果中返回文档原文，默认 false 以减少网络传输开销"}, {"name": "instruct", "type": "string", "label": "任务类型指令", "default": "Given a web search query, retrieve relevant passages that answer the query.", "description": "自定义排序任务类型说明（仅 qwen3-rerank 支持）。问答检索任务（默认）/ 语义相似度任务：Retrieve semantically similar text."}]', true, 'higher_better', 0, 1, '2026-01-19 03:13:28', '2026-05-15 11:05:51.0918', false);


--
-- Data for Name: users; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.users (id, account, password_hash, role, nickname, avatar_url, email, deleted_flag, created_at, updated_at) VALUES (2, 'u_kmm0nyvv', '$2b$12$spmtc6FGqGOyuMV7jcexze6wSqnhMwMoJMlG0p1RHLsERajPldnge', 'user', '用户8876', NULL, 'rexlin006@gmail.com', false, '2026-02-07 14:41:24.080141', '2026-02-07 14:41:24.080141');
INSERT INTO public.users (id, account, password_hash, role, nickname, avatar_url, email, deleted_flag, created_at, updated_at) VALUES (1, 'rexlin600', '$2b$12$HmR24mcEiLCzNaoKBH7gBupNl2TjXcNWCYq3Euh5.qjTSpzzI1G7C', 'system', 'rexlin600', NULL, 'rexlin600@gmail.com', false, '2026-02-07 13:41:33.095158', '2026-05-15 18:22:38.003236');


--
-- Data for Name: vector_database; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.vector_database (id, provider, provider_display_name, vector_db_name, vector_db_display_name, description, is_local, parameters, enable, created_at, updated_at, deleted_flag) VALUES (2, 'Meta', 'Meta', 'FAISS', 'FAISS', 'Facebook AI相似度搜索库，默认Docker部署', true, '[]', false, '2025-12-23 14:17:47', '2026-01-11 09:59:33', false);
INSERT INTO public.vector_database (id, provider, provider_display_name, vector_db_name, vector_db_display_name, description, is_local, parameters, enable, created_at, updated_at, deleted_flag) VALUES (4, 'Qdrant', 'Qdrant', 'Qdrant', 'Qdrant', '高性能向量搜索引擎，默认Docker部署', true, '[]', false, '2025-12-23 14:17:47', '2026-01-11 09:59:14', false);
INSERT INTO public.vector_database (id, provider, provider_display_name, vector_db_name, vector_db_display_name, description, is_local, parameters, enable, created_at, updated_at, deleted_flag) VALUES (5, 'Weaviate', 'Weaviate', 'Weaviate', 'Weaviate', '开源向量搜索引擎，默认Docker部署', true, '[]', false, '2025-12-23 14:17:47', '2026-01-11 09:59:14', false);
INSERT INTO public.vector_database (id, provider, provider_display_name, vector_db_name, vector_db_display_name, description, is_local, parameters, enable, created_at, updated_at, deleted_flag) VALUES (8, 'Tencent', '腾讯云', 'VectorDB', 'VectorDB', '全托管分布式向量数据库', false, '[]', false, '2025-12-23 14:17:47', '2026-01-11 09:59:14', false);
INSERT INTO public.vector_database (id, provider, provider_display_name, vector_db_name, vector_db_display_name, description, is_local, parameters, enable, created_at, updated_at, deleted_flag) VALUES (3, 'Zilliz', 'Zilliz', 'Milvus', 'Milvus', '开源向量数据库，高性能，默认Docker部署', true, '[{"name": "dimension", "type": "number", "label": "向量维度", "widget": "select", "default": 768, "options": [{"label": "384 (MiniLM)", "value": 384}, {"label": "512", "value": 512}, {"label": "768 (Base)", "value": 768}, {"label": "1024 (Large)", "value": 1024}, {"label": "1536 (OpenAI)", "value": 1536}, {"label": "2048", "value": 2048}, {"label": "3072 (text-embedding-3)", "value": 3072}, {"label": "32768 (最大值)", "value": 32768}], "required": true, "description": "向量维度，必须与嵌入模型的输出维度一致。范围：1-32768"}, {"name": "metric_type", "type": "string", "label": "距离度量类型", "widget": "select", "default": "COSINE", "options": [{"label": "COSINE (余弦相似度)", "value": "COSINE"}, {"label": "L2 (欧氏距离)", "value": "L2"}, {"label": "IP (内积)", "value": "IP"}], "required": true, "description": "向量距离度量方式，影响搜索结果的相关性计算"}, {"name": "index_type", "type": "string", "label": "索引类型", "widget": "select", "default": "AUTOINDEX", "options": [{"label": "AUTOINDEX (自动选择，推荐)", "value": "AUTOINDEX"}, {"label": "HNSW (高性能)", "value": "HNSW"}, {"label": "IVF_FLAT (高召回率)", "value": "IVF_FLAT"}, {"label": "IVF_SQ8 (内存优化)", "value": "IVF_SQ8"}, {"label": "IVF_PQ (高压缩)", "value": "IVF_PQ"}, {"label": "FLAT (精确搜索)", "value": "FLAT"}, {"label": "HNSW_SQ (HNSW + 标量量化)", "value": "HNSW_SQ"}, {"label": "HNSW_PQ (HNSW + 乘积量化)", "value": "HNSW_PQ"}, {"label": "SCANN (可扩展近邻)", "value": "SCANN"}, {"label": "DISKANN (磁盘索引)", "value": "DISKANN"}], "required": true, "description": "索引类型决定了查询性能和资源消耗。AUTOINDEX 适合大多数场景"}, {"name": "consistency_level", "type": "string", "label": "一致性级别", "widget": "select", "default": "Bounded", "options": [{"label": "Strong (强一致性)", "value": "Strong"}, {"label": "Bounded (有界一致性，推荐)", "value": "Bounded"}, {"label": "Session (会话一致性)", "value": "Session"}, {"label": "Eventually (最终一致性)", "value": "Eventually"}], "required": false, "description": "数据一致性级别，影响查询结果的实时性和性能"}, {"name": "enable_mmap", "type": "boolean", "label": "启用内存映射", "widget": "select", "default": true, "options": [{"label": "启用 (推荐)", "value": true}, {"label": "禁用", "value": false}], "required": false, "description": "启用 mmap 可显著降低内存占用，允许存储更大量数据"}, {"name": "num_shards", "type": "number", "label": "分片数量", "widget": "select", "default": 1, "options": [{"label": "1 (默认)", "value": 1}, {"label": "2", "value": 2}, {"label": "4", "value": 4}, {"label": "8", "value": 8}, {"label": "16", "value": 16}], "required": false, "description": "分片数量。建议：每 2 亿实体或每 100GB 数据设置一个分片"}, {"name": "enable_dynamic_field", "type": "boolean", "label": "启用动态字段", "widget": "select", "default": true, "options": [{"label": "启用 (推荐)", "value": true}, {"label": "禁用", "value": false}], "required": false, "description": "启用后可插入任意动态字段，动态字段保存在 $meta 字段中"}, {"name": "collection.ttl.seconds", "type": "number", "label": "数据过期时间 (TTL, 秒)", "widget": "select", "default": 0, "options": [{"label": "永不过期 (默认)", "value": 0}, {"label": "1 天 (86400秒)", "value": 86400}, {"label": "7 天 (604800秒)", "value": 604800}, {"label": "30 天 (2592000秒)", "value": 2592000}, {"label": "90 天 (7776000秒)", "value": 7776000}], "required": false, "description": "集合中数据的存活时间。到期后数据将被自动删除，适合临时数据场景"}]', false, '2025-12-23 14:17:47', '2026-04-27 09:31:30.610656', false);
INSERT INTO public.vector_database (id, provider, provider_display_name, vector_db_name, vector_db_display_name, description, is_local, parameters, enable, created_at, updated_at, deleted_flag) VALUES (7, 'Alibaba', '阿里云', 'DashVector', 'DashVector', '全托管向量数据库服务', false, '[{"name": "dimension", "type": "number", "label": "向量维度", "widget": "select", "default": 1536, "options": [{"label": "512", "value": 512}, {"label": "768", "value": 768}, {"label": "1024", "value": 1024}, {"label": "1536 (OpenAI)", "value": 1536}, {"label": "3072 (text-embedding-3)", "value": 3072}, {"label": "20000 (最大上限)", "value": 20000}], "required": true, "description": "向量维度，必须与嵌入模型的输出维度一致。范围：1-20000"}, {"name": "metric", "type": "string", "label": "距离度量方式", "widget": "select", "default": "cosine", "options": [{"label": "Cosine (余弦相似度)", "value": "cosine", "description": "适用于文本相似度、语义搜索，推荐用于大多数 NLP 场景"}, {"label": "DotProduct (内积)", "value": "dotproduct", "description": "适用于归一化向量，计算速度快"}, {"label": "Euclidean (欧氏距离)", "value": "euclidean", "description": "适用于几何距离计算，推荐用于图像、坐标类数据"}], "required": true, "description": "注意：选择 Cosine 时，向量类型必须是 float"}, {"name": "dtype", "type": "string", "label": "向量数据类型", "widget": "select", "default": "float", "options": [{"label": "Float (浮点型)", "value": "float", "description": "高精度向量，支持所有距离度量方式，推荐用于大多数场景"}, {"label": "Int8 (整型)", "value": "int", "description": "低精度量化向量，节省存储，仅支持 DotProduct 和 Euclidean"}], "required": false, "description": "向量数据类型。当 metric=cosine 时必须是 float"}, {"name": "quantize_type", "type": "string", "label": "量化策略", "widget": "select", "default": "", "options": [{"label": "不启用 (默认)", "value": ""}, {"label": "SQ8 (8位量化)", "value": "SQ8", "description": "牺牲少量精度换取存储和查询性能提升，适合大规模向量"}, {"label": "Product Quantization", "value": "PQ", "description": "乘积量化，极大降低内存占用，适合超大规模场景"}], "required": false, "description": "向量动态量化策略，可降低存储成本和提升查询速度，但会损失一定精度"}, {"name": "timeout", "type": "number", "label": "创建超时时间 (秒)", "widget": "select", "default": -1, "options": [{"label": "异步模式 (不等待)", "value": -1}, {"label": "同步等待 (默认)", "value": 0}, {"label": "等待 10 秒", "value": 10}, {"label": "等待 30 秒", "value": 30}, {"label": "等待 60 秒", "value": 60}], "required": false, "description": "集合创建的超时设置。-1 为异步模式，0 为同步等待成功，>0 为同步等待指定秒数"}, {"name": "fields_schema", "type": "array", "label": "预定义字段 (可选)", "widget": "dynamic-list", "required": false, "itemSchema": {"name": {"type": "string", "label": "字段名"}, "type": {"type": "select", "label": "字段类型", "options": [{"label": "String (字符串)", "value": "str"}, {"label": "Integer (整数)", "value": "int"}, {"label": "Float (浮点数)", "value": "float"}, {"label": "Boolean (布尔值)", "value": "bool"}, {"label": "Long (长整数)", "value": "long"}]}}, "description": "预定义标量字段 Schema，可在插入数据前声明字段类型以提升性能。留空则支持动态 Schema", "placeholder": "可选配置，留空则支持动态字段"}]', true, '2025-12-23 14:17:47', '2026-05-15 11:05:43.290902', false);
INSERT INTO public.vector_database (id, provider, provider_display_name, vector_db_name, vector_db_display_name, description, is_local, parameters, enable, created_at, updated_at, deleted_flag) VALUES (1, 'Chroma', 'Chroma', 'Chroma', 'Chroma', '开源向量数据库，轻量级易用，默认Docker部署', true, '[]', false, '2025-12-23 14:17:47', '2026-05-15 10:13:51.682675', false);


--
-- Name: chat_sessions_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.chat_sessions_id_seq', 11013, true);


--
-- Name: chunking_strategies_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.chunking_strategies_id_seq', 4, true);


--
-- Name: collection_metadata_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.collection_metadata_id_seq', 4, true);


--
-- Name: document_loaders_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.document_loaders_id_seq', 15, true);


--
-- Name: embedding_models_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.embedding_models_id_seq', 34, true);


--
-- Name: eval_questions_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.eval_questions_id_seq', 21044, true);


--
-- Name: eval_sets_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.eval_sets_id_seq', 2, true);


--
-- Name: evaluation_baselines_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.evaluation_baselines_id_seq', 1, false);


--
-- Name: evaluation_results_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.evaluation_results_id_seq', 1180, true);


--
-- Name: evaluation_runs_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.evaluation_runs_id_seq', 28, true);


--
-- Name: evaluation_tasks_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.evaluation_tasks_id_seq', 28, true);


--
-- Name: llm_config_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.llm_config_id_seq', 15, true);


--
-- Name: message_retrieval_details_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.message_retrieval_details_id_seq', 100209, true);


--
-- Name: messages_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.messages_id_seq', 88293, true);


--
-- Name: prompt_template_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.prompt_template_id_seq', 59, true);


--
-- Name: qa_config_defaults_new_id_seq1; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.qa_config_defaults_new_id_seq1', 1, true);


--
-- Name: rerank_config_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.rerank_config_id_seq', 8, true);


--
-- Name: users_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.users_id_seq', 2, true);


--
-- Name: vector_database_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.vector_database_id_seq', 8, true);


--
-- Name: chat_sessions chat_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.chat_sessions
    ADD CONSTRAINT chat_sessions_pkey PRIMARY KEY (id);


--
-- Name: chunking_strategies chunking_strategies_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.chunking_strategies
    ADD CONSTRAINT chunking_strategies_pkey PRIMARY KEY (id);


--
-- Name: chunking_strategies chunking_strategies_strategy_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.chunking_strategies
    ADD CONSTRAINT chunking_strategies_strategy_code_key UNIQUE (strategy_code);


--
-- Name: collection_metadata collection_metadata_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_metadata
    ADD CONSTRAINT collection_metadata_pkey PRIMARY KEY (id);


--
-- Name: document_loaders document_loaders_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_loaders
    ADD CONSTRAINT document_loaders_pkey PRIMARY KEY (id);


--
-- Name: embedding_models embedding_models_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.embedding_models
    ADD CONSTRAINT embedding_models_pkey PRIMARY KEY (id);


--
-- Name: eval_questions eval_questions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.eval_questions
    ADD CONSTRAINT eval_questions_pkey PRIMARY KEY (id);


--
-- Name: eval_sets eval_sets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.eval_sets
    ADD CONSTRAINT eval_sets_pkey PRIMARY KEY (id);


--
-- Name: evaluation_baselines evaluation_baselines_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.evaluation_baselines
    ADD CONSTRAINT evaluation_baselines_pkey PRIMARY KEY (id);


--
-- Name: evaluation_results evaluation_results_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.evaluation_results
    ADD CONSTRAINT evaluation_results_pkey PRIMARY KEY (id);


--
-- Name: evaluation_runs evaluation_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.evaluation_runs
    ADD CONSTRAINT evaluation_runs_pkey PRIMARY KEY (id);


--
-- Name: evaluation_tasks evaluation_tasks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.evaluation_tasks
    ADD CONSTRAINT evaluation_tasks_pkey PRIMARY KEY (id);


--
-- Name: llm_config llm_config_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.llm_config
    ADD CONSTRAINT llm_config_pkey PRIMARY KEY (id);


--
-- Name: message_retrieval_details message_retrieval_details_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.message_retrieval_details
    ADD CONSTRAINT message_retrieval_details_pkey PRIMARY KEY (id);


--
-- Name: messages messages_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.messages
    ADD CONSTRAINT messages_pkey PRIMARY KEY (id);


--
-- Name: prompt_template prompt_template_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prompt_template
    ADD CONSTRAINT prompt_template_pkey PRIMARY KEY (id);


--
-- Name: qa_config_defaults qa_config_defaults_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.qa_config_defaults
    ADD CONSTRAINT qa_config_defaults_name_key UNIQUE (name);


--
-- Name: qa_config_defaults qa_config_defaults_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.qa_config_defaults
    ADD CONSTRAINT qa_config_defaults_pkey PRIMARY KEY (id);


--
-- Name: rerank_config rerank_config_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rerank_config
    ADD CONSTRAINT rerank_config_pkey PRIMARY KEY (id);


--
-- Name: embedding_models uk_embedding_provider_model; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.embedding_models
    ADD CONSTRAINT uk_embedding_provider_model UNIQUE (provider, model_name);


--
-- Name: llm_config uk_llm_provider_model; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.llm_config
    ADD CONSTRAINT uk_llm_provider_model UNIQUE (provider, model_name);


--
-- Name: vector_database uk_provider_db; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vector_database
    ADD CONSTRAINT uk_provider_db UNIQUE (provider, vector_db_name);


--
-- Name: collection_metadata uk_provider_vector_db_collection; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_metadata
    ADD CONSTRAINT uk_provider_vector_db_collection UNIQUE (provider, vector_db_name, collection_name);


--
-- Name: rerank_config uk_rerank_provider_model; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rerank_config
    ADD CONSTRAINT uk_rerank_provider_model UNIQUE (provider, model_name);


--
-- Name: prompt_template uk_template_version; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prompt_template
    ADD CONSTRAINT uk_template_version UNIQUE (template_code, version);


--
-- Name: eval_questions uq_eval_questions_set_key_deleted; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.eval_questions
    ADD CONSTRAINT uq_eval_questions_set_key_deleted UNIQUE (eval_set_id, dedupe_key, deleted_flag);


--
-- Name: evaluation_baselines uq_evaluation_baselines_collection_deleted; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.evaluation_baselines
    ADD CONSTRAINT uq_evaluation_baselines_collection_deleted UNIQUE (collection_name, deleted_flag);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: vector_database vector_database_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vector_database
    ADD CONSTRAINT vector_database_pkey PRIMARY KEY (id);


--
-- Name: idx_collection_metadata_collection_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_collection_metadata_collection_name ON public.collection_metadata USING btree (collection_name);


--
-- Name: idx_collection_metadata_provider; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_collection_metadata_provider ON public.collection_metadata USING btree (provider);


--
-- Name: idx_collection_metadata_vector_db_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_collection_metadata_vector_db_name ON public.collection_metadata USING btree (vector_db_name);


--
-- Name: idx_messages_client_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_messages_client_id ON public.messages USING btree (session_id, client_message_id);


--
-- Name: idx_messages_session_list; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_messages_session_list ON public.messages USING btree (session_id, id) WHERE (deleted_flag = false);


--
-- Name: idx_retrieval_details_msg; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_retrieval_details_msg ON public.message_retrieval_details USING btree (message_id) WHERE (deleted_flag = false);


--
-- Name: idx_sessions_user_list; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sessions_user_list ON public.chat_sessions USING btree (user_id, updated_at DESC) WHERE (deleted_flag = false);


--
-- Name: ix_eval_questions_dedupe_key; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_eval_questions_dedupe_key ON public.eval_questions USING btree (dedupe_key);


--
-- Name: ix_eval_questions_eval_set_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_eval_questions_eval_set_id ON public.eval_questions USING btree (eval_set_id);


--
-- Name: ix_evaluation_baselines_collection_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_evaluation_baselines_collection_name ON public.evaluation_baselines USING btree (collection_name);


--
-- Name: ix_evaluation_results_run_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_evaluation_results_run_id ON public.evaluation_results USING btree (run_id);


--
-- Name: ix_evaluation_tasks_eval_set_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_evaluation_tasks_eval_set_id ON public.evaluation_tasks USING btree (eval_set_id);


--
-- Name: uk_users_account; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uk_users_account ON public.users USING btree (account) WHERE (deleted_flag = false);


--
-- Name: chunking_strategies tr_chunking_strategies_updated; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_chunking_strategies_updated BEFORE UPDATE ON public.chunking_strategies FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: document_loaders tr_document_loaders_updated; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_document_loaders_updated BEFORE UPDATE ON public.document_loaders FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: embedding_models tr_embedding_models_updated; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_embedding_models_updated BEFORE UPDATE ON public.embedding_models FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: llm_config tr_llm_config_updated; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_llm_config_updated BEFORE UPDATE ON public.llm_config FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: prompt_template tr_prompt_template_updated; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_prompt_template_updated BEFORE UPDATE ON public.prompt_template FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: qa_config_defaults tr_qa_config_defaults_updated; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_qa_config_defaults_updated BEFORE UPDATE ON public.qa_config_defaults FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: rerank_config tr_rerank_config_updated; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_rerank_config_updated BEFORE UPDATE ON public.rerank_config FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: vector_database tr_vector_database_updated; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_vector_database_updated BEFORE UPDATE ON public.vector_database FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: eval_questions eval_questions_eval_set_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.eval_questions
    ADD CONSTRAINT eval_questions_eval_set_id_fkey FOREIGN KEY (eval_set_id) REFERENCES public.eval_sets(id) ON DELETE CASCADE;


--
-- Name: evaluation_baselines evaluation_baselines_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.evaluation_baselines
    ADD CONSTRAINT evaluation_baselines_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.evaluation_runs(id) ON DELETE CASCADE;


--
-- Name: evaluation_tasks evaluation_tasks_eval_set_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.evaluation_tasks
    ADD CONSTRAINT evaluation_tasks_eval_set_id_fkey FOREIGN KEY (eval_set_id) REFERENCES public.eval_sets(id) ON DELETE CASCADE;


--
-- Name: chat_sessions fk_chat_sessions_user; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.chat_sessions
    ADD CONSTRAINT fk_chat_sessions_user FOREIGN KEY (user_id) REFERENCES public.users(id);


--
-- Name: message_retrieval_details fk_message_retrieval_details_message; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.message_retrieval_details
    ADD CONSTRAINT fk_message_retrieval_details_message FOREIGN KEY (message_id) REFERENCES public.messages(id) ON DELETE CASCADE;


--
-- Name: messages fk_messages_session; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.messages
    ADD CONSTRAINT fk_messages_session FOREIGN KEY (session_id) REFERENCES public.chat_sessions(id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--

\unrestrict QfO7WyAAF1D3qfA8RXNgzJ02x0BuR01Gg4mDzniXgFlPXB5qAMXy09GXIJZrJcY


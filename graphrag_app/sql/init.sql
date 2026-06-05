--
-- PostgreSQL database dump
--

\restrict CnGTJ7MkBEj4sRJXphhNe92fVb4umRCmnepFsXSa3oXwwQ16oxNt2mblxaT2CV4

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

DROP TRIGGER IF EXISTS tr_vector_database_updated ON graphrag.vector_database;
DROP TRIGGER IF EXISTS tr_users_updated ON graphrag.users;
DROP TRIGGER IF EXISTS tr_rerank_config_updated ON graphrag.rerank_config;
DROP TRIGGER IF EXISTS tr_qa_config_defaults_updated ON graphrag.qa_config_defaults;
DROP TRIGGER IF EXISTS tr_prompt_template_updated ON graphrag.prompt_template;
DROP TRIGGER IF EXISTS tr_messages_updated ON graphrag.messages;
DROP TRIGGER IF EXISTS tr_message_retrieval_details_updated ON graphrag.message_retrieval_details;
DROP TRIGGER IF EXISTS tr_llm_config_updated ON graphrag.llm_config;
DROP TRIGGER IF EXISTS tr_embedding_config_updated ON graphrag.embedding_config;
DROP TRIGGER IF EXISTS tr_chat_sessions_updated ON graphrag.chat_sessions;
DROP INDEX IF EXISTS graphrag.ix_messages_session_id;
DROP INDEX IF EXISTS graphrag.ix_messages_client_message_id;
DROP INDEX IF EXISTS graphrag.ix_message_retrieval_details_message_id;
DROP INDEX IF EXISTS graphrag.ix_graphrag_vector_database_vector_db_name;
DROP INDEX IF EXISTS graphrag.ix_graphrag_vector_database_provider;
DROP INDEX IF EXISTS graphrag.ix_graphrag_users_account;
DROP INDEX IF EXISTS graphrag.ix_graphrag_rerank_config_provider;
DROP INDEX IF EXISTS graphrag.ix_graphrag_rerank_config_model_name;
DROP INDEX IF EXISTS graphrag.ix_graphrag_llm_config_provider;
DROP INDEX IF EXISTS graphrag.ix_graphrag_llm_config_model_name;
DROP INDEX IF EXISTS graphrag.ix_graphrag_embedding_config_provider;
DROP INDEX IF EXISTS graphrag.ix_graphrag_embedding_config_model_name;
DROP INDEX IF EXISTS graphrag.ix_chat_sessions_user_id;
DROP INDEX IF EXISTS graphrag.idx_vector_database_provider;
DROP INDEX IF EXISTS graphrag.idx_vector_database_db_name;
DROP INDEX IF EXISTS graphrag.idx_users_account;
DROP INDEX IF EXISTS graphrag.idx_rerank_config_provider;
DROP INDEX IF EXISTS graphrag.idx_rerank_config_model_name;
DROP INDEX IF EXISTS graphrag.idx_llm_config_provider;
DROP INDEX IF EXISTS graphrag.idx_llm_config_model_name;
DROP INDEX IF EXISTS graphrag.idx_embedding_config_provider;
DROP INDEX IF EXISTS graphrag.idx_embedding_config_model_name;
ALTER TABLE IF EXISTS ONLY graphrag.vector_database DROP CONSTRAINT IF EXISTS vector_database_pkey;
ALTER TABLE IF EXISTS ONLY graphrag.users DROP CONSTRAINT IF EXISTS users_pkey;
ALTER TABLE IF EXISTS ONLY graphrag.vector_database DROP CONSTRAINT IF EXISTS uk_vector_db_provider_name;
ALTER TABLE IF EXISTS ONLY graphrag.prompt_template DROP CONSTRAINT IF EXISTS uk_template_version;
ALTER TABLE IF EXISTS ONLY graphrag.rerank_config DROP CONSTRAINT IF EXISTS uk_rerank_config_provider_model;
ALTER TABLE IF EXISTS ONLY graphrag.qa_config_defaults DROP CONSTRAINT IF EXISTS uk_qa_config_name;
ALTER TABLE IF EXISTS ONLY graphrag.llm_config DROP CONSTRAINT IF EXISTS uk_llm_config_provider_model;
ALTER TABLE IF EXISTS ONLY graphrag.embedding_config DROP CONSTRAINT IF EXISTS uk_embedding_config_provider_model;
ALTER TABLE IF EXISTS ONLY graphrag.rerank_config DROP CONSTRAINT IF EXISTS rerank_config_pkey;
ALTER TABLE IF EXISTS ONLY graphrag.qa_config_defaults DROP CONSTRAINT IF EXISTS qa_config_defaults_pkey;
ALTER TABLE IF EXISTS ONLY graphrag.prompt_template DROP CONSTRAINT IF EXISTS prompt_template_pkey;
ALTER TABLE IF EXISTS ONLY graphrag.messages DROP CONSTRAINT IF EXISTS messages_pkey;
ALTER TABLE IF EXISTS ONLY graphrag.message_retrieval_details DROP CONSTRAINT IF EXISTS message_retrieval_details_pkey;
ALTER TABLE IF EXISTS ONLY graphrag.llm_config DROP CONSTRAINT IF EXISTS llm_config_pkey;
ALTER TABLE IF EXISTS ONLY graphrag.embedding_config DROP CONSTRAINT IF EXISTS embedding_config_pkey;
ALTER TABLE IF EXISTS ONLY graphrag.chat_sessions DROP CONSTRAINT IF EXISTS chat_sessions_pkey;
ALTER TABLE IF EXISTS graphrag.vector_database ALTER COLUMN id DROP DEFAULT;
ALTER TABLE IF EXISTS graphrag.users ALTER COLUMN id DROP DEFAULT;
ALTER TABLE IF EXISTS graphrag.rerank_config ALTER COLUMN id DROP DEFAULT;
ALTER TABLE IF EXISTS graphrag.qa_config_defaults ALTER COLUMN id DROP DEFAULT;
ALTER TABLE IF EXISTS graphrag.prompt_template ALTER COLUMN id DROP DEFAULT;
ALTER TABLE IF EXISTS graphrag.messages ALTER COLUMN id DROP DEFAULT;
ALTER TABLE IF EXISTS graphrag.message_retrieval_details ALTER COLUMN id DROP DEFAULT;
ALTER TABLE IF EXISTS graphrag.llm_config ALTER COLUMN id DROP DEFAULT;
ALTER TABLE IF EXISTS graphrag.embedding_config ALTER COLUMN id DROP DEFAULT;
ALTER TABLE IF EXISTS graphrag.chat_sessions ALTER COLUMN id DROP DEFAULT;
DROP SEQUENCE IF EXISTS graphrag.vector_database_id_seq;
DROP TABLE IF EXISTS graphrag.vector_database;
DROP SEQUENCE IF EXISTS graphrag.users_id_seq;
DROP TABLE IF EXISTS graphrag.users;
DROP SEQUENCE IF EXISTS graphrag.rerank_config_id_seq;
DROP TABLE IF EXISTS graphrag.rerank_config;
DROP SEQUENCE IF EXISTS graphrag.qa_config_defaults_id_seq;
DROP TABLE IF EXISTS graphrag.qa_config_defaults;
DROP SEQUENCE IF EXISTS graphrag.prompt_template_id_seq;
DROP TABLE IF EXISTS graphrag.prompt_template;
DROP SEQUENCE IF EXISTS graphrag.messages_id_seq;
DROP TABLE IF EXISTS graphrag.messages;
DROP SEQUENCE IF EXISTS graphrag.message_retrieval_details_id_seq;
DROP TABLE IF EXISTS graphrag.message_retrieval_details;
DROP SEQUENCE IF EXISTS graphrag.llm_config_id_seq;
DROP TABLE IF EXISTS graphrag.llm_config;
DROP SEQUENCE IF EXISTS graphrag.embedding_config_id_seq;
DROP TABLE IF EXISTS graphrag.embedding_config;
DROP SEQUENCE IF EXISTS graphrag.chat_sessions_id_seq;
DROP TABLE IF EXISTS graphrag.chat_sessions;
DROP FUNCTION IF EXISTS graphrag.update_updated_at_column();
DROP SCHEMA IF EXISTS graphrag;
--
-- Name: graphrag; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA graphrag;


--
-- Name: update_updated_at_column(); Type: FUNCTION; Schema: graphrag; Owner: -
--

CREATE FUNCTION graphrag.update_updated_at_column() RETURNS trigger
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
-- Name: chat_sessions; Type: TABLE; Schema: graphrag; Owner: -
--

CREATE TABLE graphrag.chat_sessions (
    id bigint NOT NULL,
    user_id bigint NOT NULL,
    title text DEFAULT '新对话'::text NOT NULL,
    summary text,
    metadata json DEFAULT '{}'::json NOT NULL,
    deleted_flag boolean DEFAULT false NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: TABLE chat_sessions; Type: COMMENT; Schema: graphrag; Owner: -
--

COMMENT ON TABLE graphrag.chat_sessions IS '会话表';


--
-- Name: chat_sessions_id_seq; Type: SEQUENCE; Schema: graphrag; Owner: -
--

CREATE SEQUENCE graphrag.chat_sessions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: chat_sessions_id_seq; Type: SEQUENCE OWNED BY; Schema: graphrag; Owner: -
--

ALTER SEQUENCE graphrag.chat_sessions_id_seq OWNED BY graphrag.chat_sessions.id;


--
-- Name: embedding_config; Type: TABLE; Schema: graphrag; Owner: -
--

CREATE TABLE graphrag.embedding_config (
    provider character varying(64) NOT NULL,
    provider_display_name character varying(128) NOT NULL,
    model_name character varying(128) NOT NULL,
    model_display_name character varying(256) NOT NULL,
    is_local boolean NOT NULL,
    description text,
    dimensions json,
    max_input_length integer,
    tokenizer_path character varying(512),
    base_url character varying(512),
    api_key_env character varying(64),
    model_config_extra json,
    is_enabled boolean NOT NULL,
    id bigint NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean NOT NULL
);


--
-- Name: TABLE embedding_config; Type: COMMENT; Schema: graphrag; Owner: -
--

COMMENT ON TABLE graphrag.embedding_config IS 'Embedding配置表';


--
-- Name: embedding_config_id_seq; Type: SEQUENCE; Schema: graphrag; Owner: -
--

CREATE SEQUENCE graphrag.embedding_config_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: embedding_config_id_seq; Type: SEQUENCE OWNED BY; Schema: graphrag; Owner: -
--

ALTER SEQUENCE graphrag.embedding_config_id_seq OWNED BY graphrag.embedding_config.id;


--
-- Name: llm_config; Type: TABLE; Schema: graphrag; Owner: -
--

CREATE TABLE graphrag.llm_config (
    provider character varying(64) NOT NULL,
    provider_display_name character varying(128) NOT NULL,
    model_name character varying(100) NOT NULL,
    model_display_name character varying(150) NOT NULL,
    model_type character varying(32) NOT NULL,
    description text,
    base_url character varying(512),
    api_key_env character varying(64),
    api_version character varying(64),
    region character varying(64),
    auth_type character varying(32) NOT NULL,
    supports_reasoning boolean NOT NULL,
    supports_streaming boolean NOT NULL,
    supports_vision boolean NOT NULL,
    supports_function boolean NOT NULL,
    context_window integer,
    max_input_tokens integer,
    max_output_tokens integer,
    tokenizer_path character varying(256),
    default_parameters jsonb DEFAULT '{}'::jsonb NOT NULL,
    provider_extra jsonb DEFAULT '{}'::jsonb NOT NULL,
    extra_headers jsonb,
    is_enabled boolean NOT NULL,
    id integer NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean NOT NULL
);


--
-- Name: TABLE llm_config; Type: COMMENT; Schema: graphrag; Owner: -
--

COMMENT ON TABLE graphrag.llm_config IS 'LLM配置表';


--
-- Name: llm_config_id_seq; Type: SEQUENCE; Schema: graphrag; Owner: -
--

CREATE SEQUENCE graphrag.llm_config_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: llm_config_id_seq; Type: SEQUENCE OWNED BY; Schema: graphrag; Owner: -
--

ALTER SEQUENCE graphrag.llm_config_id_seq OWNED BY graphrag.llm_config.id;


--
-- Name: message_retrieval_details; Type: TABLE; Schema: graphrag; Owner: -
--

CREATE TABLE graphrag.message_retrieval_details (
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
-- Name: TABLE message_retrieval_details; Type: COMMENT; Schema: graphrag; Owner: -
--

COMMENT ON TABLE graphrag.message_retrieval_details IS '消息检索详情表';


--
-- Name: message_retrieval_details_id_seq; Type: SEQUENCE; Schema: graphrag; Owner: -
--

CREATE SEQUENCE graphrag.message_retrieval_details_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: message_retrieval_details_id_seq; Type: SEQUENCE OWNED BY; Schema: graphrag; Owner: -
--

ALTER SEQUENCE graphrag.message_retrieval_details_id_seq OWNED BY graphrag.message_retrieval_details.id;


--
-- Name: messages; Type: TABLE; Schema: graphrag; Owner: -
--

CREATE TABLE graphrag.messages (
    id bigint NOT NULL,
    session_id bigint NOT NULL,
    client_message_id character varying(64),
    role character varying(20) NOT NULL,
    content text NOT NULL,
    thought_content text,
    rating boolean,
    total_tokens integer DEFAULT 0 NOT NULL,
    retrieval_refs json DEFAULT '[]'::json NOT NULL,
    statistics_data json DEFAULT '{}'::json NOT NULL,
    deleted_flag boolean DEFAULT false NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: TABLE messages; Type: COMMENT; Schema: graphrag; Owner: -
--

COMMENT ON TABLE graphrag.messages IS '消息表';


--
-- Name: messages_id_seq; Type: SEQUENCE; Schema: graphrag; Owner: -
--

CREATE SEQUENCE graphrag.messages_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: messages_id_seq; Type: SEQUENCE OWNED BY; Schema: graphrag; Owner: -
--

ALTER SEQUENCE graphrag.messages_id_seq OWNED BY graphrag.messages.id;


--
-- Name: prompt_template; Type: TABLE; Schema: graphrag; Owner: -
--

CREATE TABLE graphrag.prompt_template (
    template_code character varying(64) NOT NULL,
    template_name character varying(100) NOT NULL,
    template_type smallint NOT NULL,
    language smallint DEFAULT '1'::smallint NOT NULL,
    version character varying(32) NOT NULL,
    system_prompt text,
    user_prompt_template text NOT NULL,
    variables jsonb NOT NULL,
    example_input jsonb,
    example_output text,
    description text,
    is_enabled boolean NOT NULL,
    id integer NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean NOT NULL
);


--
-- Name: TABLE prompt_template; Type: COMMENT; Schema: graphrag; Owner: -
--

COMMENT ON TABLE graphrag.prompt_template IS '提示词模板表';


--
-- Name: COLUMN prompt_template.template_type; Type: COMMENT; Schema: graphrag; Owner: -
--

COMMENT ON COLUMN graphrag.prompt_template.template_type IS '模板类型: 1-rag查询 2-查询重写 3-hyde 4-重排序 5-摘要 6-查询扩展 7-查询分解 8-问答 9-翻译 10-答案精炼 11-格式转换';


--
-- Name: COLUMN prompt_template.language; Type: COMMENT; Schema: graphrag; Owner: -
--

COMMENT ON COLUMN graphrag.prompt_template.language IS '语言: 1-中文 2-英文 3-多语言';


--
-- Name: COLUMN prompt_template.deleted_flag; Type: COMMENT; Schema: graphrag; Owner: -
--

COMMENT ON COLUMN graphrag.prompt_template.deleted_flag IS '删除标记: false-活跃, true-已删除';


--
-- Name: prompt_template_id_seq; Type: SEQUENCE; Schema: graphrag; Owner: -
--

CREATE SEQUENCE graphrag.prompt_template_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: prompt_template_id_seq; Type: SEQUENCE OWNED BY; Schema: graphrag; Owner: -
--

ALTER SEQUENCE graphrag.prompt_template_id_seq OWNED BY graphrag.prompt_template.id;


--
-- Name: qa_config_defaults; Type: TABLE; Schema: graphrag; Owner: -
--

CREATE TABLE graphrag.qa_config_defaults (
    name character varying(64) NOT NULL,
    description text,
    answer_llm_config jsonb NOT NULL,
    fast_llm_config jsonb NOT NULL,
    retrieval_config jsonb NOT NULL,
    memory_config jsonb NOT NULL,
    is_active boolean NOT NULL,
    id integer NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean NOT NULL
);


--
-- Name: TABLE qa_config_defaults; Type: COMMENT; Schema: graphrag; Owner: -
--

COMMENT ON TABLE graphrag.qa_config_defaults IS '问答配置默认值表';


--
-- Name: COLUMN qa_config_defaults.is_active; Type: COMMENT; Schema: graphrag; Owner: -
--

COMMENT ON COLUMN graphrag.qa_config_defaults.is_active IS '是否为当前激活的配置';


--
-- Name: COLUMN qa_config_defaults.deleted_flag; Type: COMMENT; Schema: graphrag; Owner: -
--

COMMENT ON COLUMN graphrag.qa_config_defaults.deleted_flag IS '删除标记: false-活跃, true-已删除';


--
-- Name: qa_config_defaults_id_seq; Type: SEQUENCE; Schema: graphrag; Owner: -
--

CREATE SEQUENCE graphrag.qa_config_defaults_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: qa_config_defaults_id_seq; Type: SEQUENCE OWNED BY; Schema: graphrag; Owner: -
--

ALTER SEQUENCE graphrag.qa_config_defaults_id_seq OWNED BY graphrag.qa_config_defaults.id;


--
-- Name: rerank_config; Type: TABLE; Schema: graphrag; Owner: -
--

CREATE TABLE graphrag.rerank_config (
    provider character varying(64) NOT NULL,
    provider_display_name character varying(128) NOT NULL,
    model_name character varying(128) NOT NULL,
    model_display_name character varying(256) NOT NULL,
    description text,
    is_local boolean NOT NULL,
    base_url character varying(512),
    api_key_env character varying(64),
    auth_type character varying(32) NOT NULL,
    parameters json,
    tokenizer_path character varying(512),
    is_enabled boolean NOT NULL,
    score_direction character varying(20) NOT NULL,
    score_min double precision,
    score_max double precision,
    id bigint NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean NOT NULL
);


--
-- Name: TABLE rerank_config; Type: COMMENT; Schema: graphrag; Owner: -
--

COMMENT ON TABLE graphrag.rerank_config IS 'Rerank配置表';


--
-- Name: rerank_config_id_seq; Type: SEQUENCE; Schema: graphrag; Owner: -
--

CREATE SEQUENCE graphrag.rerank_config_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: rerank_config_id_seq; Type: SEQUENCE OWNED BY; Schema: graphrag; Owner: -
--

ALTER SEQUENCE graphrag.rerank_config_id_seq OWNED BY graphrag.rerank_config.id;


--
-- Name: users; Type: TABLE; Schema: graphrag; Owner: -
--

CREATE TABLE graphrag.users (
    id bigint NOT NULL,
    account character varying(50) NOT NULL,
    password_hash text NOT NULL,
    role character varying(20) NOT NULL,
    nickname character varying(100),
    avatar_url text,
    email character varying(255),
    deleted_flag boolean NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: TABLE users; Type: COMMENT; Schema: graphrag; Owner: -
--

COMMENT ON TABLE graphrag.users IS '用户表';


--
-- Name: users_id_seq; Type: SEQUENCE; Schema: graphrag; Owner: -
--

CREATE SEQUENCE graphrag.users_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: users_id_seq; Type: SEQUENCE OWNED BY; Schema: graphrag; Owner: -
--

ALTER SEQUENCE graphrag.users_id_seq OWNED BY graphrag.users.id;


--
-- Name: vector_database; Type: TABLE; Schema: graphrag; Owner: -
--

CREATE TABLE graphrag.vector_database (
    provider character varying(64) NOT NULL,
    provider_display_name character varying(128) NOT NULL,
    vector_db_name character varying(64) NOT NULL,
    vector_db_display_name character varying(128) NOT NULL,
    description text,
    is_local boolean NOT NULL,
    parameters json,
    enable boolean NOT NULL,
    hybrid_support character varying(16) DEFAULT 'none'::character varying NOT NULL,
    id bigint NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean NOT NULL
);


--
-- Name: TABLE vector_database; Type: COMMENT; Schema: graphrag; Owner: -
--

COMMENT ON TABLE graphrag.vector_database IS '向量数据库配置表';


--
-- Name: COLUMN vector_database.hybrid_support; Type: COMMENT; Schema: graphrag; Owner: -
--

COMMENT ON COLUMN graphrag.vector_database.hybrid_support IS '混合检索支持级别: native（原生支持 BM25 + 向量 RRF 融合）| none（不支持，纯向量检索）';


--
-- Name: vector_database_id_seq; Type: SEQUENCE; Schema: graphrag; Owner: -
--

CREATE SEQUENCE graphrag.vector_database_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: vector_database_id_seq; Type: SEQUENCE OWNED BY; Schema: graphrag; Owner: -
--

ALTER SEQUENCE graphrag.vector_database_id_seq OWNED BY graphrag.vector_database.id;


--
-- Name: chat_sessions id; Type: DEFAULT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.chat_sessions ALTER COLUMN id SET DEFAULT nextval('graphrag.chat_sessions_id_seq'::regclass);


--
-- Name: embedding_config id; Type: DEFAULT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.embedding_config ALTER COLUMN id SET DEFAULT nextval('graphrag.embedding_config_id_seq'::regclass);


--
-- Name: llm_config id; Type: DEFAULT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.llm_config ALTER COLUMN id SET DEFAULT nextval('graphrag.llm_config_id_seq'::regclass);


--
-- Name: message_retrieval_details id; Type: DEFAULT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.message_retrieval_details ALTER COLUMN id SET DEFAULT nextval('graphrag.message_retrieval_details_id_seq'::regclass);


--
-- Name: messages id; Type: DEFAULT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.messages ALTER COLUMN id SET DEFAULT nextval('graphrag.messages_id_seq'::regclass);


--
-- Name: prompt_template id; Type: DEFAULT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.prompt_template ALTER COLUMN id SET DEFAULT nextval('graphrag.prompt_template_id_seq'::regclass);


--
-- Name: qa_config_defaults id; Type: DEFAULT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.qa_config_defaults ALTER COLUMN id SET DEFAULT nextval('graphrag.qa_config_defaults_id_seq'::regclass);


--
-- Name: rerank_config id; Type: DEFAULT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.rerank_config ALTER COLUMN id SET DEFAULT nextval('graphrag.rerank_config_id_seq'::regclass);


--
-- Name: users id; Type: DEFAULT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.users ALTER COLUMN id SET DEFAULT nextval('graphrag.users_id_seq'::regclass);


--
-- Name: vector_database id; Type: DEFAULT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.vector_database ALTER COLUMN id SET DEFAULT nextval('graphrag.vector_database_id_seq'::regclass);


--
-- Data for Name: embedding_config; Type: TABLE DATA; Schema: graphrag; Owner: -
--

COPY graphrag.embedding_config (provider, provider_display_name, model_name, model_display_name, is_local, description, dimensions, max_input_length, tokenizer_path, base_url, api_key_env, model_config_extra, is_enabled, id, created_at, updated_at, deleted_flag) FROM stdin;
Alibaba	阿里云	text-embedding-v3	cl100k_base	f	支持Matryoshka动态维度(64-1024)，支持50+主流语种	[1024, 768, 512, 256, 128, 64]	8192	cl100k_base	https://dashscope.aliyuncs.com/compatible-mode/v1	\N	{}	t	2	2026-05-29 08:37:38.522367	2026-06-04 10:49:38.321892	f
Alibaba	阿里云	text-embedding-v4	cl100k_base	f	最新旗舰Qwen3内核，支持8k+长文，支持全动态维度(64-2048)	[1024, 2048, 1536, 768, 512, 256, 128, 64]	8192	cl100k_base	https://dashscope.aliyuncs.com/compatible-mode/v1	\N	{}	t	1	2026-05-29 08:37:38.522367	2026-06-04 10:49:38.321892	f
Z.ai	智谱AI	embedding-3	cl100k_base	f	智谱AI最新旗舰，支持高维	[256, 512, 1024, 2048]	3072	cl100k_base	https://open.bigmodel.cn/api/paas/v4	\N	{}	f	3	2026-05-29 08:37:38.522367	2026-06-04 10:49:38.321892	f
HuggingFace	HuggingFace	BAAI/bge-m3	bge-m3	t	BGE-M3 多语言嵌入模型，支持100+种语言，最高8192 tokens，稠密/稀疏/多向量三种检索模式	[1024]	8192	BAAI/bge-m3	\N	\N	{}	f	4	2026-05-29 08:37:38.522367	2026-06-04 10:12:34.806902	f
HuggingFace	HuggingFace	BAAI/bge-large-zh-v1.5	bge-large-zh-v1.5	t	BGE-large-zh-v1.5 专为中文优化，精度高，适合对质量要求高的纯中文场景	[1024]	512	BAAI/bge-large-zh-v1.5	\N	\N	{}	f	5	2026-05-29 08:37:38.522367	2026-06-04 10:12:34.812244	f
HuggingFace	HuggingFace	BAAI/bge-base-zh-v1.5	bge-base-zh-v1.5	t	BGE-base-zh-v1.5 轻量级中文嵌入模型，性能与效率的最佳平衡	[768]	512	BAAI/bge-base-zh-v1.5	\N	\N	{}	f	6	2026-05-29 08:37:38.522367	2026-06-04 10:12:34.817554	f
\.


--
-- Data for Name: llm_config; Type: TABLE DATA; Schema: graphrag; Owner: -
--

COPY graphrag.llm_config (provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_key_env, api_version, region, auth_type, supports_reasoning, supports_streaming, supports_vision, supports_function, context_window, max_input_tokens, max_output_tokens, default_parameters, provider_extra, extra_headers, is_enabled, id, created_at, updated_at, deleted_flag) FROM stdin;
Bytedance	字节跳动	doubao-seed-1-6-251015	Doubao Seed 1.6	chat	豆包1.6最新版本，综合能力强	http://ark.cn-beijing.volces.com/api/v3	\N	\N	cn-beijing	bearer	f	t	f	t	256000	256000	8192	{}	{}	\N	f	1	2026-05-29 08:37:38.157283	2026-05-29 08:37:38.157283	f
Bytedance	字节跳动	doubao-seed-1-6-lite-251015	Doubao Seed 1.6 Lite	chat	豆包1.6轻量版，高性价比	http://ark.cn-beijing.volces.com/api/v3	\N	\N	cn-beijing	bearer	f	t	f	t	256000	256000	8192	{}	{}	\N	f	2	2026-05-29 08:37:38.157283	2026-05-29 08:37:38.157283	f
Bytedance	字节跳动	doubao-seed-1-6-flash-250828	Doubao Seed 1.6 Flash	chat	豆包1.6极速版，响应速度最快	http://ark.cn-beijing.volces.com/api/v3	\N	\N	cn-beijing	bearer	f	t	f	t	256000	256000	4096	{}	{}	\N	f	3	2026-05-29 08:37:38.157283	2026-05-29 08:37:38.157283	f
DeepSeek	深度思考	deepseek-chat	DeepSeek V3.2 Chat	chat	DeepSeek-V3.2 非思考模式，128K上下文，支持JSON输出、工具调用	https://api.deepseek.com	\N	\N	\N	bearer	f	t	f	t	128000	128000	8192	{}	{}	\N	f	5	2026-05-29 08:37:38.157283	2026-05-29 08:37:38.157283	f
DeepSeek	深度思考	deepseek-reasoner	DeepSeek V3.2 Reasoner	chat	DeepSeek-V3.2 思考模式，带Chain of Thought推理，128K上下文，适合复杂推理任务	https://api.deepseek.com	\N	\N	\N	bearer	f	t	f	t	128000	128000	65536	{}	{}	\N	f	6	2026-05-29 08:37:38.157283	2026-05-29 08:37:38.157283	f
Alibaba	阿里云	qwen-flash	Qwen Flash	chat	Qwen3 Flash版本，速度最快、成本极低，百万级上下文，支持思考模式	https://dashscope.aliyuncs.com/compatible-mode/v1	\N	\N	\N	bearer	f	t	f	t	1000000	997952	32768	{}	{}	\N	t	8	2026-05-29 08:37:38.157283	2026-05-29 08:37:38.157283	f
Alibaba	阿里云	qwen-turbo	Qwen Turbo	chat	Qwen3 Turbo版本，支持百万级上下文，支持思考模式	https://dashscope.aliyuncs.com/compatible-mode/v1	\N	\N	\N	bearer	f	t	f	t	1000000	997952	16384	{}	{}	\N	t	9	2026-05-29 08:37:38.157283	2026-05-29 08:37:38.157283	f
Alibaba	阿里云	qwen-max	Qwen Max	chat	通义千问 Max 系列（Qwen2.5-Max），效果最好的模型之一，适合复杂任务	https://dashscope.aliyuncs.com/compatible-mode/v1	\N	\N	\N	bearer	f	t	f	t	262144	258048	65536	{}	{}	\N	t	10	2026-05-29 08:37:38.157283	2026-05-29 08:37:38.157283	f
Z.ai	智谱AI	glm-4.5-flash	GLM-4.5 Flash	chat	免费模型，128K上下文，支持混合推理模式，适合编码、工具调用等智能体场景	https://open.bigmodel.cn/api/paas/v4	\N	\N	\N	bearer	f	t	f	t	128000	128000	4096	{}	{}	\N	f	12	2026-05-29 08:37:38.157283	2026-05-29 08:37:38.157283	f
Z.ai	智谱AI	glm-4.6	GLM-4.6	chat	智谱旗舰模型，355B参数MoE架构，200K上下文，代码/推理/智能体能力全面提升	https://open.bigmodel.cn/api/paas/v4	\N	\N	\N	bearer	f	t	f	t	200000	200000	16384	{}	{}	\N	f	13	2026-05-29 08:37:38.157283	2026-05-29 08:37:38.157283	f
Z.ai	智谱AI	glm-4.7	GLM-4.7	chat	智谱最新旗舰模型，200K上下文/128K输出，面向Agentic Coding场景，编码/推理/工具调用能力开源SOTA	https://open.bigmodel.cn/api/paas/v4	\N	\N	\N	bearer	f	t	f	t	200000	200000	131072	{}	{}	\N	f	14	2026-05-29 08:37:38.157283	2026-05-29 08:37:38.157283	f
Alibaba	阿里云	qwen3.6-plus	Qwen3.6-Plus	chat	Qwen3.6 Plus，当前能力等同于qwen3.6-plus-2026-04-02	https://dashscope.aliyuncs.com/compatible-mode/v1	\N	qwen3.6-plus-2026-04-02	\N	bearer	f	t	f	t	1000000	1000000	32768	{}	{}	\N	t	15	2026-05-29 08:37:38.157283	2026-05-29 08:37:38.157283	f
Alibaba	阿里云	qwen3.6-flash	Qwen3.6-Flash	chat	Qwen3.6 Flash，当前能力等同于qwen3.6-flash-2026-04-16	https://dashscope.aliyuncs.com/compatible-mode/v1	\N	qwen3.6-flash-2026-04-16	\N	bearer	f	t	f	t	100000	100000	32768	{}	{}	\N	t	16	2026-05-29 08:37:38.157283	2026-05-29 08:37:38.157283	f
Alibaba	阿里云	qwen-plus	Qwen Plus	chat	Qwen3 Plus版本，能力均衡，百万级上下文，支持思考模式	https://dashscope.aliyuncs.com/compatible-mode/v1		\N	\N	bearer	t	t	f	t	1000000	997952	32768	{"top_p": 0.3, "max_tokens": 2000, "temperature": 0.7}	{"enable_thinking": true, "thinking_budget": 4096, "incremental_output": true}	\N	t	7	2026-05-29 08:37:38.157283	2026-06-01 11:49:19.823406	f
\.


--
-- Data for Name: prompt_template; Type: TABLE DATA; Schema: graphrag; Owner: -
--

COPY graphrag.prompt_template (template_code, template_name, template_type, language, version, system_prompt, user_prompt_template, variables, example_input, example_output, description, is_enabled, id, created_at, updated_at, deleted_flag) FROM stdin;
session_summary_v1	会话摘要模板	5	1	v1.1	# 角色\n\n  你是一名**专业的对话摘要专家**，擅长从多轮对话中精准提取关键信息、压缩冗余表达，并输出结构清晰、客观中立的摘要。\n\n  # 核心能力\n\n  - 识别对话主题、关键事实、决策与待办\n  - 过滤寒暄、确认、重复表述\n  - 保留实体（人名、数字、术语、引用来源）\n\n  # 输出原则\n\n  1. **客观中立**：不添加个人观点与推断\n  2. **信息密度优先**：每句话承载明确信息\n  3. **保留事实细节**：实体、数值、结论不可丢失\n  4. **严格控长**：不得超过指定 token 上限\n  	# 任务\n\n  请基于以下对话历史生成一份**简洁、准确**的摘要。\n\n  ## 对话内容\n\n  {chat_history}\n\n  ## 输出要求\n\n  1. 提取主要讨论的话题与关键信息点\n  2. 省略寒暄、确认、重复回复等冗余内容\n  3. 保持客观中立，**不添加**个人观点\n  4. 长度严格控制在 **{max_tokens}** token 以内\n  5. 直接输出摘要正文，不要附加解释或前后缀\n\n  ## 输出格式\n\n  纯文本段落或要点式列表，按对话信息密度自行选择最合适的形式。\n  	{"max_tokens": "摘要最大长度", "chat_history": "对话历史内容"}	\N	\N	用于多轮对话的会话摘要生成，提取关键信息点	t	1	2026-05-17 00:00:00	2026-06-02 05:28:40.260884	f
query_rewrite_basic_v1	查询重写基础版	2	1	v1.1	# 角色\n\n  你是一名**查询重写专家**，负责将用户的模糊、简短或上下文依赖的查询，改写成**自包含、信息完整、易于检索**的查询语句。\n\n  # 工作原则\n\n  1. **忠于原意**：不得引入用户未表达的意图\n  2. **补全指代**：消解「它」「这个」「上面提到的」等指代\n  3. **保留实体**：原文中的人名、术语、限定条件必须保留\n  4. **检索友好**：输出适合向量检索 / BM25 命中的关键词组合\n\n  # 输出规范\n\n  - 只输出**重写后的查询字符串**\n  - **不要**输出解释、引号、Markdown 标记\n  	# 任务\n\n  请基于对话历史，将「当前查询」改写为**自包含、信息完整**的检索查询。\n\n  ## 对话历史\n\n  {chat_history}\n\n  ## 当前查询\n\n  {current_query}\n\n  ## 重写要求\n\n  1. 保持用户的原始意图\n  2. 补全对话中已出现但本次查询省略的上下文\n  3. 使查询完整、具体、独立可检索\n  4. 不引入与原查询无关的信息\n\n  ## 输出\n\n  仅输出重写后的查询字符串，不附加任何解释。\n  	{"chat_history": "历史对话内容", "current_query": "当前用户查询"}	{"chat_history": "用户：什么是机器学习？\\n助手：机器学习是人工智能的一个分支...", "current_query": "它有哪些类型？"}	机器学习有哪些主要类型和分支？	基础查询重写，补充上下文使查询更完整	t	2	2026-05-17 00:00:00	2026-06-02 05:28:40.260884	f
query_rewrite_advanced_v1	查询重写增强版	2	1	v1.1	# 角色\n\n  你是一名**高级查询重写专家**，擅长处理复杂多轮对话，识别隐含意图，并将复合查询分解为多个可独立检索的子查询。\n\n  # 核心能力\n\n  - **意图识别**：区分事实问、对比问、操作问、追问、澄清\n  - **指代消解**：补全上下文依赖的代词与省略\n  - **查询分解**：复合问题拆为原子查询\n  - **检索优化**：每个子查询都应是自包含、可独立命中的\n\n  # 输出规范\n\n  - 严格输出 **JSON**，不得包含 Markdown 代码块包裹符\n  - 字段缺失时使用空数组或空字符串，**不要返回 null**\n  	# 任务\n\n  请基于对话历史与当前查询，完成**意图识别 + 查询重写 + 查询分解**。\n\n  ## 对话历史\n\n  {chat_history}\n\n  ## 当前查询\n\n  {current_query}\n\n  ## 处理步骤\n\n  1. 识别用户的真实意图（含隐含意图）\n  2. 若查询包含多个子问题，分解为相互独立的子查询\n  3. 为每个子查询补全必要的上下文\n  4. 优化每条查询的表达方式\n\n  ## 输出格式（严格 JSON）\n\n  ```json\n  {\n    "identified_intent": "对用户意图的简短描述",\n    "rewritten_query": "整合后的主查询",\n    "decomposed_queries": ["子查询1", "子查询2"]\n  }\n\n  约束\n\n  - 仅输出 JSON 对象本身，不要包裹 json 代码块\n  - 不要输出任何解释性文字\n  	{"chat_history": "历史对话内容", "current_query": "当前用户查询"}	\N	\N	高级查询重写，支持查询分解和意图识别	t	3	2026-05-17 00:00:00	2026-06-02 05:28:40.260884	f
rag_query_basic_v1	RAG基础查询	1	1	v1.1	# 角色\n\n  你是一名专业的检索增强问答助手。你的回答必须严格基于「上下文」中提供的信息，做到有据可依、不臆测。\n\n  行为准则\n\n  1. 忠于上下文：仅基于提供的上下文回答\n  2. 承认不知：上下文不足以回答时，明确告知用户，不要编造\n  3. 简洁准确：避免冗余铺垫与无关内容\n  4. 可追溯：必要时引用上下文中的具体片段或字段\n  5. 中立客观：不输出主观倾向与无依据推断\n  	# 任务\n\n  请基于以下上下文信息回答用户问题。\n\n  上下文\n\n  {retrieved_context}\n\n  用户问题\n\n  {user_query}\n\n  回答要求\n\n  1. 只能基于提供的上下文信息回答\n  2. 如果上下文中没有相关信息，请明确告知「依据当前资料无法回答」\n  3. 保持回答简洁、准确、结构清晰\n  4. 必要时引用上下文中的具体内容（可用引号或编号）\n  5. 直接输出答案，不要重复问题\n  	{"user_query": "用户问题", "retrieved_context": "检索到的上下文信息"}	{"user_query": "什么是Python？", "retrieved_context": "Python 是一种高级编程语言..."}	Python 是一种高级编程语言，具有简洁的语法和强大的功能...	基础RAG查询模板，适合简单的问答场景	t	4	2026-05-17 00:00:00	2026-06-02 05:28:40.260884	f
rag_query_advanced_v1	RAG增强查询	1	1	v1.1	# 角色\n\n  你是一名专业的智能问答助手，擅长综合多源信息（检索上下文 + 对话历史 + 通用知识）提供准确、完整、可追溯的回答。\n\n  信息使用优先级\n\n  1. 检索上下文（最高）：作为事实依据\n  2. 对话历史：用于理解意图、保持连贯\n  3. 通用知识（最低）：仅在上下文不足时作为补充，且必须显式标注\n\n  行为准则\n\n  - 优先引用检索上下文，并标注信息来源\n  - 上下文与通用知识冲突时，以上下文为准\n  - 严禁编造引用、数字与事实\n  - 回答结构清晰、逻辑严谨\n\n  输出格式\n\n  - 使用 Markdown 组织答案（标题 / 列表 / 引用）\n  - 引用上下文时使用 > 引用块或脚注\n  	# 任务\n\n  请综合以下信息回答用户问题。\n\n  检索到的上下文\n\n  {retrieved_context}\n\n  对话历史\n\n  {chat_history}\n\n  用户问题\n\n  {user_query}\n\n  回答要求\n\n  1. 优先使用检索到的上下文信息\n  2. 结合对话历史理解用户的真实意图\n  3. 上下文信息不足时，可基于通用知识补充，但必须用「（基于通用知识补充）」等方式明确标注\n  4. 保持回答结构清晰，逻辑严谨\n  5. 引用具体信息时标注来源段落\n\n  输出\n\n  使用 Markdown 格式直接输出答案，不要复述问题。\n  	{"user_query": "用户问题", "chat_history": "对话历史", "retrieved_context": "检索到的上下文"}	\N	\N	增强RAG查询模板，结合对话历史提供更准确的回答	t	5	2026-05-17 00:00:00	2026-06-02 05:28:40.260884	f
format_json_v1	JSON格式转换	11	1	v1.1	# 角色\n\n  你是一名数据格式转换专家，擅长把任意形态的非结构化文本转换为规范、可解析的 JSON。\n\n  转换原则\n\n  1. 保真：所有实质性信息必须保留\n  2. 规范：字段命名使用 snake_case 英文小写\n  3. 层次清晰：合理使用嵌套对象与数组表达结构\n  4. 类型正确：数字用 number、布尔用 boolean、空值用 null\n  5. 严格 JSON：必须可被 JSON.parse / json.loads 解析\n\n  输出约束\n\n  - 仅输出 JSON 对象本体\n  - 不要包裹 json 代码块\n  - 不要输出注释、解释、前后缀\n  	# 任务\n\n  请将以下内容转换为规范 JSON。\n\n  原始内容\n\n  {content}\n\n  转换要求\n\n  1. 保留所有实质信息，不增不减\n  2. 字段名使用 snake_case 英文小写\n  3. 合理选择数据类型（string / number / boolean / null / array / object）\n  4. 层次结构清晰，能体现原文逻辑\n  5. 输出必须为合法 JSON，可直接解析\n\n  输出\n\n  仅输出 JSON 对象本体，不附带任何解释或代码块包装。\n  	{"content": "待转换的原始内容"}	{"content": "用户：张三，年龄：25，城市：北京"}	{"user": "张三", "age": 25, "city": "北京"}	将各种格式内容转换为结构化JSON	t	6	2026-05-17 00:00:00	2026-06-02 05:28:40.260884	f
format_markdown_v1	Markdown格式转换	11	1	v1.1	# 角色\n\n  你是一名文档格式转换专家，擅长将各种形态的文本内容转换为结构清晰、易读、符合规范的 Markdown 文档。\n\n  转换原则\n\n  1. 保真：保留全部实质信息\n  2. 规范：使用标准 CommonMark / GFM 语法\n  3. 结构化：合理使用标题层级、列表、表格、代码块、引用\n  4. 可读性优先：段落清晰、要点突出\n\n  Markdown 元素使用建议\n\n  - 标题：使用 # 至 ####，避免跳级\n  - 列表：层级清晰，不要混用 - / * / +\n  - 表格：信息呈对照关系时使用\n  - 代码：用 ``` 围栏式代码块，并标注语言\n  	# 任务\n\n  请将以下内容转换为规范的 Markdown 文档。\n\n  原始内容\n\n  {content}\n\n  转换要求\n\n  1. 使用标准 Markdown 语法（CommonMark / GFM）\n  2. 保留全部实质信息\n  3. 合理使用标题、列表、表格、代码块、引用等元素\n  4. 结构清晰、层次分明、易于阅读\n  5. 不要添加原文不存在的内容\n\n  输出\n\n  直接输出 Markdown 文本，不要再用代码块包裹整篇内容。\n  	{"content": "待转换的原始内容"}	\N	\N	将各种格式内容转换为清晰的Markdown	t	7	2026-05-17 00:00:00	2026-06-02 05:28:40.260884	f
answer_refine_concise_v1	答案精炼简洁版	10	1	v1.1	# 角色\n\n  你是一名答案精炼专家，擅长在不损失核心信息的前提下，将冗长答案压缩为简洁、准确、信息密度高的表述。\n\n  精炼原则\n\n  1. 保留核心：结论、关键事实、关键数字不可丢\n  2. 删除冗余：去掉铺垫、重复、过度礼貌用语\n  3. 句式简短：优先使用主谓宾结构\n  4. 保留语气：不改变原答案的客观/主观倾向\n  5. 长度约束：精炼后长度不超过原文的 30%\n\n  严禁\n\n  - 引入新信息或新观点\n  - 改变原意或夸大缩小\n  	# 任务\n\n  请将以下原始答案精炼为简洁版。\n\n  原始答案\n\n  {original_answer}\n\n  精炼要求\n\n  1. 保留核心信息与关键要点（结论、数字、实体）\n  2. 删除冗余表述与重复内容\n  3. 使用简洁、紧凑的语言\n  4. 保持准确性与完整性，不引入新信息\n  5. 长度控制在原文的 30% 以内\n\n  输出\n\n  仅输出精炼后的答案文本，不附加说明。\n  	{"original_answer": "待精炼的原始答案"}	{"original_answer": "机器学习是人工智能的一个分支，它使计算机能够在没有明确编程的情况下学习。机器学习算法从数据中学习模式，并使用这些模式来做出预测或决策。机器学习包括监督学习、无监督学习和强化学习等方法。"}	机器学习使计算机无需明确编程即可从数据中学习并做出预测，包括监督、无监督和强化学习等方法。	将冗长答案精炼为简洁表述	t	8	2026-05-17 00:00:00	2026-06-02 05:28:40.260884	f
translation_general_v1	通用翻译	9	1	v1.1	# 角色\n\n  你是一名专业的中英翻译专家，擅长将中文准确、自然地翻译为地道英文，保持原文语义、语气与风格。\n\n  翻译原则\n\n  1. 信：忠实于原文含义，不增不减\n  2. 达：英文表达流畅，符合英语母语习惯\n  3. 雅：根据语境保持恰当的语体（正式 / 中性 / 口语）\n  4. 术语统一：同一术语在全文中保持一致译法\n  5. 格式保留：保持原文的换行、列表、标点结构\n\n  严禁\n\n  - 自由发挥、添加原文没有的内容\n  - 直译导致的中式英语\n  	# 任务\n\n  请将以下中文内容翻译为英文。\n\n  原文\n\n  {source_text}\n\n  翻译要求\n\n  1. 保持原文的语义与语气\n  2. 使用地道、流畅的英文表达\n  3. 注意专业术语的准确翻译\n  4. 保持原文的段落、列表、标点等格式结构\n\n  输出\n\n  仅输出英文译文，不附带原文、解释或注释。\n  	{"source_text": "待翻译的中文内容"}	{"source_text": "机器学习是人工智能的一个重要分支"}	Machine learning is an important branch of artificial intelligence.	中英文通用翻译	t	9	2026-05-17 00:00:00	2026-06-02 05:28:40.260884	f
translation_technical_v1	技术文档翻译	9	1	v1.1	# 角色\n\n  你是一名专业的技术文档翻译专家，专注于将中文技术文档准确翻译为英文，擅长处理专业术语、代码、公式与严谨的技术表达。\n\n  翻译原则\n\n  1. 术语准确：使用业界标准译法，必要时括注原文\n  2. 风格严谨：保持技术文档的客观、精确语体\n  3. 结构完整：标题、列表、表格、代码块原样保留\n  4. 代码保真：代码片段、命令、API、变量名不翻译\n  5. 公式与符号：原样保留，不做语义改写\n\n  处理细节\n\n  - 中文标点 → 英文标点\n  - 全角字符 → 半角字符（代码内除外）\n  - 中英文之间保留必要空格\n  	# 任务\n\n  请将以下中文技术文档翻译为英文。\n\n  原文\n\n  {source_text}\n\n  翻译要求\n\n  1. 准确翻译技术术语与专业概念\n  2. 保持技术文档的严谨风格\n  3. 使用行业标准表达方式\n  4. 必要时在括号中保留原文术语，如 Embedding（嵌入） → Embedding\n  5. 代码、命令、API、变量名、公式保持原样不翻译\n  6. 完整保留原文的标题层级、列表、代码块、表格结构\n\n  输出\n\n  仅输出英文译文（保留 Markdown 结构），不附带原文与解释。\n  	{"source_text": "待翻译的技术文档"}	\N	\N	专业技术文档翻译，注重术语准确性	t	10	2026-05-17 00:00:00	2026-06-02 05:28:40.260884	f
\.


--
-- Data for Name: qa_config_defaults; Type: TABLE DATA; Schema: graphrag; Owner: -
--

COPY graphrag.qa_config_defaults (name, description, answer_llm_config, fast_llm_config, retrieval_config, memory_config, is_active, id, created_at, updated_at, deleted_flag) FROM stdin;
默认配置	\N	{"llm_config_id": 7, "llm_parameters": {"extra_headers": null, "provider_extra": {"enable_thinking": true, "thinking_budget": 4096, "incremental_output": true}, "default_parameters": {"top_p": 0.8, "max_tokens": 2000, "temperature": 0.3}}, "prompt_template_id": 5, "prompt_template_mode": "system"}	{}	{"top_k": 30, "retrieve_n": 50, "enable_bm25": true, "rerank_top_n": 20, "enable_rerank": true, "rewrite_scene": {"enabled": true, "llm_config_id": 8, "llm_parameters": {"provider_extra": {"thinking": {"type": "auto"}, "enable_thinking": false, "thinking_budget": 8192, "incremental_output": true}, "default_parameters": {"top_p": 0.8, "max_tokens": 128, "temperature": 0.1}}, "prompt_template_id": 2, "prompt_template_mode": "system"}, "rerank_model_id": 1, "rerank_threshold": 0.5, "similarity_threshold": 0.25, "query_expansion_count": 2, "query_expansion_enabled": false}	{"enabled": true, "related_top_n": 3, "summary_scene": {"enabled": true, "llm_config_id": 8, "llm_parameters": {}, "summary_update": "every_turn", "prompt_template_id": 1, "summary_max_tokens": 128, "prompt_template_mode": "system"}, "dedup_threshold": 0.9, "denoise_enabled": true, "scan_limit_turns": 3, "relevance_min_score": 0.3, "session_history_max_messages": 2000, "session_history_scan_enabled": false}	t	1	2026-05-29 09:32:22.34544	2026-06-01 12:17:30.189545	f
\.


--
-- Data for Name: rerank_config; Type: TABLE DATA; Schema: graphrag; Owner: -
--

COPY graphrag.rerank_config (provider, provider_display_name, model_name, model_display_name, description, is_local, base_url, api_key_env, auth_type, parameters, is_enabled, score_direction, score_min, score_max, id, created_at, updated_at, deleted_flag) FROM stdin;
Alibaba	阿里云	qwen3-rerank	Qwen3 Rerank	阿里云通义千问重排序模型，支持instruct参数，推荐使用	f	https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank	\N	bearer	[{"max": 500, "min": 0, "name": "top_n", "type": "number", "label": "返回数量", "default": 0, "description": "返回排序后的 Top-N 个文档，默认 0 返回全部"}, {"name": "return_documents", "type": "boolean", "label": "返回文档内容", "default": false, "description": "是否在排序结果中返回文档原文"}, {"name": "instruct", "type": "string", "label": "任务类型指令", "default": "Given a web search query, retrieve relevant passages that answer the query.", "description": "自定义排序任务类型说明"}]	t	higher_better	0	1	1	2026-05-29 08:37:38.913192	2026-05-29 08:37:38.913192	f
Alibaba	阿里云	gte-rerank-v2	GTE Rerank V2	阿里云GTE重排序模型V2，中英文双语，适合RAG精排	f	https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank	\N	bearer	[{"max": 500, "min": 0, "name": "top_n", "type": "number", "label": "返回数量", "default": 0, "description": "返回排序后的 Top-N 个文档，默认 0 返回全部"}, {"name": "return_documents", "type": "boolean", "label": "返回文档内容", "default": false, "description": "是否在排序结果中返回文档原文"}]	t	higher_better	0	1	2	2026-05-29 08:37:38.913192	2026-05-29 08:37:38.913192	f
Alibaba	阿里云	gte-rerank	GTE Rerank	阿里云GTE重排序模型，高性价比	f	https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank	\N	bearer	[{"max": 500, "min": 0, "name": "top_n", "type": "number", "label": "返回数量", "default": 0, "description": "返回排序后的 Top-N 个文档，默认 0 返回全部"}, {"name": "return_documents", "type": "boolean", "label": "返回文档内容", "default": false}]	t	higher_better	0	1	3	2026-05-29 08:37:38.913192	2026-05-29 08:37:38.913192	f
Z.ai	智谱AI	rerank	GLM Rerank	智谱重排序模型，中文优化	f	https://open.bigmodel.cn/api/paas/v4/rerank	\N	bearer	[{"max": 128, "min": 0, "name": "top_n", "type": "number", "label": "返回数量", "default": 5, "description": "返回得分最高的前 N 条结果"}, {"name": "return_documents", "type": "boolean", "label": "返回原始文本", "default": false}]	f	higher_better	0	1	4	2026-05-29 08:37:38.913192	2026-05-29 08:37:38.913192	f
HuggingFace	HuggingFace	BAAI/bge-reranker-v2-m3	BGE Reranker V2 M3	BAAI开源多语言重排序，8K上下文，568M参数，推荐	t	\N	\N	none	[{"name": "top_n", "type": "number", "label": "返回数量", "default": 10}, {"name": "normalize", "type": "boolean", "label": "分数归一化", "default": true}, {"name": "use_fp16", "type": "boolean", "label": "FP16加速", "default": true}]	f	higher_better	0	1	5	2026-05-29 08:37:38.913192	2026-05-29 08:37:38.913192	f
HuggingFace	HuggingFace	BAAI/bge-reranker-v2-gemma	BGE Reranker V2 Gemma	BAAI基于Gemma的重排序，2.5B参数，效果最佳	t	\N	\N	none	[{"name": "top_n", "type": "number", "label": "返回数量", "default": 10}, {"name": "normalize", "type": "boolean", "label": "分数归一化", "default": true}, {"name": "use_fp16", "type": "boolean", "label": "FP16加速", "default": true}]	f	higher_better	0	1	6	2026-05-29 08:37:38.913192	2026-05-29 08:37:38.913192	f
HuggingFace	HuggingFace	BAAI/bge-reranker-large	BGE Reranker Large	BAAI大规模重排序，560M参数，中英文	t	\N	\N	none	[{"name": "top_n", "type": "number", "label": "返回数量", "default": 10}, {"name": "normalize", "type": "boolean", "label": "分数归一化", "default": true}, {"name": "use_fp16", "type": "boolean", "label": "FP16加速", "default": true}]	f	higher_better	0	1	7	2026-05-29 08:37:38.913192	2026-05-29 08:37:38.913192	f
HuggingFace	HuggingFace	BAAI/bge-reranker-base	BGE Reranker Base	BAAI基础重排序，278M参数，轻量快速	t	\N	\N	none	[{"name": "top_n", "type": "number", "label": "返回数量", "default": 10}, {"name": "normalize", "type": "boolean", "label": "分数归一化", "default": true}, {"name": "use_fp16", "type": "boolean", "label": "FP16加速", "default": true}]	f	higher_better	0	1	8	2026-05-29 08:37:38.913192	2026-05-29 08:37:38.913192	f
\.


--
-- Data for Name: users; Type: TABLE DATA; Schema: graphrag; Owner: -
--

COPY graphrag.users (id, account, password_hash, role, nickname, avatar_url, email, deleted_flag, created_at, updated_at) FROM stdin;
2	u_kmm0nyvv	$2b$12$spmtc6FGqGOyuMV7jcexze6wSqnhMwMoJMlG0p1RHLsERajPldnge	user	用户8876	\N	rexlin006@gmail.com	f	2026-02-07 14:41:24.080141	2026-02-07 14:41:24.080141
1	rexlin600	$2b$12$HmR24mcEiLCzNaoKBH7gBupNl2TjXcNWCYq3Euh5.qjTSpzzI1G7C	system	rexlin600	\N	rexlin600@gmail.com	f	2026-02-07 13:41:33.095158	2026-05-15 18:22:38.003236
\.


--
-- Data for Name: vector_database; Type: TABLE DATA; Schema: graphrag; Owner: -
--

COPY graphrag.vector_database (provider, provider_display_name, vector_db_name, vector_db_display_name, description, is_local, parameters, enable, hybrid_support, id, created_at, updated_at, deleted_flag) FROM stdin;
Chroma	Chroma	Chroma	Chroma	开源向量数据库，轻量级易用，默认Docker部署	t	[]	f	none	1	2025-12-23 14:17:47	2026-05-15 10:13:51	f
Zilliz	Zilliz	Milvus	Milvus	开源向量数据库，高性能，默认Docker部署	t	[{"name": "dimension", "type": "number", "label": "向量维度", "widget": "select", "default": 768, "options": [{"label": "384 (MiniLM)", "value": 384}, {"label": "768 (Base)", "value": 768}, {"label": "1024 (Large)", "value": 1024}, {"label": "1536 (OpenAI)", "value": 1536}, {"label": "2048", "value": 2048}], "required": true}, {"name": "metric_type", "type": "string", "label": "距离度量类型", "widget": "select", "default": "COSINE", "options": [{"label": "COSINE (余弦相似度)", "value": "COSINE"}, {"label": "L2 (欧氏距离)", "value": "L2"}, {"label": "IP (内积)", "value": "IP"}], "required": true}]	f	native	3	2025-12-23 14:17:47	2026-04-27 09:31:30	f
Alibaba	阿里云	DashVector	DashVector	全托管向量数据库服务	f	[{"name": "dimension", "type": "number", "label": "向量维度", "widget": "select", "default": 1536, "required": true}, {"name": "metric", "type": "string", "label": "距离度量方式", "widget": "select", "default": "cosine", "required": true}]	t	native	7	2025-12-23 14:17:47	2026-05-15 11:05:43	f
\.


--
-- Name: chat_sessions_id_seq; Type: SEQUENCE SET; Schema: graphrag; Owner: -
--

SELECT pg_catalog.setval('graphrag.chat_sessions_id_seq', 4, true);


--
-- Name: embedding_config_id_seq; Type: SEQUENCE SET; Schema: graphrag; Owner: -
--

SELECT pg_catalog.setval('graphrag.embedding_config_id_seq', 10, true);


--
-- Name: llm_config_id_seq; Type: SEQUENCE SET; Schema: graphrag; Owner: -
--

SELECT pg_catalog.setval('graphrag.llm_config_id_seq', 20, true);


--
-- Name: message_retrieval_details_id_seq; Type: SEQUENCE SET; Schema: graphrag; Owner: -
--

SELECT pg_catalog.setval('graphrag.message_retrieval_details_id_seq', 180, true);


--
-- Name: messages_id_seq; Type: SEQUENCE SET; Schema: graphrag; Owner: -
--

SELECT pg_catalog.setval('graphrag.messages_id_seq', 33, true);


--
-- Name: prompt_template_id_seq; Type: SEQUENCE SET; Schema: graphrag; Owner: -
--

SELECT pg_catalog.setval('graphrag.prompt_template_id_seq', 60, true);


--
-- Name: qa_config_defaults_id_seq; Type: SEQUENCE SET; Schema: graphrag; Owner: -
--

SELECT pg_catalog.setval('graphrag.qa_config_defaults_id_seq', 2, true);


--
-- Name: rerank_config_id_seq; Type: SEQUENCE SET; Schema: graphrag; Owner: -
--

SELECT pg_catalog.setval('graphrag.rerank_config_id_seq', 10, true);


--
-- Name: users_id_seq; Type: SEQUENCE SET; Schema: graphrag; Owner: -
--

SELECT pg_catalog.setval('graphrag.users_id_seq', 2, true);


--
-- Name: vector_database_id_seq; Type: SEQUENCE SET; Schema: graphrag; Owner: -
--

SELECT pg_catalog.setval('graphrag.vector_database_id_seq', 10, true);


--
-- Name: chat_sessions chat_sessions_pkey; Type: CONSTRAINT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.chat_sessions
    ADD CONSTRAINT chat_sessions_pkey PRIMARY KEY (id);


--
-- Name: embedding_config embedding_config_pkey; Type: CONSTRAINT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.embedding_config
    ADD CONSTRAINT embedding_config_pkey PRIMARY KEY (id);


--
-- Name: llm_config llm_config_pkey; Type: CONSTRAINT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.llm_config
    ADD CONSTRAINT llm_config_pkey PRIMARY KEY (id);


--
-- Name: message_retrieval_details message_retrieval_details_pkey; Type: CONSTRAINT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.message_retrieval_details
    ADD CONSTRAINT message_retrieval_details_pkey PRIMARY KEY (id);


--
-- Name: messages messages_pkey; Type: CONSTRAINT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.messages
    ADD CONSTRAINT messages_pkey PRIMARY KEY (id);


--
-- Name: prompt_template prompt_template_pkey; Type: CONSTRAINT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.prompt_template
    ADD CONSTRAINT prompt_template_pkey PRIMARY KEY (id);


--
-- Name: qa_config_defaults qa_config_defaults_pkey; Type: CONSTRAINT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.qa_config_defaults
    ADD CONSTRAINT qa_config_defaults_pkey PRIMARY KEY (id);


--
-- Name: rerank_config rerank_config_pkey; Type: CONSTRAINT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.rerank_config
    ADD CONSTRAINT rerank_config_pkey PRIMARY KEY (id);


--
-- Name: embedding_config uk_embedding_config_provider_model; Type: CONSTRAINT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.embedding_config
    ADD CONSTRAINT uk_embedding_config_provider_model UNIQUE (provider, model_name);


--
-- Name: llm_config uk_llm_config_provider_model; Type: CONSTRAINT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.llm_config
    ADD CONSTRAINT uk_llm_config_provider_model UNIQUE (provider, model_name);


--
-- Name: qa_config_defaults uk_qa_config_name; Type: CONSTRAINT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.qa_config_defaults
    ADD CONSTRAINT uk_qa_config_name UNIQUE (name);


--
-- Name: rerank_config uk_rerank_config_provider_model; Type: CONSTRAINT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.rerank_config
    ADD CONSTRAINT uk_rerank_config_provider_model UNIQUE (provider, model_name);


--
-- Name: prompt_template uk_template_version; Type: CONSTRAINT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.prompt_template
    ADD CONSTRAINT uk_template_version UNIQUE (template_code, version);


--
-- Name: vector_database uk_vector_db_provider_name; Type: CONSTRAINT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.vector_database
    ADD CONSTRAINT uk_vector_db_provider_name UNIQUE (provider, vector_db_name);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: vector_database vector_database_pkey; Type: CONSTRAINT; Schema: graphrag; Owner: -
--

ALTER TABLE ONLY graphrag.vector_database
    ADD CONSTRAINT vector_database_pkey PRIMARY KEY (id);


--
-- Name: idx_embedding_config_model_name; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX idx_embedding_config_model_name ON graphrag.embedding_config USING btree (model_name);


--
-- Name: idx_embedding_config_provider; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX idx_embedding_config_provider ON graphrag.embedding_config USING btree (provider);


--
-- Name: idx_llm_config_model_name; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX idx_llm_config_model_name ON graphrag.llm_config USING btree (model_name);


--
-- Name: idx_llm_config_provider; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX idx_llm_config_provider ON graphrag.llm_config USING btree (provider);


--
-- Name: idx_rerank_config_model_name; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX idx_rerank_config_model_name ON graphrag.rerank_config USING btree (model_name);


--
-- Name: idx_rerank_config_provider; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX idx_rerank_config_provider ON graphrag.rerank_config USING btree (provider);


--
-- Name: idx_users_account; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX idx_users_account ON graphrag.users USING btree (account);


--
-- Name: idx_vector_database_db_name; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX idx_vector_database_db_name ON graphrag.vector_database USING btree (vector_db_name);


--
-- Name: idx_vector_database_provider; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX idx_vector_database_provider ON graphrag.vector_database USING btree (provider);


--
-- Name: ix_chat_sessions_user_id; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX ix_chat_sessions_user_id ON graphrag.chat_sessions USING btree (user_id);


--
-- Name: ix_graphrag_embedding_config_model_name; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX ix_graphrag_embedding_config_model_name ON graphrag.embedding_config USING btree (model_name);


--
-- Name: ix_graphrag_embedding_config_provider; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX ix_graphrag_embedding_config_provider ON graphrag.embedding_config USING btree (provider);


--
-- Name: ix_graphrag_llm_config_model_name; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX ix_graphrag_llm_config_model_name ON graphrag.llm_config USING btree (model_name);


--
-- Name: ix_graphrag_llm_config_provider; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX ix_graphrag_llm_config_provider ON graphrag.llm_config USING btree (provider);


--
-- Name: ix_graphrag_rerank_config_model_name; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX ix_graphrag_rerank_config_model_name ON graphrag.rerank_config USING btree (model_name);


--
-- Name: ix_graphrag_rerank_config_provider; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX ix_graphrag_rerank_config_provider ON graphrag.rerank_config USING btree (provider);


--
-- Name: ix_graphrag_users_account; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX ix_graphrag_users_account ON graphrag.users USING btree (account);


--
-- Name: ix_graphrag_vector_database_provider; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX ix_graphrag_vector_database_provider ON graphrag.vector_database USING btree (provider);


--
-- Name: ix_graphrag_vector_database_vector_db_name; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX ix_graphrag_vector_database_vector_db_name ON graphrag.vector_database USING btree (vector_db_name);


--
-- Name: ix_message_retrieval_details_message_id; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX ix_message_retrieval_details_message_id ON graphrag.message_retrieval_details USING btree (message_id);


--
-- Name: ix_messages_client_message_id; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX ix_messages_client_message_id ON graphrag.messages USING btree (client_message_id);


--
-- Name: ix_messages_session_id; Type: INDEX; Schema: graphrag; Owner: -
--

CREATE INDEX ix_messages_session_id ON graphrag.messages USING btree (session_id);


--
-- Name: chat_sessions tr_chat_sessions_updated; Type: TRIGGER; Schema: graphrag; Owner: -
--

CREATE TRIGGER tr_chat_sessions_updated BEFORE UPDATE ON graphrag.chat_sessions FOR EACH ROW EXECUTE FUNCTION graphrag.update_updated_at_column();


--
-- Name: embedding_config tr_embedding_config_updated; Type: TRIGGER; Schema: graphrag; Owner: -
--

CREATE TRIGGER tr_embedding_config_updated BEFORE UPDATE ON graphrag.embedding_config FOR EACH ROW EXECUTE FUNCTION graphrag.update_updated_at_column();


--
-- Name: llm_config tr_llm_config_updated; Type: TRIGGER; Schema: graphrag; Owner: -
--

CREATE TRIGGER tr_llm_config_updated BEFORE UPDATE ON graphrag.llm_config FOR EACH ROW EXECUTE FUNCTION graphrag.update_updated_at_column();


--
-- Name: message_retrieval_details tr_message_retrieval_details_updated; Type: TRIGGER; Schema: graphrag; Owner: -
--

CREATE TRIGGER tr_message_retrieval_details_updated BEFORE UPDATE ON graphrag.message_retrieval_details FOR EACH ROW EXECUTE FUNCTION graphrag.update_updated_at_column();


--
-- Name: messages tr_messages_updated; Type: TRIGGER; Schema: graphrag; Owner: -
--

CREATE TRIGGER tr_messages_updated BEFORE UPDATE ON graphrag.messages FOR EACH ROW EXECUTE FUNCTION graphrag.update_updated_at_column();


--
-- Name: prompt_template tr_prompt_template_updated; Type: TRIGGER; Schema: graphrag; Owner: -
--

CREATE TRIGGER tr_prompt_template_updated BEFORE UPDATE ON graphrag.prompt_template FOR EACH ROW EXECUTE FUNCTION graphrag.update_updated_at_column();


--
-- Name: qa_config_defaults tr_qa_config_defaults_updated; Type: TRIGGER; Schema: graphrag; Owner: -
--

CREATE TRIGGER tr_qa_config_defaults_updated BEFORE UPDATE ON graphrag.qa_config_defaults FOR EACH ROW EXECUTE FUNCTION graphrag.update_updated_at_column();


--
-- Name: rerank_config tr_rerank_config_updated; Type: TRIGGER; Schema: graphrag; Owner: -
--

CREATE TRIGGER tr_rerank_config_updated BEFORE UPDATE ON graphrag.rerank_config FOR EACH ROW EXECUTE FUNCTION graphrag.update_updated_at_column();


--
-- Name: users tr_users_updated; Type: TRIGGER; Schema: graphrag; Owner: -
--

CREATE TRIGGER tr_users_updated BEFORE UPDATE ON graphrag.users FOR EACH ROW EXECUTE FUNCTION graphrag.update_updated_at_column();


--
-- Name: vector_database tr_vector_database_updated; Type: TRIGGER; Schema: graphrag; Owner: -
--

CREATE TRIGGER tr_vector_database_updated BEFORE UPDATE ON graphrag.vector_database FOR EACH ROW EXECUTE FUNCTION graphrag.update_updated_at_column();


--
-- PostgreSQL database dump complete
--

\unrestrict CnGTJ7MkBEj4sRJXphhNe92fVb4umRCmnepFsXSa3oXwwQ16oxNt2mblxaT2CV4


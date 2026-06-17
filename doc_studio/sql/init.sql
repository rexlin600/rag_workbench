--
-- PostgreSQL database dump
--

\restrict 9lcMw4pB69VvfQvxt0kPcfjTylAkjVfabxrSaxv9XhgANZyFXwG7N5fwTgzmqgj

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

DROP INDEX IF EXISTS platform.uk_users_account;
DROP INDEX IF EXISTS platform.idx_collection_metadata_vector_db_name;
DROP INDEX IF EXISTS platform.idx_collection_metadata_provider;
DROP INDEX IF EXISTS platform.idx_collection_metadata_collection_name;
DROP INDEX IF EXISTS platform.idx_batch_embed_tasks_status;
ALTER TABLE IF EXISTS ONLY platform.vector_database DROP CONSTRAINT IF EXISTS vector_database_pkey;
ALTER TABLE IF EXISTS ONLY platform.users DROP CONSTRAINT IF EXISTS users_pkey;
ALTER TABLE IF EXISTS ONLY platform.batch_embed_tasks DROP CONSTRAINT IF EXISTS uq_batch_embed_tasks_task_id;
ALTER TABLE IF EXISTS ONLY platform.collection_metadata DROP CONSTRAINT IF EXISTS uk_provider_vector_db_collection;
ALTER TABLE IF EXISTS ONLY platform.vector_database DROP CONSTRAINT IF EXISTS uk_provider_db;
ALTER TABLE IF EXISTS ONLY platform.llm_config DROP CONSTRAINT IF EXISTS uk_llm_config_provider_model;
ALTER TABLE IF EXISTS ONLY platform.embedding_models DROP CONSTRAINT IF EXISTS uk_embedding_provider_model;
ALTER TABLE IF EXISTS ONLY platform.llm_config DROP CONSTRAINT IF EXISTS llm_config_pkey;
ALTER TABLE IF EXISTS ONLY platform.embedding_models DROP CONSTRAINT IF EXISTS embedding_models_pkey;
ALTER TABLE IF EXISTS ONLY platform.document_loaders DROP CONSTRAINT IF EXISTS document_loaders_pkey;
ALTER TABLE IF EXISTS ONLY platform.collection_metadata DROP CONSTRAINT IF EXISTS collection_metadata_pkey;
ALTER TABLE IF EXISTS ONLY platform.chunking_strategies DROP CONSTRAINT IF EXISTS chunking_strategies_strategy_code_key;
ALTER TABLE IF EXISTS ONLY platform.chunking_strategies DROP CONSTRAINT IF EXISTS chunking_strategies_pkey;
ALTER TABLE IF EXISTS ONLY platform.batch_embed_tasks DROP CONSTRAINT IF EXISTS batch_embed_tasks_pkey;
ALTER TABLE IF EXISTS platform.llm_config ALTER COLUMN id DROP DEFAULT;
ALTER TABLE IF EXISTS platform.batch_embed_tasks ALTER COLUMN id DROP DEFAULT;
DROP TABLE IF EXISTS platform.vector_database;
DROP TABLE IF EXISTS platform.users;
DROP SEQUENCE IF EXISTS platform.llm_config_id_seq;
DROP TABLE IF EXISTS platform.llm_config;
DROP TABLE IF EXISTS platform.embedding_models;
DROP TABLE IF EXISTS platform.document_loaders;
DROP TABLE IF EXISTS platform.collection_metadata;
DROP TABLE IF EXISTS platform.chunking_strategies;
DROP SEQUENCE IF EXISTS platform.batch_embed_tasks_id_seq;
DROP TABLE IF EXISTS platform.batch_embed_tasks;
DROP FUNCTION IF EXISTS platform.update_updated_at_column();
DROP SCHEMA IF EXISTS platform;
--
-- Name: platform; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA platform;


--
-- Name: update_updated_at_column(); Type: FUNCTION; Schema: platform; Owner: -
--

CREATE FUNCTION platform.update_updated_at_column() RETURNS trigger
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
-- Name: batch_embed_tasks; Type: TABLE; Schema: platform; Owner: -
--

CREATE TABLE platform.batch_embed_tasks (
    id bigint NOT NULL,
    task_id character varying(256) NOT NULL,
    status character varying(32) NOT NULL,
    provider character varying(64),
    model_name character varying(128),
    dimension integer,
    doc_name character varying(512),
    doc_id character varying(256),
    n_texts integer,
    submitted_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    completed_at timestamp without time zone,
    output_file character varying(1024),
    duration_seconds integer,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: batch_embed_tasks_id_seq; Type: SEQUENCE; Schema: platform; Owner: -
--

CREATE SEQUENCE platform.batch_embed_tasks_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: batch_embed_tasks_id_seq; Type: SEQUENCE OWNED BY; Schema: platform; Owner: -
--

ALTER SEQUENCE platform.batch_embed_tasks_id_seq OWNED BY platform.batch_embed_tasks.id;


--
-- Name: chunking_strategies; Type: TABLE; Schema: platform; Owner: -
--

CREATE TABLE platform.chunking_strategies (
    id integer NOT NULL,
    strategy_code character varying(64) NOT NULL,
    category character varying(32),
    display_name character varying(128) NOT NULL,
    icon character varying(16),
    class_path character varying(256),
    description text,
    use_cases jsonb DEFAULT '[]'::jsonb NOT NULL,
    parameters jsonb DEFAULT '[]'::jsonb NOT NULL,
    is_enable boolean DEFAULT true NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean DEFAULT false NOT NULL
);


--
-- Name: TABLE chunking_strategies; Type: COMMENT; Schema: platform; Owner: -
--

COMMENT ON TABLE platform.chunking_strategies IS '切块策略配置表';


--
-- Name: COLUMN chunking_strategies.deleted_flag; Type: COMMENT; Schema: platform; Owner: -
--

COMMENT ON COLUMN platform.chunking_strategies.deleted_flag IS '删除标记：false-活跃，true-已删除';


--
-- Name: chunking_strategies_id_seq; Type: SEQUENCE; Schema: platform; Owner: -
--

ALTER TABLE platform.chunking_strategies ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME platform.chunking_strategies_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: collection_metadata; Type: TABLE; Schema: platform; Owner: -
--

CREATE TABLE platform.collection_metadata (
    id integer NOT NULL,
    provider character varying(64) NOT NULL,
    vector_db_name character varying(64) NOT NULL,
    collection_name character varying(128) NOT NULL,
    embedding_provider character varying(64),
    embedding_model character varying(128),
    embedding_model_name character varying(256),
    dimension integer,
    metadata_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean DEFAULT false NOT NULL,
    enable_hybrid_search boolean DEFAULT false NOT NULL
);


--
-- Name: TABLE collection_metadata; Type: COMMENT; Schema: platform; Owner: -
--

COMMENT ON TABLE platform.collection_metadata IS '向量集合元数据表';


--
-- Name: COLUMN collection_metadata.deleted_flag; Type: COMMENT; Schema: platform; Owner: -
--

COMMENT ON COLUMN platform.collection_metadata.deleted_flag IS '删除标记：false-活跃，true-已删除';


--
-- Name: COLUMN collection_metadata.enable_hybrid_search; Type: COMMENT; Schema: platform; Owner: -
--

COMMENT ON COLUMN platform.collection_metadata.enable_hybrid_search IS '是否启用 BM25 + 向量 RRF 混合检索（建表时决定，落入库与查询）';


--
-- Name: collection_metadata_id_seq; Type: SEQUENCE; Schema: platform; Owner: -
--

ALTER TABLE platform.collection_metadata ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME platform.collection_metadata_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: document_loaders; Type: TABLE; Schema: platform; Owner: -
--

CREATE TABLE platform.document_loaders (
    id integer NOT NULL,
    loader_code character varying(64) NOT NULL,
    display_name character varying(128) NOT NULL,
    description text,
    class_path character varying(256) NOT NULL,
    is_enable boolean DEFAULT true NOT NULL,
    parameters jsonb DEFAULT '[]'::jsonb NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean DEFAULT false NOT NULL
);


--
-- Name: TABLE document_loaders; Type: COMMENT; Schema: platform; Owner: -
--

COMMENT ON TABLE platform.document_loaders IS '文档加载器配置表';


--
-- Name: COLUMN document_loaders.deleted_flag; Type: COMMENT; Schema: platform; Owner: -
--

COMMENT ON COLUMN platform.document_loaders.deleted_flag IS '删除标记：false-活跃，true-已删除';


--
-- Name: document_loaders_id_seq; Type: SEQUENCE; Schema: platform; Owner: -
--

ALTER TABLE platform.document_loaders ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME platform.document_loaders_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: embedding_models; Type: TABLE; Schema: platform; Owner: -
--

CREATE TABLE platform.embedding_models (
    id bigint NOT NULL,
    provider character varying(64) NOT NULL,
    provider_display_name character varying(128) NOT NULL,
    model_name character varying(128) NOT NULL,
    model_display_name character varying(256) NOT NULL,
    is_local boolean DEFAULT false NOT NULL,
    description text,
    dimensions jsonb NOT NULL,
    max_input_length integer,
    tokenizer_path character varying(256),
    is_enabled boolean DEFAULT true NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean DEFAULT false NOT NULL
);


--
-- Name: TABLE embedding_models; Type: COMMENT; Schema: platform; Owner: -
--

COMMENT ON TABLE platform.embedding_models IS 'Embedding模型配置表';


--
-- Name: COLUMN embedding_models.deleted_flag; Type: COMMENT; Schema: platform; Owner: -
--

COMMENT ON COLUMN platform.embedding_models.deleted_flag IS '删除标记：false-活跃，true-已删除';


--
-- Name: embedding_models_id_seq; Type: SEQUENCE; Schema: platform; Owner: -
--

ALTER TABLE platform.embedding_models ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME platform.embedding_models_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: llm_config; Type: TABLE; Schema: platform; Owner: -
--

CREATE TABLE platform.llm_config (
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
    default_parameters jsonb DEFAULT '{}'::jsonb NOT NULL,
    provider_extra jsonb DEFAULT '{}'::jsonb NOT NULL,
    extra_headers jsonb,
    is_enabled boolean NOT NULL,
    id integer NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    deleted_flag boolean NOT NULL,
    tokenizer_path character varying(256),
    sort_order integer DEFAULT 0 NOT NULL
);


--
-- Name: llm_config_id_seq; Type: SEQUENCE; Schema: platform; Owner: -
--

CREATE SEQUENCE platform.llm_config_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: llm_config_id_seq; Type: SEQUENCE OWNED BY; Schema: platform; Owner: -
--

ALTER SEQUENCE platform.llm_config_id_seq OWNED BY platform.llm_config.id;


--
-- Name: users; Type: TABLE; Schema: platform; Owner: -
--

CREATE TABLE platform.users (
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
-- Name: TABLE users; Type: COMMENT; Schema: platform; Owner: -
--

COMMENT ON TABLE platform.users IS '用户表';


--
-- Name: COLUMN users.id; Type: COMMENT; Schema: platform; Owner: -
--

COMMENT ON COLUMN platform.users.id IS '用户主键';


--
-- Name: COLUMN users.account; Type: COMMENT; Schema: platform; Owner: -
--

COMMENT ON COLUMN platform.users.account IS '登录账号（唯一）';


--
-- Name: COLUMN users.password_hash; Type: COMMENT; Schema: platform; Owner: -
--

COMMENT ON COLUMN platform.users.password_hash IS '密码哈希（不可逆）';


--
-- Name: COLUMN users.role; Type: COMMENT; Schema: platform; Owner: -
--

COMMENT ON COLUMN platform.users.role IS '角色: system/user';


--
-- Name: COLUMN users.deleted_flag; Type: COMMENT; Schema: platform; Owner: -
--

COMMENT ON COLUMN platform.users.deleted_flag IS '软删除标记';


--
-- Name: users_id_seq; Type: SEQUENCE; Schema: platform; Owner: -
--

ALTER TABLE platform.users ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME platform.users_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: vector_database; Type: TABLE; Schema: platform; Owner: -
--

CREATE TABLE platform.vector_database (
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
-- Name: TABLE vector_database; Type: COMMENT; Schema: platform; Owner: -
--

COMMENT ON TABLE platform.vector_database IS '向量数据库配置表';


--
-- Name: COLUMN vector_database.deleted_flag; Type: COMMENT; Schema: platform; Owner: -
--

COMMENT ON COLUMN platform.vector_database.deleted_flag IS '删除标记：false-活跃，true-已删除';


--
-- Name: vector_database_id_seq; Type: SEQUENCE; Schema: platform; Owner: -
--

ALTER TABLE platform.vector_database ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME platform.vector_database_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: batch_embed_tasks id; Type: DEFAULT; Schema: platform; Owner: -
--

ALTER TABLE ONLY platform.batch_embed_tasks ALTER COLUMN id SET DEFAULT nextval('platform.batch_embed_tasks_id_seq'::regclass);


--
-- Name: llm_config id; Type: DEFAULT; Schema: platform; Owner: -
--

ALTER TABLE ONLY platform.llm_config ALTER COLUMN id SET DEFAULT nextval('platform.llm_config_id_seq'::regclass);


--
-- Data for Name: batch_embed_tasks; Type: TABLE DATA; Schema: platform; Owner: -
--

COPY platform.batch_embed_tasks (id, task_id, status, provider, model_name, dimension, doc_name, doc_id, n_texts, submitted_at, completed_at, output_file, duration_seconds, created_at, updated_at) FROM stdin;
\.


--
-- Data for Name: chunking_strategies; Type: TABLE DATA; Schema: platform; Owner: -
--

COPY platform.chunking_strategies (id, strategy_code, category, display_name, icon, class_path, description, use_cases, parameters, is_enable, created_at, updated_at, deleted_flag) FROM stdin;
1	no_chunk	basic	不切块	📦	无	保留原始文档结构，不进行二次切分	["已切片的文档或本身不随意可切分的文档，如：CSV、Excel等"]	[]	t	2025-12-18 03:18:25	2026-01-11 10:01:54	f
2	simple	basic	递归切块	✂️	langchain_text_splitters.RecursiveCharacterTextSplitter	递归切块（保留完整性）	["快速处理"]	[{"max": 10000, "min": 100, "name": "chunk_size", "step": 100, "type": "number", "label": "块大小", "widget": "input", "default": 1000, "required": true}, {"max": 1000, "min": 0, "name": "chunk_overlap", "step": 10, "type": "number", "label": "重叠大小", "widget": "input", "default": 200, "required": true}]	t	2025-12-18 03:18:25	2026-01-11 10:01:54	f
3	layered	basic	Markdown切块	🌳	langchain_text_splitters.MarkdownHeaderTextSplitter	保留Markdown结构的切块	["Markdown文件"]	[{"name": "headers_to_split_on", "type": "array", "label": "层级识别配置", "widget": "array", "default": [{"name": "Header 1", "symbol": "#"}, {"name": "Header 2", "symbol": "##"}, {"name": "Header 3", "symbol": "###"}], "required": true}]	t	2025-12-19 09:57:04	2026-01-11 10:01:54	f
4	semantic	semantic	语义切块	🧠	langchain_experimental.text_splitter.SemanticChunker	基于语义相似度进行智能切块，自动识别语义边界，保持内容连贯性。	["长篇文章", "学术论文", "技术文档", "法律文书"]	[{"name": "embedding_model", "type": "string", "label": "嵌入模型", "widget": "select", "default": null, "required": true}]	t	2026-01-10 14:25:28	2026-01-11 10:01:54	f
5	parent_child	advanced	父子切块	🪆	services.pipeline.engine.chunk.strategies.parent_child_chunk.ParentChildChunk	父子切块（Small-to-Big）：子块入向量索引负责精准召回，命中后注入父块提供完整生成上下文	["小说", "法律法规", "政策文件", "操作手册", "长文档问答"]	[{"name": "parent_mode", "type": "string", "label": "父层切分模式", "widget": "select", "default": "recursive", "options": [{"label": "递归切分（小说/通用）", "value": "recursive"}, {"label": "结构分隔符（法律法规/政策）", "value": "separator"}, {"label": "Markdown 标题（操作手册）", "value": "markdown_header"}], "required": true}, {"max": 20000, "min": 256, "name": "parent_chunk_size", "step": 128, "type": "number", "label": "父块大小", "widget": "input", "default": 2048, "required": true}, {"max": 2000, "min": 0, "name": "parent_chunk_overlap", "step": 16, "type": "number", "label": "父块重叠", "widget": "input", "default": 0, "required": false}, {"max": 4000, "min": 64, "name": "child_chunk_size", "step": 64, "type": "number", "label": "子块大小", "widget": "input", "default": 512, "required": true}, {"max": 1000, "min": 0, "name": "child_chunk_overlap", "step": 8, "type": "number", "label": "子块重叠", "widget": "input", "default": 64, "required": false}, {"name": "parent_separators", "type": "string", "label": "父层分隔符（separator 模式）", "widget": "input", "default": "", "required": false, "description": "separator 模式必填；支持正则，每个匹配处开启一个父块（如每条法条）", "placeholder": "例：第[一二三四五六七八九十百千零0-9]+条"}, {"name": "is_separator_regex", "type": "boolean", "label": "分隔符为正则表达式", "widget": "switch", "default": true, "required": false}, {"name": "headers_to_split_on", "type": "array", "label": "标题层级（markdown_header 模式）", "widget": "array", "default": [{"name": "Header 1", "symbol": "#"}, {"name": "Header 2", "symbol": "##"}, {"name": "Header 3", "symbol": "###"}], "required": false}, {"name": "parent_vector_mode", "type": "string", "label": "父块向量生成", "widget": "select", "default": "mean", "options": [{"label": "子块均值聚合（推荐，零 API 成本）", "value": "mean"}, {"label": "独立嵌入（父块也调用 embed API）", "value": "embed"}], "required": false, "description": "父块默认不参与召回，均值聚合即可；如需父级召回可选独立嵌入"}]	t	2026-06-11 02:21:42.692669	2026-06-11 02:21:42.692669	f
\.


--
-- Data for Name: collection_metadata; Type: TABLE DATA; Schema: platform; Owner: -
--

COPY platform.collection_metadata (id, provider, vector_db_name, collection_name, embedding_provider, embedding_model, embedding_model_name, dimension, metadata_json, created_at, updated_at, deleted_flag, enable_hybrid_search) FROM stdin;
2	Alibaba	DashVector	story	Alibaba	text-embedding-v4	text-embedding-v4	1024	{"provider": "Alibaba", "vector_db_name": "DashVector", "collection_name": "story", "embedding_models": {"primary": {"model": "text-embedding-v4", "provider": "Alibaba", "dimension": 1024, "model_name": "text-embedding-v4", "updated_at": "2026-06-12T11:58:35.945869"}}, "enable_parent_child": true, "enable_hybrid_search": true}	2026-06-04 16:54:15.123794	2026-06-12 11:52:47.776677	f	t
\.


--
-- Data for Name: document_loaders; Type: TABLE DATA; Schema: platform; Owner: -
--

COPY platform.document_loaders (id, loader_code, display_name, description, class_path, is_enable, parameters, created_at, updated_at, deleted_flag) FROM stdin;
1	text_loader	TextLoader	通用文本加载器	langchain_community.document_loaders.TextLoader	t	[{"name": "encoding", "type": "string", "default": "utf-8"}]	2025-12-18 08:47:48	2025-12-29 10:12:39	f
2	csv_loader	CSVLoader	CSV加载器	langchain_community.document_loaders.CSVLoader	t	[{"name": "encoding", "type": "string", "default": "utf-8"}, {"name": "delimiter", "default": ","}]	2025-12-29 10:08:35	2025-12-29 10:12:39	f
3	unstructured_excel_loader	UnstructuredExcel	智能识别Excel结构	langchain_community.document_loaders.UnstructuredExcelLoader	t	[{"name": "mode", "default": "single"}]	2025-12-29 10:08:35	2025-12-29 10:12:39	f
4	json_loader	JSONLoader	jq查询提取JSON	langchain_community.document_loaders.JSONLoader	t	[{"name": "jq_schema", "default": "."}]	2025-12-18 08:47:48	2025-12-29 10:12:39	f
5	jsonl_loader	JSONLinesLoader	每行一个JSON对象	langchain_community.document_loaders.JSONLoader	t	[{"name": "json_lines", "default": true}]	2025-12-18 08:47:48	2025-12-29 10:12:39	f
6	toml_loader	TomlLoader	TOML加载器	langchain_community.document_loaders.TomlLoader	t	[]	2025-12-18 08:47:48	2025-12-29 10:12:39	f
7	unstructured_xml_loader	UnstructuredXML	Unstructured XML加载器	langchain_community.document_loaders.UnstructuredXMLLoader	t	[{"name": "mode", "default": "single"}]	2025-12-18 08:47:48	2025-12-29 10:12:39	f
8	unstructured_markdown_loader	UnstructuredMarkdown	支持Markdown结构识别	langchain_community.document_loaders.UnstructuredMarkdownLoader	t	[{"name": "mode", "default": "single"}]	2025-12-18 08:47:48	2025-12-29 10:12:39	f
9	unstructured_rtf_loader	UnstructuredRTF	Unstructured RTF加载	langchain_community.document_loaders.UnstructuredRTFLoader	t	[{"name": "mode", "default": "single"}]	2025-12-18 08:47:48	2025-12-29 10:12:39	f
10	docx2txt_loader	Docx2txt	快速Word转文本	langchain_community.document_loaders.Docx2txtLoader	t	[]	2025-12-18 08:47:48	2025-12-29 10:12:39	f
11	pymupdf_loader	PyMuPDF	快速PDF加载器	langchain_community.document_loaders.PyMuPDFLoader	t	[{"name": "extraction_mode", "default": "text"}]	2025-12-18 08:47:48	2025-12-29 10:12:39	f
12	unstructured_pdf_loader	UnstructuredPDF	智能PDF结构识别	langchain_community.document_loaders.UnstructuredPDFLoader	t	[{"name": "strategy", "default": "fast"}]	2025-12-18 08:47:48	2025-12-29 10:12:39	f
13	unstructured_word_document_loader	UnstructuredWordDocument	智能Word结构识别	langchain_community.document_loaders.UnstructuredWordDocumentLoader	t	[{"name": "strategy", "default": "auto"}]	2025-12-18 08:47:48	2025-12-29 10:12:39	f
14	unstructured_pptx_loader	UnstructuredPowerPoint	智能PPT结构识别	langchain_community.document_loaders.UnstructuredPowerPointLoader	t	[{"name": "mode", "default": "single"}]	2025-12-18 08:47:48	2025-12-29 10:12:39	f
15	pymupdf4llm_loader	PyMuPDF4LLM	PDF转Markdown	pymupdf4llm	t	[{"name": "hdr_info", "default": true}]	2025-12-26 10:13:40	2025-12-29 10:12:39	f
\.


--
-- Data for Name: embedding_models; Type: TABLE DATA; Schema: platform; Owner: -
--

COPY platform.embedding_models (id, provider, provider_display_name, model_name, model_display_name, is_local, description, dimensions, max_input_length, tokenizer_path, is_enabled, created_at, updated_at, deleted_flag) FROM stdin;
32	HuggingFace	HuggingFace	BAAI/bge-m3	bge-m3	t	BGE-M3 多语言嵌入模型，支持 100+ 种语言，最高支持 8192 tokens 输入。具备稠密、稀疏、多向量三种检索模式。	[1024]	8192	BAAI/bge-m3	f	2026-01-14 10:05:57	2026-05-15 10:58:11	f
33	HuggingFace	HuggingFace	BAAI/bge-large-zh-v1.5	bge-large-zh-v1.5	t	BGE-large-zh-v1.5 专为中文优化的大型嵌入模型，在中文语义理解、检索等任务上表现卓越。	[1024]	512	BAAI/bge-large-zh-v1.5	f	2026-01-14 10:05:57	2026-05-15 10:58:12	f
34	HuggingFace	HuggingFace	BAAI/bge-base-zh-v1.5	bge-base-zh-v1.5	t	BGE-base-zh-v1.5 轻量级中文嵌入模型，在保持良好性能的同时大幅降低计算资源消耗。	[768]	512	BAAI/bge-base-zh-v1.5	f	2026-01-14 10:05:57	2026-05-15 10:58:12	f
11	Z.ai	智谱AI	embedding-2	embedding-2	f	第二代稳定版	[1024]	512	cl100k_base	f	2025-12-23 10:45:27	2026-04-27 09:33:14	f
9	Alibaba	阿里云	text-embedding-async-v1	text-embedding-async-v1	f	离线异步接口基础版	[1536]	2048	cl100k_base	t	2025-12-23 10:45:27	2026-05-15 11:05:24	f
10	Z.ai	智谱AI	embedding-3	embedding-3	f	智谱AI最新旗舰，支持高维	[256, 512, 1024, 2048]	3072	cl100k_base	f	2025-12-23 10:45:27	2026-04-27 09:33:14	f
8	Alibaba	阿里云	text-embedding-async-v2	text-embedding-async-v2	f	离线异步接口专用，支持 100k tokens 超大上下文	[1536]	100000	cl100k_base	t	2025-12-23 10:45:27	2026-05-15 11:05:24	f
4	Alibaba	阿里云	text-embedding-v4	text-embedding-v4	f	最新旗舰Qwen3内核，支持8k+长文，支持全动态维度(64-2048)	[1024, 2048, 1536, 768, 512, 256, 128, 64]	8192	cl100k_base	t	2025-12-23 10:45:27	2026-05-15 11:05:22	f
5	Alibaba	阿里云	text-embedding-v3	text-embedding-v3	f	支持Matryoshka动态维度(64-1024)；支持50+主流语种	[1024, 768, 512, 256, 128, 64]	8192	cl100k_base	t	2025-12-23 10:45:27	2026-05-15 11:05:22	f
7	Alibaba	阿里云	text-embedding-v1	text-embedding-v1	f	基础款模型	[1536]	2048	cl100k_base	t	2025-12-23 10:45:27	2026-05-15 11:05:23	f
6	Alibaba	阿里云	text-embedding-v2	text-embedding-v2	f	经典平衡模型，10语种	[1536]	2048	cl100k_base	t	2025-12-23 10:45:27	2026-05-15 11:05:23	f
\.


--
-- Data for Name: llm_config; Type: TABLE DATA; Schema: platform; Owner: -
--

COPY platform.llm_config (provider, provider_display_name, model_name, model_display_name, model_type, description, base_url, api_key_env, api_version, region, auth_type, supports_reasoning, supports_streaming, supports_vision, supports_function, context_window, max_input_tokens, max_output_tokens, default_parameters, provider_extra, extra_headers, is_enabled, id, created_at, updated_at, deleted_flag, tokenizer_path, sort_order) FROM stdin;
DeepSeek	深度思考	deepseek-reasoner	DeepSeek V4 Flash Reasoner	chat	deepseek-reasoner 为 deepseek-v4-flash 思考模式的别名（将于 2026-07-24 弃用），1M\n  上下文，最大输出 384K token，请迁移到 deepseek-v4-flash	https://api.deepseek.com		\N	\N	bearer	t	t	f	t	1000000	1000000	393216	{"top_p": 1, "max_tokens": 2000, "temperature": 1}	{"thinking": {"type": "enabled", "budget_tokens": 2000}}	\N	t	6	2026-05-29 08:37:38.157283	2026-06-10 16:59:22.694456	f	\N	1
Bytedance	字节跳动	doubao-seed-1-6-251015	Doubao Seed 1.6	chat	豆包1.6最新版本，综合能力强	http://ark.cn-beijing.volces.com/api/v3	\N	\N	cn-beijing	bearer	f	t	f	t	256000	256000	8192	{}	{}	\N	f	1	2026-05-29 08:37:38.157283	2026-06-09 15:22:35.227704	t	\N	0
Bytedance	字节跳动	doubao-seed-1-6-lite-251015	Doubao Seed 1.6 Lite	chat	豆包1.6轻量版，高性价比	http://ark.cn-beijing.volces.com/api/v3	\N	\N	cn-beijing	bearer	f	t	f	t	256000	256000	8192	{}	{}	\N	f	2	2026-05-29 08:37:38.157283	2026-06-09 15:22:37.095606	t	\N	0
Bytedance	字节跳动	doubao-seed-1-6-flash-250828	Doubao Seed 1.6 Flash	chat	豆包1.6极速版，响应速度最快	http://ark.cn-beijing.volces.com/api/v3	\N	\N	cn-beijing	bearer	f	t	f	t	256000	256000	4096	{}	{}	\N	f	3	2026-05-29 08:37:38.157283	2026-06-09 15:22:38.945782	t	\N	0
Alibaba	阿里云	qwen-max	Qwen Max	chat	通义千问 Max 系列（Qwen2.5-Max），效果最好的模型之一，适合复杂任务	https://dashscope.aliyuncs.com/compatible-mode/v1	\N	\N	\N	bearer	f	t	f	t	262144	258048	65536	{}	{}	\N	t	10	2026-05-29 08:37:38.157283	2026-06-10 13:56:25.245022	t	\N	0
Alibaba	阿里云	qwen-plus	Qwen Plus	chat	Qwen3 Plus版本，能力均衡，百万级上下文，支持思考模式	https://dashscope.aliyuncs.com/compatible-mode/v1		\N	\N	bearer	t	t	f	t	1000000	997952	32768	{"top_p": 0.3, "max_tokens": 2000, "temperature": 0.7}	{"enable_thinking": true, "thinking_budget": 4096, "incremental_output": true}	\N	t	7	2026-05-29 08:37:38.157283	2026-06-10 13:58:38.517646	t	\N	0
Alibaba	阿里云	qwen-flash	Qwen Flash	chat	Qwen3 Flash版本，速度最快、成本极低，百万级上下文，支持思考模式	https://dashscope.aliyuncs.com/compatible-mode/v1	\N	\N	\N	bearer	f	t	f	t	1000000	997952	32768	{}	{}	\N	t	8	2026-05-29 08:37:38.157283	2026-06-10 13:58:41.168071	t	\N	0
Alibaba	阿里云	qwen-turbo	Qwen Turbo	chat	Qwen3 Turbo版本，支持百万级上下文，支持思考模式	https://dashscope.aliyuncs.com/compatible-mode/v1	\N	\N	\N	bearer	f	t	f	t	1000000	997952	16384	{}	{}	\N	t	9	2026-05-29 08:37:38.157283	2026-06-10 13:58:54.519005	t	\N	0
Z.ai	智谱AI	glm-4.5-flash	GLM-4.5 Flash	chat	免费模型，128K上下文，支持混合推理模式，适合编码、工具调用等智能体场景	https://open.bigmodel.cn/api/paas/v4	\N	\N	\N	bearer	f	t	f	t	128000	128000	4096	{}	{}	\N	f	12	2026-05-29 08:37:38.157283	2026-06-10 07:11:41.387841	t	\N	0
Z.ai	智谱AI	glm-4.6	GLM-4.6	chat	智谱旗舰模型，355B参数MoE架构，200K上下文，代码/推理/智能体能力全面提升	https://open.bigmodel.cn/api/paas/v4		\N	\N	bearer	t	t	f	t	200000	200000	16384	{}	{}	\N	f	13	2026-05-29 08:37:38.157283	2026-06-10 07:11:41.387841	t	\N	0
DeepSeek	深度思考	deepseek-v4-flash	DeepSeek V4 Flash	chat	DeepSeek V4 Flash，支持非思考/思考双模式，1M 上下文，最大输出 384K token，支持 JSON\n  输出、工具调用	https://api.deepseek.com		\N	\N	bearer	t	t	f	t	1000000	1000000	393216	{"top_p": 1, "max_tokens": 2000, "temperature": 1}	{"thinking": {"type": "enabled", "budget_tokens": 2000}}	\N	t	5	2026-05-29 08:37:38.157283	2026-06-10 08:59:00.269562	f	\N	0
Z.ai	智谱AI-CodingPlan	glm-5.1	GLM-5.1	chat	GLM-5.1 新一代旗舰模型，754B MoE 架构，200K上下文/128K输出，支持思考模式，SWE-Bench Pro 58.4 编程能力达Claude\n  Opus 4.6水平	https://open.bigmodel.cn/api/coding/paas/v4		\N	\N	bearer	t	t	f	t	200000	200000	131072	{"top_p": 0.95, "max_tokens": 4096, "temperature": 1}	{"thinking": {"type": "enabled"}}	\N	t	23	2026-06-10 07:11:41.442318	2026-06-10 17:26:24.87923	f	\N	7
Z.ai	智谱AI-CodingPlan	glm-5	GLM-5	chat	GLM-5 旗舰模型，744B MoE 架构，200K上下文/128K输出，支持思考模式，推理/编码/智能体任务开源SOTA	https://open.bigmodel.cn/api/coding/paas/v4		\N	\N	bearer	t	t	f	t	200000	200000	131072	{"top_p": 0.95, "max_tokens": 4096, "temperature": 1}	{"thinking": {"type": "enabled"}}	\N	t	22	2026-06-10 07:11:41.421955	2026-06-10 17:26:32.849345	f	\N	6
Z.ai	智谱AI-CodingPlan	glm-4.7	GLM-4.7	chat	GLM-4.7 旗舰模型，200K上下文/128K输出，面向Agentic\n  Coding场景，支持思考模式，编码/推理/工具调用能力开源SOTA	https://open.bigmodel.cn/api/coding/paas/v4		\N	\N	bearer	t	t	f	t	200000	200000	131072	{"top_p": 0.95, "max_tokens": 4096, "temperature": 1}	{"thinking": {"type": "enabled"}}	\N	t	14	2026-05-29 08:37:38.157283	2026-06-10 17:26:41.513228	f	\N	5
Alibaba	阿里云	qwen3.6-plus	Qwen3.6-Plus	chat	Qwen3.6 Plus，当前能力等同于qwen3.6-plus-2026-04-02	https://dashscope.aliyuncs.com/compatible-mode/v1		qwen3.6-plus-2026-04-02	\N	bearer	t	t	f	t	1000000	1000000	32768	{"top_p": 0.8, "max_tokens": 2000, "temperature": 0.7}	{"enable_thinking": true, "thinking_budget": 8192, "incremental_output": true}	\N	t	15	2026-05-29 08:37:38.157283	2026-06-10 16:59:27.85802	f	\N	4
Alibaba	阿里云	qwen3.6-flash	Qwen3.6-Flash	chat	Qwen3.6 Flash，当前能力等同于qwen3.6-flash-2026-04-16	https://dashscope.aliyuncs.com/compatible-mode/v1		qwen3.6-flash-2026-04-16	\N	bearer	t	t	f	t	1000000	100000	32768	{"top_p": 0.8, "max_tokens": 2000, "temperature": 0.7}	{"enable_thinking": true, "thinking_budget": 8192, "incremental_output": true}	\N	t	16	2026-05-29 08:37:38.157283	2026-06-10 16:59:27.85802	f	\N	3
DeepSeek	深度思考	deepseek-v4-pro	DeepSeek V4 Pro	chat	DeepSeek V4 Pro 旗舰版，高性能推理，支持非思考/思考双模式，1M 上下文，最大输出 384K token	https://api.deepseek.com		\N	\N	bearer	t	t	f	t	1000000	1000000	393216	{"top_p": 0.8, "max_tokens": 2000, "temperature": 0.7}	{"enable_thinking": true, "thinking_budget": 8192, "incremental_output": true}	\N	t	21	2026-06-10 07:03:14.527693	2026-06-10 16:59:22.694456	f	\N	2
\.


--
-- Data for Name: users; Type: TABLE DATA; Schema: platform; Owner: -
--

COPY platform.users (id, account, password_hash, role, nickname, avatar_url, email, deleted_flag, created_at, updated_at) FROM stdin;
2	u_kmm0nyvv	$2b$12$spmtc6FGqGOyuMV7jcexze6wSqnhMwMoJMlG0p1RHLsERajPldnge	user	用户8876	\N	rexlin006@gmail.com	f	2026-02-07 14:41:24.080141	2026-02-07 14:41:24.080141
1	rexlin600	$2b$12$HmR24mcEiLCzNaoKBH7gBupNl2TjXcNWCYq3Euh5.qjTSpzzI1G7C	system	rexlin600	\N	rexlin600@gmail.com	f	2026-02-07 13:41:33.095158	2026-05-15 18:22:38.003236
\.


--
-- Data for Name: vector_database; Type: TABLE DATA; Schema: platform; Owner: -
--

COPY platform.vector_database (id, provider, provider_display_name, vector_db_name, vector_db_display_name, description, is_local, parameters, enable, created_at, updated_at, deleted_flag) FROM stdin;
1	Chroma	Chroma	Chroma	Chroma	开源向量数据库，轻量级易用，默认Docker部署	t	[]	f	2025-12-23 14:17:47	2026-05-15 10:13:51	f
3	Zilliz	Zilliz	Milvus	Milvus	开源向量数据库，高性能，默认Docker部署	t	[{"name": "dimension", "type": "number", "label": "向量维度", "widget": "select", "default": 768, "options": [{"label": "384 (MiniLM)", "value": 384}, {"label": "768 (Base)", "value": 768}, {"label": "1024 (Large)", "value": 1024}, {"label": "1536 (OpenAI)", "value": 1536}, {"label": "2048", "value": 2048}], "required": true}, {"name": "metric_type", "type": "string", "label": "距离度量类型", "widget": "select", "default": "COSINE", "options": [{"label": "COSINE (余弦相似度)", "value": "COSINE"}, {"label": "L2 (欧氏距离)", "value": "L2"}, {"label": "IP (内积)", "value": "IP"}], "required": true}]	f	2025-12-23 14:17:47	2026-04-27 09:31:30	f
7	Alibaba	阿里云	DashVector	DashVector	全托管向量数据库服务	f	[{"name": "dimension", "type": "number", "label": "向量维度", "widget": "select", "default": 1536, "options": [{"label": "384 (MiniLM)", "value": 384}, {"label": "512", "value": 512}, {"label": "768 (Base)", "value": 768}, {"label": "1024 (Large)", "value": 1024}, {"label": "1536 (OpenAI)", "value": 1536}, {"label": "2048", "value": 2048}, {"label": "3072 (text-embedding-3)", "value": 3072}], "required": true, "description": "向量维度，必须与嵌入模型的输出维度一致"}, {"name": "metric", "type": "string", "label": "距离度量方式", "widget": "select", "default": "cosine", "options": [{"label": "cosine (余弦相似度)", "value": "cosine"}, {"label": "dotproduct (内积)", "value": "dotproduct"}, {"label": "euclidean (欧氏距离)", "value": "euclidean"}], "required": true, "description": "向量距离度量方式"}]	t	2025-12-23 14:17:47	2026-05-15 11:05:43	f
\.


--
-- Name: batch_embed_tasks_id_seq; Type: SEQUENCE SET; Schema: platform; Owner: -
--

SELECT pg_catalog.setval('platform.batch_embed_tasks_id_seq', 1, false);


--
-- Name: chunking_strategies_id_seq; Type: SEQUENCE SET; Schema: platform; Owner: -
--

SELECT pg_catalog.setval('platform.chunking_strategies_id_seq', 5, true);


--
-- Name: collection_metadata_id_seq; Type: SEQUENCE SET; Schema: platform; Owner: -
--

SELECT pg_catalog.setval('platform.collection_metadata_id_seq', 2, true);


--
-- Name: document_loaders_id_seq; Type: SEQUENCE SET; Schema: platform; Owner: -
--

SELECT pg_catalog.setval('platform.document_loaders_id_seq', 15, true);


--
-- Name: embedding_models_id_seq; Type: SEQUENCE SET; Schema: platform; Owner: -
--

SELECT pg_catalog.setval('platform.embedding_models_id_seq', 34, true);


--
-- Name: llm_config_id_seq; Type: SEQUENCE SET; Schema: platform; Owner: -
--

SELECT pg_catalog.setval('platform.llm_config_id_seq', 1, false);


--
-- Name: users_id_seq; Type: SEQUENCE SET; Schema: platform; Owner: -
--

SELECT pg_catalog.setval('platform.users_id_seq', 1, false);


--
-- Name: vector_database_id_seq; Type: SEQUENCE SET; Schema: platform; Owner: -
--

SELECT pg_catalog.setval('platform.vector_database_id_seq', 8, true);


--
-- Name: batch_embed_tasks batch_embed_tasks_pkey; Type: CONSTRAINT; Schema: platform; Owner: -
--

ALTER TABLE ONLY platform.batch_embed_tasks
    ADD CONSTRAINT batch_embed_tasks_pkey PRIMARY KEY (id);


--
-- Name: chunking_strategies chunking_strategies_pkey; Type: CONSTRAINT; Schema: platform; Owner: -
--

ALTER TABLE ONLY platform.chunking_strategies
    ADD CONSTRAINT chunking_strategies_pkey PRIMARY KEY (id);


--
-- Name: chunking_strategies chunking_strategies_strategy_code_key; Type: CONSTRAINT; Schema: platform; Owner: -
--

ALTER TABLE ONLY platform.chunking_strategies
    ADD CONSTRAINT chunking_strategies_strategy_code_key UNIQUE (strategy_code);


--
-- Name: collection_metadata collection_metadata_pkey; Type: CONSTRAINT; Schema: platform; Owner: -
--

ALTER TABLE ONLY platform.collection_metadata
    ADD CONSTRAINT collection_metadata_pkey PRIMARY KEY (id);


--
-- Name: document_loaders document_loaders_pkey; Type: CONSTRAINT; Schema: platform; Owner: -
--

ALTER TABLE ONLY platform.document_loaders
    ADD CONSTRAINT document_loaders_pkey PRIMARY KEY (id);


--
-- Name: embedding_models embedding_models_pkey; Type: CONSTRAINT; Schema: platform; Owner: -
--

ALTER TABLE ONLY platform.embedding_models
    ADD CONSTRAINT embedding_models_pkey PRIMARY KEY (id);


--
-- Name: llm_config llm_config_pkey; Type: CONSTRAINT; Schema: platform; Owner: -
--

ALTER TABLE ONLY platform.llm_config
    ADD CONSTRAINT llm_config_pkey PRIMARY KEY (id);


--
-- Name: embedding_models uk_embedding_provider_model; Type: CONSTRAINT; Schema: platform; Owner: -
--

ALTER TABLE ONLY platform.embedding_models
    ADD CONSTRAINT uk_embedding_provider_model UNIQUE (provider, model_name);


--
-- Name: llm_config uk_llm_config_provider_model; Type: CONSTRAINT; Schema: platform; Owner: -
--

ALTER TABLE ONLY platform.llm_config
    ADD CONSTRAINT uk_llm_config_provider_model UNIQUE (provider, model_name);


--
-- Name: vector_database uk_provider_db; Type: CONSTRAINT; Schema: platform; Owner: -
--

ALTER TABLE ONLY platform.vector_database
    ADD CONSTRAINT uk_provider_db UNIQUE (provider, vector_db_name);


--
-- Name: collection_metadata uk_provider_vector_db_collection; Type: CONSTRAINT; Schema: platform; Owner: -
--

ALTER TABLE ONLY platform.collection_metadata
    ADD CONSTRAINT uk_provider_vector_db_collection UNIQUE (provider, vector_db_name, collection_name);


--
-- Name: batch_embed_tasks uq_batch_embed_tasks_task_id; Type: CONSTRAINT; Schema: platform; Owner: -
--

ALTER TABLE ONLY platform.batch_embed_tasks
    ADD CONSTRAINT uq_batch_embed_tasks_task_id UNIQUE (task_id);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: platform; Owner: -
--

ALTER TABLE ONLY platform.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: vector_database vector_database_pkey; Type: CONSTRAINT; Schema: platform; Owner: -
--

ALTER TABLE ONLY platform.vector_database
    ADD CONSTRAINT vector_database_pkey PRIMARY KEY (id);


--
-- Name: idx_batch_embed_tasks_status; Type: INDEX; Schema: platform; Owner: -
--

CREATE INDEX idx_batch_embed_tasks_status ON platform.batch_embed_tasks USING btree (status);


--
-- Name: idx_collection_metadata_collection_name; Type: INDEX; Schema: platform; Owner: -
--

CREATE INDEX idx_collection_metadata_collection_name ON platform.collection_metadata USING btree (collection_name);


--
-- Name: idx_collection_metadata_provider; Type: INDEX; Schema: platform; Owner: -
--

CREATE INDEX idx_collection_metadata_provider ON platform.collection_metadata USING btree (provider);


--
-- Name: idx_collection_metadata_vector_db_name; Type: INDEX; Schema: platform; Owner: -
--

CREATE INDEX idx_collection_metadata_vector_db_name ON platform.collection_metadata USING btree (vector_db_name);


--
-- Name: uk_users_account; Type: INDEX; Schema: platform; Owner: -
--

CREATE UNIQUE INDEX uk_users_account ON platform.users USING btree (account) WHERE (deleted_flag = false);


--
-- PostgreSQL database dump complete
--

\unrestrict 9lcMw4pB69VvfQvxt0kPcfjTylAkjVfabxrSaxv9XhgANZyFXwG7N5fwTgzmqgj


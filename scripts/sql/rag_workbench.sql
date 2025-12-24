-- MySQL dump 10.13  Distrib 5.7.30, for macos10.14 (x86_64)
--
-- Host: 127.0.0.1    Database: rag_workbench
-- ------------------------------------------------------
-- Server version	5.7.30

/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!40101 SET NAMES utf8 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;

--
-- Table structure for table `chunking_strategies`
--

DROP TABLE IF EXISTS `chunking_strategies`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8 */;
CREATE TABLE `chunking_strategies` (
  `id` bigint(20) unsigned NOT NULL AUTO_INCREMENT COMMENT '物理主键',
  `strategy_code` varchar(50) NOT NULL COMMENT '业务主键',
  `category` varchar(50) DEFAULT NULL,
  `display_name` varchar(100) NOT NULL,
  `icon` varchar(10) DEFAULT NULL,
  `class_path` varchar(255) NOT NULL,
  `description` text,
  `use_cases` json DEFAULT NULL,
  `parameters` json DEFAULT NULL COMMENT '统一参数定义列表',
  `is_enable` tinyint(1) DEFAULT '1',
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_strategy_code` (`strategy_code`)
) ENGINE=InnoDB AUTO_INCREMENT=11 DEFAULT CHARSET=utf8mb4;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `chunking_strategies`
--

INSERT INTO `chunking_strategies` VALUES (1,'smart','basic','智能分块','?','无','系统根据文档类型自动选择最佳分块策略','[\"不确定使用哪种策略时的首选\"]','[{\"name\": \"quality_mode\", \"type\": \"string\", \"label\": \"质量模式\", \"widget\": \"select\", \"default\": \"balanced\", \"options\": [{\"desc\": \"优先处理速度，适用于大批量简单文档\", \"label\": \"快速模式\", \"value\": \"fast\"}, {\"desc\": \"兼顾处理速度与解析精度\", \"label\": \"平衡模式\", \"value\": \"balanced\"}, {\"desc\": \"最高精度解析，适用于复杂排版\", \"label\": \"高精度\", \"value\": \"high_quality\"}], \"required\": true, \"placeholder\": \"请选择处理质量模式\"}, {\"max\": 5000, \"min\": 100, \"name\": \"chunk_size\", \"step\": 100, \"type\": \"number\", \"label\": \"块大小\", \"widget\": \"input\", \"default\": 1000, \"required\": true, \"placeholder\": \"设置每个分块的字符长度 (100-5000)\"}, {\"max\": 500, \"min\": 0, \"name\": \"chunk_overlap\", \"step\": 50, \"type\": \"number\", \"label\": \"重叠大小\", \"widget\": \"input\", \"default\": 200, \"required\": true, \"placeholder\": \"设置相邻分块之间的重叠字符数\"}, {\"name\": \"preserve_code_blocks\", \"type\": \"boolean\", \"label\": \"保护代码块\", \"widget\": \"switch\", \"default\": true, \"required\": false, \"placeholder\": \"开启后将尽量保证代码块不被切断\"}, {\"name\": \"preserve_tables\", \"type\": \"boolean\", \"label\": \"保护表格\", \"widget\": \"switch\", \"default\": true, \"required\": false, \"placeholder\": \"开启后将保持表格结构的完整性\"}, {\"name\": \"enable_ocr\", \"type\": \"boolean\", \"label\": \"启用 OCR\", \"widget\": \"switch\", \"default\": false, \"required\": false, \"placeholder\": \"针对扫描件或图片启用光学字符识别\"}]',1,'2025-12-18 03:18:25','2025-12-23 14:26:44'),(2,'simple','basic','简单分块','✂️','langchain_text_splitters.RecursiveCharacterTextSplitter','按照固定字符进行切分','[\"纯文本\", \"日志文件\", \"快速处理\"]','[{\"name\": \"separators\", \"type\": \"array\", \"label\": \"分段标识符\", \"widget\": \"select\", \"default\": [\"\\n\\n\", \"\\n\"], \"options\": [{\"desc\": \"按行切分，适用于日志、代码或简单列表\", \"label\": \"换行\", \"value\": \"\\n\"}, {\"desc\": \"标准段落切分，最常用的分块方式\", \"label\": \"2个换行\", \"value\": \"\\n\\n\"}, {\"desc\": \"按中文陈述句结束符切分\", \"label\": \"中文句号\", \"value\": \"。\"}, {\"desc\": \"按中文疑问句结束符切分\", \"label\": \"中文问号\", \"value\": \"？\"}, {\"desc\": \"按中文感叹句结束符切分\", \"label\": \"中文叹号\", \"value\": \"！\"}, {\"desc\": \"最细粒度的中文语义停顿，适用于极短分块\", \"label\": \"中文逗号\", \"value\": \"，\"}, {\"desc\": \"英文短句切分，建议保留空格以适配西文排版\", \"label\": \"英文逗号\", \"value\": \", \"}, {\"desc\": \"按英文陈述句结束符切分（点+空格）\", \"label\": \"英文句号\", \"value\": \". \"}, {\"desc\": \"按英文疑问句结束符切分\", \"label\": \"英文问号\", \"value\": \"? \"}, {\"desc\": \"按英文感叹句结束符切分\", \"label\": \"英文叹号\", \"value\": \"! \"}, {\"desc\": \"Markdown 或文档中常见的逻辑大章节分割\", \"label\": \"水平分割线\", \"value\": \"\\n---\\n\"}, {\"desc\": \"按表格行切分，适用于保护 Markdown 表格结构\", \"label\": \"表格行\", \"value\": \"|\\n\"}, {\"desc\": \"按代码逻辑块切分，适用于类、函数体的初步识别\", \"label\": \"代码块大括号\", \"value\": \"{\\n\"}, {\"desc\": \"适用于处理 TSV 数据或具有缩进层级的结构化文本\", \"label\": \"制表符\", \"value\": \"\\t\"}, {\"desc\": \"按列表项切分，适用于处理分条说明的文档\", \"label\": \"无序列表\", \"value\": \"\\n* \"}, {\"desc\": \"识别某些旧式文档或导出的 PDF 文本中的物理分页\", \"label\": \"分页符\", \"value\": \"\\f\"}, {\"desc\": \"适用于法律条文、技术规范等长句内部的逻辑切分\", \"label\": \"中文分号\", \"value\": \"；\"}], \"required\": true, \"placeholder\": \"请选择或输入一个或多个分隔符，系统将按顺序尝试切分\"}, {\"name\": \"is_separator_regex\", \"type\": \"boolean\", \"label\": \"正则表达式\", \"widget\": \"switch\", \"default\": false, \"required\": false, \"placeholder\": \"开启后将分隔符视为正则表达式进行匹配\"}, {\"name\": \"keep_separator\", \"type\": \"string\", \"label\": \"保留分隔符\", \"widget\": \"select\", \"default\": \"end\", \"options\": [{\"desc\": \"切分后丢弃分隔符\", \"label\": \"不保留\", \"value\": \"false\"}, {\"desc\": \"分隔符附加在当前块末尾\", \"label\": \"保留在结尾\", \"value\": \"end\"}, {\"desc\": \"分隔符作为下一个块的开头\", \"label\": \"保留在开头\", \"value\": \"start\"}], \"required\": false}, {\"max\": 10000, \"min\": 100, \"name\": \"chunk_size\", \"step\": 100, \"type\": \"number\", \"label\": \"块大小\", \"widget\": \"input\", \"default\": 1000, \"required\": true, \"placeholder\": \"设置每个分块的最大字符长度 (100-10000)\"}, {\"max\": 1000, \"min\": 0, \"name\": \"chunk_overlap\", \"step\": 10, \"type\": \"number\", \"label\": \"重叠大小\", \"widget\": \"input\", \"default\": 200, \"required\": true, \"placeholder\": \"设置相邻块之间重复的字符数量\"}]',1,'2025-12-18 03:18:25','2025-12-19 10:36:48'),(3,'layered','basic','层级分块','?','langchain_text_splitters.MarkdownHeaderTextSplitter','按照固定层级进行切分，适用于markdown文件','[\"Markdown文件\"]','[{\"name\": \"headers_to_split_on\", \"type\": \"array\", \"label\": \"层级识别配置\", \"widget\": \"array\", \"default\": [{\"name\": \"Header 1\", \"symbol\": \"#\"}, {\"name\": \"Header 2\", \"symbol\": \"##\"}, {\"name\": \"Header 3\", \"symbol\": \"###\"}], \"children\": [{\"name\": \"symbol\", \"type\": \"string\", \"label\": \"标题标识符\", \"widget\": \"input\", \"default\": \"#\", \"placeholder\": \"例如: # 或 ##\"}, {\"name\": \"name\", \"type\": \"string\", \"label\": \"元数据键名\", \"widget\": \"input\", \"default\": \"section\", \"placeholder\": \"存入 Metadata 的键名\"}], \"required\": true, \"placeholder\": \"定义需要追踪并切分的 Markdown 标题（如 #, ##）\"}, {\"name\": \"strip_headers\", \"type\": \"boolean\", \"label\": \"剥离标题内容\", \"widget\": \"switch\", \"default\": false, \"required\": false, \"placeholder\": \"从分块的正文中移除作为分隔符的标题行\"}, {\"name\": \"return_each_line\", \"type\": \"boolean\", \"label\": \"按行返回\", \"widget\": \"switch\", \"default\": false, \"required\": false, \"placeholder\": \"将每一行文本作为独立 Document 返回\"}]',1,'2025-12-19 09:57:04','2025-12-23 14:26:44'),(8,'no_chunk','basic','不分块','?','无','保留原始文档结构，不进行二次切分','[\"已切片的文档\", \"CSV行数据\"]','[]',1,'2025-12-18 03:18:25','2025-12-23 14:26:44'),(9,'token','precise_control','Token精确分块','?','langchain_text_splitters.TokenTextSplitter','基于Token数量切分，适配LLM窗口','[\"严格控制Token消耗\", \"API调用\"]','[{\"name\": \"encoding_name\", \"type\": \"string\", \"label\": \"编码模型\", \"widget\": \"select\", \"default\": \"cl100k_base\", \"options\": [{\"desc\": \"适用于 GPT-4 和 GPT-3.5 的标准 Tokenizer\", \"label\": \"GPT-4 (cl100k_base)\", \"value\": \"cl100k_base\"}, {\"desc\": \"适用于早期 GPT 模型及 Codex 模型\", \"label\": \"Codex (p50k_base)\", \"value\": \"p50k_base\"}], \"required\": false, \"placeholder\": \"请选择用于计算 Token 的编码模型\"}, {\"max\": 8000, \"min\": 100, \"name\": \"chunk_size\", \"step\": 100, \"type\": \"number\", \"label\": \"Token数量\", \"widget\": \"input\", \"default\": 1000, \"required\": false, \"placeholder\": \"每个分块包含的最大 Token 数量 (100-8000)\"}, {\"max\": 1000, \"min\": 0, \"name\": \"chunk_overlap\", \"step\": 10, \"type\": \"number\", \"label\": \"Token重叠\", \"widget\": \"input\", \"default\": 100, \"required\": false, \"placeholder\": \"相邻分块之间重复的 Token 数量\"}]',1,'2025-12-18 03:18:25','2025-12-23 14:26:44'),(10,'semantic','experimental','语义分块','?','langchain_experimental.text_splitter.SemanticChunker','基于Embedding相似度，在语义边界切分','[\"长文主题分割\", \"高质量知识库\"]','[{\"name\": \"breakpoint_threshold_type\", \"type\": \"string\", \"label\": \"阈值类型\", \"widget\": \"select\", \"default\": \"percentile\", \"options\": [{\"desc\": \"基于语义差异的百分比排名确定切分点\", \"label\": \"百分位数\", \"value\": \"percentile\"}, {\"desc\": \"基于语义分布的标准差倍数确定切分点\", \"label\": \"标准差\", \"value\": \"standard_deviation\"}, {\"desc\": \"基于语义分布的四分位距确定切分点\", \"label\": \"四分位数\", \"value\": \"interquartile\"}], \"required\": true, \"placeholder\": \"请选择用于确定语义断点的算法类型\"}, {\"max\": 1, \"min\": 0, \"name\": \"breakpoint_threshold_amount\", \"step\": 0.05, \"type\": \"number\", \"label\": \"阈值强度\", \"widget\": \"input\", \"default\": null, \"required\": false, \"placeholder\": \"自动 (输入 0-1 之间的浮点数)\"}, {\"min\": 1, \"name\": \"number_of_chunks\", \"type\": \"number\", \"label\": \"目标块数\", \"widget\": \"input\", \"default\": null, \"required\": false, \"placeholder\": \"自动计算（若指定则尝试切分为固定数量）\"}, {\"max\": 5, \"min\": 1, \"name\": \"buffer_size\", \"type\": \"number\", \"label\": \"缓冲区\", \"widget\": \"input\", \"default\": 1, \"required\": false, \"placeholder\": \"设置计算语义相似度时的滑动窗口大小 (1-5)\"}]',1,'2025-12-18 03:18:25','2025-12-23 14:26:44');

--
-- Table structure for table `document_loaders`
--

DROP TABLE IF EXISTS `document_loaders`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8 */;
CREATE TABLE `document_loaders` (
  `id` bigint(20) unsigned NOT NULL AUTO_INCREMENT COMMENT '物理主键',
  `loader_code` varchar(100) NOT NULL COMMENT '业务主键',
  `file_type_code` varchar(50) NOT NULL COMMENT '逻辑关联 file_types',
  `display_name` varchar(100) NOT NULL,
  `description` varchar(255) DEFAULT NULL,
  `class_path` varchar(255) NOT NULL,
  `is_enable` tinyint(1) DEFAULT '1',
  `parameters` json DEFAULT NULL COMMENT '统一参数定义列表',
  `supported_chunk_strategy` json DEFAULT NULL COMMENT '支持的切块策略编码列表',
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_loader_code` (`loader_code`),
  KEY `idx_file_type` (`file_type_code`)
) ENGINE=InnoDB AUTO_INCREMENT=36 DEFAULT CHARSET=utf8mb4;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `document_loaders`
--

INSERT INTO `document_loaders` VALUES (1,'text_loader','txt','TextLoader','LangChain通用文本加载器','langchain_community.document_loaders.TextLoader',1,'[{\"name\": \"encoding\", \"type\": \"string\", \"label\": \"文件编码\", \"widget\": \"select\", \"default\": \"utf-8\", \"options\": [{\"desc\": \"通用编码格式\", \"label\": \"UTF-8\", \"value\": \"utf-8\"}, {\"desc\": \"中文简码格式\", \"label\": \"GBK\", \"value\": \"gbk\"}], \"required\": true, \"placeholder\": \"请选择文件编码\"}, {\"name\": \"autodetect_encoding\", \"type\": \"boolean\", \"label\": \"自动检测编码\", \"widget\": \"switch\", \"default\": true, \"required\": false}]','[\"smart\", \"simple\", \"token\", \"semantic\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:06'),(2,'csv_loader','csv','CSVLoader','LangChain CSV加载器','langchain_community.document_loaders.CSVLoader',1,'[{\"name\": \"encoding\", \"type\": \"string\", \"label\": \"文件编码\", \"widget\": \"select\", \"default\": \"utf-8\", \"options\": [{\"desc\": \"通用多语言编码\", \"label\": \"UTF-8\", \"value\": \"utf-8\"}, {\"desc\": \"中文简体扩展编码\", \"label\": \"GBK\", \"value\": \"gbk\"}], \"required\": true, \"placeholder\": \"请选择文件编码格式\"}, {\"name\": \"source_column\", \"type\": \"string\", \"label\": \"源列名\", \"widget\": \"input\", \"default\": null, \"required\": false, \"placeholder\": \"用于标识文档来源的列名（可选）\"}, {\"name\": \"metadata_columns\", \"rows\": 3, \"type\": \"string\", \"label\": \"元数据列名\", \"widget\": \"textarea\", \"default\": null, \"required\": false, \"placeholder\": \"元数据列名列表，多个列名用逗号分隔（可选）\"}, {\"name\": \"csv_args\", \"type\": \"object\", \"label\": \"CSV参数\", \"widget\": \"group\", \"children\": [{\"name\": \"delimiter\", \"type\": \"string\", \"label\": \"分隔符\", \"widget\": \"input\", \"default\": \",\", \"required\": true, \"placeholder\": \"请输入CSV分隔符，如 , 或 ;\"}, {\"name\": \"fieldnames\", \"rows\": 2, \"type\": \"string\", \"label\": \"字段名\", \"widget\": \"textarea\", \"default\": null, \"required\": false, \"placeholder\": \"CSV字段名数组，多个字段名用逗号分隔（可选）\"}], \"required\": true}]','[\"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 09:54:11'),(3,'pandas_csv','csv','Pandas CSV Reader','Pandas读取CSV','pandas.read_csv',0,'[{\"name\": \"encoding\", \"type\": \"string\", \"label\": \"文件编码\", \"widget\": \"select\", \"default\": \"utf-8\", \"options\": [{\"desc\": \"通用多语言编码\", \"label\": \"UTF-8\", \"value\": \"utf-8\"}, {\"desc\": \"中文简体扩展编码\", \"label\": \"GBK\", \"value\": \"gbk\"}], \"required\": false, \"placeholder\": \"请选择文件读取时使用的编码格式\"}]','[\"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 09:54:11'),(4,'unstructured_excel','excel','UnstructuredExcel','智能识别Excel结构','langchain_community.document_loaders.UnstructuredExcelLoader',0,'[{\"name\": \"mode\", \"type\": \"string\", \"label\": \"加载模式\", \"widget\": \"select\", \"default\": \"elements\", \"options\": [{\"desc\": \"将文档拆分为多个元素（如段落、标题）分别加载\", \"label\": \"按元素\", \"value\": \"elements\"}, {\"desc\": \"将整个文档作为一个整体进行加载\", \"label\": \"单文档\", \"value\": \"single\"}], \"required\": false, \"placeholder\": \"请选择文档加载模式\"}]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:11:06'),(5,'openpyxl_excel','excel','OpenPyXL','直接读取Excel','openpyxl.load_workbook',0,'[{\"name\": \"read_only\", \"type\": \"boolean\", \"label\": \"只读模式\", \"widget\": \"switch\", \"default\": true, \"required\": false, \"placeholder\": \"开启后将限制对文件的修改权限\"}]','[\"smart\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 05:58:47'),(6,'pandas_excel','excel','Pandas Excel','Pandas读取Excel','pandas.read_excel',0,'[{\"name\": \"sheet_name\", \"type\": \"string\", \"label\": \"Sheet名称\", \"widget\": \"input\", \"default\": null, \"required\": false, \"placeholder\": \"请输入 Excel 工作表名称（默认为第一个工作表）\"}]','[\"smart\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 05:59:10'),(7,'json_loader','json','JSONLoader','jq查询提取JSON','langchain_community.document_loaders.JSONLoader',0,'[{\"name\": \"jq_schema\", \"type\": \"string\", \"label\": \"jq查询语句\", \"widget\": \"input\", \"default\": \".\", \"required\": false, \"placeholder\": \"请输入 jq 查询表达式，例如：.items[]\"}]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:11:01'),(8,'python_json','json','Python JSON','标准库解析','json.load',0,'[]','[\"smart\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:10:53'),(9,'jsonl_loader','jsonl','JSONLinesLoader','每行一个JSON对象','langchain_community.document_loaders.JSONLoader',0,'[{\"name\": \"json_lines\", \"type\": \"boolean\", \"label\": \"JSONL模式\", \"widget\": \"switch\", \"default\": true, \"required\": false, \"placeholder\": \"开启后将按行读取 JSON 数据\"}]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:10:42'),(10,'text_loader_markdown','markdown','TextLoader (Markdown)','保留原始Markdown格式','langchain_community.document_loaders.TextLoader',1,'[{\"name\": \"encoding\", \"type\": \"string\", \"label\": \"文件编码\", \"widget\": \"select\", \"default\": \"utf-8\", \"options\": [{\"desc\": \"通用编码格式\", \"label\": \"UTF-8\", \"value\": \"utf-8\"}, {\"desc\": \"中文简码格式\", \"label\": \"GBK\", \"value\": \"gbk\"}], \"required\": true, \"placeholder\": \"请选择文件编码\"}, {\"name\": \"autodetect_encoding\", \"type\": \"boolean\", \"label\": \"自动检测编码\", \"widget\": \"switch\", \"default\": true, \"required\": false}]','[\"layered\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 09:59:32'),(11,'unstructured_markdown','markdown','UnstructuredMarkdown','支持Markdown单文档、按元素结构识别','langchain_community.document_loaders.UnstructuredMarkdownLoader',1,'[{\"name\": \"mode\", \"type\": \"string\", \"label\": \"加载模式\", \"widget\": \"select\", \"default\": \"single\", \"options\": [{\"label\": \"单文档\", \"value\": \"single\"}, {\"label\": \"按元素\", \"value\": \"elements\"}], \"required\": true}]','[\"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 10:28:38'),(12,'unstructured_xml','xml','UnstructuredXML','Unstructured XML加载器','langchain_community.document_loaders.UnstructuredXMLLoader',0,'[]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:39'),(13,'lxml_etree','xml','lxml','高性能XML解析','lxml.etree.parse',0,'[]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:39'),(14,'beautifulsoup_xml','xml','BeautifulSoup','容错性强的XML解析','bs4.BeautifulSoup',0,'[]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:39'),(15,'text_loader_yaml','yaml','TextLoader (YAML)','文本方式加载YAML','langchain_community.document_loaders.TextLoader',0,'[]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:39'),(16,'pyyaml','yaml','PyYAML','Python标准YAML解析','yaml.safe_load',0,'[]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:39'),(17,'toml_loader','toml','TomlLoader','TOML加载器','langchain_community.document_loaders.TomlLoader',0,'[]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:39'),(18,'tomli','toml','Tomli','Python TOML解析器','tomllib.load',0,'[]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:39'),(19,'text_loader_properties','properties','TextLoader (Properties)','文本方式加载','langchain_community.document_loaders.TextLoader',0,'[]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:39'),(20,'jproperties','properties','jProperties','Java Properties解析','jproperties.Properties',0,'[]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:39'),(21,'text_loader_log','log','TextLoader (Log)','日志加载','langchain_community.document_loaders.TextLoader',0,'[]','[\"smart\", \"simple\", \"token\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:13:18'),(22,'text_loader_env','env','TextLoader (Env)','环境变量加载','langchain_community.document_loaders.TextLoader',0,'[]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:39'),(23,'python_dotenv','env','Python-dotenv','Dotenv解析','dotenv.dotenv_values',0,'[]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:39'),(24,'pymupdf_loader','pdf','PyMuPDF','快速PDF加载器','langchain_community.document_loaders.PyMuPDFLoader',1,'[{\"name\": \"extract_images\", \"type\": \"boolean\", \"label\": \"提取图片\", \"widget\": \"switch\", \"default\": false, \"required\": false, \"placeholder\": \"开启后将解析并提取文档中的图片内容\"}]','[\"smart\", \"simple\", \"token\", \"semantic\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:13:18'),(25,'pdfplumber_loader','pdf','PDFPlumber','高精度PDF解析','pdfplumber.open',0,'[]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:39'),(26,'pypdf2_loader','pdf','PyPDF2','纯Python PDF解析','PyPDF2.PdfReader',0,'[]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-19 07:41:19','2025-12-19 08:12:39'),(27,'pdfminer_loader','pdf','PDFMiner','详细布局分析','pdfminer.high_level.extract_text',0,'[]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:39'),(28,'unstructured_pdf','pdf','UnstructuredPDF','智能PDF结构识别','langchain_community.document_loaders.UnstructuredPDFLoader',0,'[{\"name\": \"mode\", \"type\": \"string\", \"label\": \"加载模式\", \"widget\": \"select\", \"default\": \"elements\", \"options\": [{\"desc\": \"按元素模式加载\", \"label\": \"elements\", \"value\": \"elements\"}], \"required\": true, \"placeholder\": \"请选择加载模式\"}]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:39'),(29,'unstructured_rtf','rtf','UnstructuredRTF','Unstructured RTF加载','langchain_community.document_loaders.UnstructuredRTFLoader',0,'[]','[\"smart\", \"simple\", \"token\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:13:18'),(30,'striprtf','rtf','striprtf','轻量级RTF转文本','striprtf.rtf_to_text',0,'[]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:39'),(31,'docx2txt_loader','docx','Docx2txt','快速Word转文本','langchain_community.document_loaders.Docx2txtLoader',0,'[]','[\"smart\", \"simple\", \"token\", \"semantic\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:13:18'),(32,'python_docx','docx','Python-docx','完整Word解析','docx.Document',0,'[]','[\"smart\", \"simple\", \"semantic\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:13:18'),(33,'unstructured_word','docx','UnstructuredWord','智能Word结构识别','langchain_community.document_loaders.UnstructuredWordDocumentLoader',0,'[]','[\"smart\", \"simple\", \"semantic\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:13:18'),(34,'unstructured_pptx','pptx','UnstructuredPowerPoint','智能PPT结构识别','langchain_community.document_loaders.UnstructuredPowerPointLoader',0,'[]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:39'),(35,'python_pptx','pptx','Python-pptx','完整PPT解析','pptx.Presentation',0,'[]','[\"smart\", \"simple\", \"no_chunk\"]','2025-12-18 08:47:48','2025-12-19 08:12:39');

--
-- Table structure for table `embedding_models`
--

DROP TABLE IF EXISTS `embedding_models`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8 */;
CREATE TABLE `embedding_models` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `provider` varchar(64) NOT NULL COMMENT '供应商标识',
  `provider_display_name` varchar(128) NOT NULL COMMENT '供应商显示名称',
  `model_name` varchar(128) NOT NULL COMMENT '模型技术名称',
  `model_display_name` varchar(256) NOT NULL COMMENT '模型显示名称',
  `is_local` tinyint(4) NOT NULL DEFAULT '1' COMMENT '是否本地模型（本地模型需要下载模型到本地）',
  `description` text COMMENT '模型描述',
  `dimensions` json NOT NULL COMMENT '支持的维度列表 (JSON数组, 第一个值为默认值)',
  `max_input_length` int(11) DEFAULT NULL COMMENT '最大输入长度 (Tokens)',
  `is_enabled` tinyint(1) DEFAULT '1' COMMENT '是否启用: 1-启用, 0-禁用',
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_provider_model` (`provider`,`model_name`)
) ENGINE=InnoDB AUTO_INCREMENT=27 DEFAULT CHARSET=utf8mb4 COMMENT='嵌入模型配置表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `embedding_models`
--

INSERT INTO `embedding_models` VALUES (1,'OpenAI','OpenAI','text-embedding-3-large','text-embedding-3-large',0,'OpenAI最新大模型，最高3072维，支持Matryoshka降维','[3072, 1536, 1024, 512, 256]',8191,0,'2025-12-23 10:45:27','2025-12-23 10:56:09'),(2,'OpenAI','OpenAI','text-embedding-3-small','text-embedding-3-small',0,'OpenAI高效小模型，1536维，性价比高','[1536, 512]',8191,0,'2025-12-23 10:45:27','2025-12-23 10:56:09'),(3,'OpenAI','OpenAI','text-embedding-ada-002','text-embedding-ada-002',0,'OpenAI经典模型，1536维','[1536]',8191,0,'2025-12-23 10:45:27','2025-12-23 10:56:09'),(4,'Alibaba_Cloud','阿里云','text-embedding-v4','GTE Text Embedding v4',0,'最新旗舰Qwen3内核，支持8k+长文，支持全动态维度(64-2048)','[1024, 2048, 1536, 768, 512, 256, 128, 64]',8192,1,'2025-12-23 10:45:27','2025-12-24 01:33:52'),(5,'Alibaba_Cloud','阿里云','text-embedding-v3','GTE Text Embedding v3',0,'支持Matryoshka动态维度(64-1024)；支持50+主流语种','[1024, 768, 512, 256, 128, 64]',8192,1,'2025-12-23 10:45:27','2025-12-24 01:33:52'),(6,'Alibaba_Cloud','阿里云','text-embedding-v2','GTE Text Embedding v2',0,'经典平衡模型，10语种','[1536]',2048,1,'2025-12-23 10:45:27','2025-12-24 01:33:52'),(7,'Alibaba_Cloud','阿里云','text-embedding-v1','GTE Text Embedding v1',0,'基础款模型','[1536]',2048,1,'2025-12-23 10:45:27','2025-12-24 01:33:52'),(8,'Alibaba_Cloud','阿里云','text-embedding-async-v2','GTE Text Embedding Async v2',0,'离线异步接口专用，支持 100k tokens 超大上下文','[1536]',100000,1,'2025-12-23 10:45:27','2025-12-24 01:33:52'),(9,'Alibaba_Cloud','阿里云','text-embedding-async-v1','GTE Text Embedding Async v1',0,'离线异步接口基础版','[1536]',2048,1,'2025-12-23 10:45:27','2025-12-24 01:33:52'),(10,'Z.ai','智谱AI (GLM)','embedding-3','Embedding-3',0,'智谱AI最新旗舰，支持高维','[3584]',8192,0,'2025-12-23 10:45:27','2025-12-24 01:34:00'),(11,'Z.ai','智谱AI (GLM)','embedding-2','Embedding-2',0,'第二代稳定版','[1024]',8192,0,'2025-12-23 10:45:27','2025-12-24 01:34:00'),(12,'Baidu','百度','embedding-v1','Embedding v1',0,'文心核心嵌入模型','[384]',2048,0,'2025-12-23 10:45:27','2025-12-24 01:34:30'),(13,'Baidu','百度','bce-embedding-base_v1','BCE Embedding Base v1',0,'跨语言检索基础模型','[768]',512,0,'2025-12-23 10:45:27','2025-12-24 01:34:30'),(14,'Tencent','腾讯','hunyuan-embedding','Hunyuan Embedding',0,'腾讯混元嵌入模型','[1024]',2048,0,'2025-12-23 10:45:27','2025-12-24 01:34:30'),(15,'ByteDance','字节跳动','doubao-embedding','Doubao Embedding',0,'豆包旗舰嵌入模型','[1024]',2048,0,'2025-12-23 10:45:27','2025-12-24 01:34:30'),(16,'MiniMax','MiniMax','embo-01','Embo-01',0,'MiniMax通用嵌入','[1536]',2048,0,'2025-12-23 10:45:27','2025-12-23 10:56:09'),(17,'Moonshot','月之暗面','moonshot-embedding-v1','Moonshot Embedding v1',0,'Kimi嵌入模型','[1536]',2048,0,'2025-12-23 10:45:27','2025-12-24 01:35:07'),(18,'01.AI','零一万物','yi-embedding','Yi Embedding',0,'零一万物嵌入模型','[1024]',2048,0,'2025-12-23 10:45:27','2025-12-24 01:35:07'),(19,'BGE','BGE (BAAI General Embedding)','bge-m3','BGE-M3',1,'多功能(Dense/Sparse/ColBERT)全能模型','[1024]',8192,1,'2025-12-23 10:45:27','2025-12-24 01:35:07'),(20,'BGE','BGE (BAAI General Embedding)','bge-large-en-v1.5','BGE Large English v1.5',1,'BGE英文大模型','[1024]',512,1,'2025-12-23 10:45:27','2025-12-24 01:35:07'),(21,'BGE','BGE (BAAI General Embedding)','bge-large-zh-v1.5','BGE Large Chinese v1.5',1,'BGE中文大模型','[1024]',512,1,'2025-12-23 10:45:27','2025-12-24 01:35:07'),(22,'HuggingFace','HuggingFace','sentence-transformers/all-MiniLM-L6-v2','all-MiniLM-L6-v2',1,'轻量级多语言模型，384维','[384]',256,1,'2025-12-23 10:53:57','2025-12-23 10:53:57'),(23,'HuggingFace','HuggingFace','sentence-transformers/all-MiniLM-L12-v2','all-MiniLM-L12-v2',1,'中等规模通用模型，384维','[384]',256,1,'2025-12-23 10:53:57','2025-12-23 10:53:57'),(24,'HuggingFace','HuggingFace','BAAI/bge-large-en-v1.5','BAAI BGE Large English v1.5',1,'HuggingFace上的BGE英文大模型','[1024]',512,1,'2025-12-23 10:53:57','2025-12-23 10:53:57'),(25,'HuggingFace','HuggingFace','BAAI/bge-large-zh-v1.5','BAAI BGE Large Chinese v1.5',1,'HuggingFace上的BGE中文大模型','[1024]',512,1,'2025-12-23 10:53:57','2025-12-23 10:53:57'),(26,'HuggingFace','HuggingFace','BAAI/bge-m3','BAAI BGE-M3',1,'HuggingFace上的BGE多功能模型','[1024]',8192,1,'2025-12-23 10:53:57','2025-12-23 10:53:57');

--
-- Table structure for table `file_types`
--

DROP TABLE IF EXISTS `file_types`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8 */;
CREATE TABLE `file_types` (
  `id` bigint(20) unsigned NOT NULL AUTO_INCREMENT COMMENT '物理主键',
  `type_code` varchar(50) NOT NULL COMMENT '业务主键',
  `display_name` varchar(100) NOT NULL,
  `extensions` json NOT NULL,
  `sort_order` int(11) DEFAULT '0',
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_type_code` (`type_code`)
) ENGINE=InnoDB AUTO_INCREMENT=17 DEFAULT CHARSET=utf8mb4;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `file_types`
--

INSERT INTO `file_types` VALUES (1,'txt','纯文本文件','[\".txt\"]',1,'2025-12-18 03:18:25','2025-12-18 10:31:01'),(2,'csv','CSV表格文件','[\".csv\"]',2,'2025-12-18 03:18:25','2025-12-18 03:18:25'),(3,'excel','Excel表格文件','[\".xlsx\", \".xls\"]',3,'2025-12-18 03:18:25','2025-12-18 03:18:25'),(4,'json','JSON数据文件','[\".json\"]',4,'2025-12-18 03:18:25','2025-12-18 03:18:25'),(5,'jsonl','JSON Lines文件','[\".jsonl\", \".ndjson\"]',5,'2025-12-18 03:18:25','2025-12-18 03:18:25'),(6,'markdown','Markdown文档','[\".md\", \".markdown\"]',6,'2025-12-18 03:18:25','2025-12-18 03:18:25'),(7,'xml','XML文档','[\".xml\"]',7,'2025-12-18 03:18:25','2025-12-18 03:18:25'),(8,'yaml','YAML配置文件','[\".yaml\", \".yml\"]',8,'2025-12-18 03:18:25','2025-12-18 03:18:25'),(9,'toml','TOML配置文件','[\".toml\"]',9,'2025-12-18 03:18:25','2025-12-18 03:18:25'),(10,'properties','Properties配置文件','[\".properties\"]',10,'2025-12-18 03:18:25','2025-12-18 03:18:25'),(11,'log','日志文件','[\".log\"]',11,'2025-12-18 03:18:25','2025-12-18 03:18:25'),(12,'env','环境变量文件','[\".env\"]',12,'2025-12-18 03:18:25','2025-12-18 03:18:25'),(13,'pdf','PDF文档','[\".pdf\"]',13,'2025-12-18 03:18:25','2025-12-18 03:18:25'),(14,'rtf','富文本格式','[\".rtf\"]',14,'2025-12-18 03:18:25','2025-12-18 03:18:25'),(15,'docx','Word文档','[\".docx\", \".doc\"]',15,'2025-12-18 03:18:25','2025-12-18 03:18:25'),(16,'pptx','PowerPoint演示文稿','[\".pptx\", \".ppt\"]',16,'2025-12-18 03:18:25','2025-12-18 03:18:25');

--
-- Table structure for table `items`
--

DROP TABLE IF EXISTS `items`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8 */;
CREATE TABLE `items` (
  `title` varchar(200) NOT NULL,
  `description` varchar(1000) DEFAULT NULL,
  `is_active` tinyint(1) NOT NULL,
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `owner_id` int(11) DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `owner_id` (`owner_id`),
  KEY `ix_items_title` (`title`),
  CONSTRAINT `items_ibfk_1` FOREIGN KEY (`owner_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `items`
--


--
-- Table structure for table `users`
--

DROP TABLE IF EXISTS `users`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8 */;
CREATE TABLE `users` (
  `username` varchar(50) NOT NULL,
  `email` varchar(100) NOT NULL,
  `full_name` varchar(100) DEFAULT NULL,
  `is_active` tinyint(1) NOT NULL,
  `is_superuser` tinyint(1) NOT NULL,
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `hashed_password` varchar(255) NOT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ix_users_username` (`username`),
  UNIQUE KEY `ix_users_email` (`email`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `users`
--


--
-- Table structure for table `vector_database`
--

DROP TABLE IF EXISTS `vector_database`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8 */;
CREATE TABLE `vector_database` (
  `id` int(11) NOT NULL AUTO_INCREMENT COMMENT '自增主键',
  `provider` varchar(64) NOT NULL COMMENT '供应商标识 (如 Zilliz, Pinecone, Anthropic, Docker)',
  `provider_display_name` varchar(128) NOT NULL COMMENT '供应商显示名称',
  `vector_db_name` varchar(50) NOT NULL COMMENT '数据库标识名 (如 Chroma, Milvus, PGVector)',
  `vector_db_display_name` varchar(100) NOT NULL COMMENT '展示名称',
  `description` text COMMENT '数据库描述信息',
  `is_local` tinyint(1) NOT NULL DEFAULT '1' COMMENT '是否为本地数据库: 0-否, 1-是',
  `parameters` json NOT NULL COMMENT '配置参数元数据，包含widget, type, options等，用于动态渲染UI',
  `enable` tinyint(1) NOT NULL DEFAULT '1' COMMENT '数据库是否启用: 0-禁用, 1-启用',
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_provider_db` (`provider`,`vector_db_name`)
) ENGINE=InnoDB AUTO_INCREMENT=10 DEFAULT CHARSET=utf8mb4 COMMENT='向量数据库配置表';
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `vector_database`
--

INSERT INTO `vector_database` VALUES (1,'Chroma','Chroma Open Source','Chroma','Chroma','开源向量数据库，轻量级易用',1,'[{\"name\": \"dimension\", \"type\": \"number\", \"label\": \"向量维度\", \"widget\": \"select\", \"default\": 768, \"options\": [{\"label\": \"384 (MiniLM)\", \"value\": 384}, {\"label\": \"768 (Base)\", \"value\": 768}, {\"label\": \"1024 (Large)\", \"value\": 1024}, {\"label\": \"1536 (OpenAI)\", \"value\": 1536}], \"required\": true}, {\"name\": \"index_type\", \"type\": \"string\", \"label\": \"索引模式\", \"widget\": \"select\", \"default\": \"hnsw\", \"options\": [{\"label\": \"HNSW (默认)\", \"value\": \"hnsw\"}], \"required\": true}, {\"name\": \"endpoint\", \"type\": \"string\", \"label\": \"访问节点\", \"widget\": \"input\", \"default\": \"\", \"required\": false}, {\"name\": \"api_key\", \"type\": \"string\", \"label\": \"访问凭证\", \"widget\": \"password\", \"default\": \"\", \"required\": false}]',1,'2025-12-23 14:17:47','2025-12-24 01:38:48'),(2,'Meta','Meta AI (Facebook)','FAISS','FAISS','Facebook AI相似度搜索库',1,'[{\"name\": \"dimension\", \"type\": \"number\", \"label\": \"向量维度\", \"widget\": \"select\", \"default\": 768, \"options\": [{\"label\": \"128\", \"value\": 128}, {\"label\": \"512\", \"value\": 512}, {\"label\": \"768\", \"value\": 768}, {\"label\": \"1024\", \"value\": 1024}, {\"label\": \"1536\", \"value\": 1536}, {\"label\": \"2048\", \"value\": 2048}], \"required\": true}, {\"name\": \"index_type\", \"type\": \"string\", \"label\": \"索引模式\", \"widget\": \"select\", \"default\": \"Flat\", \"options\": [{\"label\": \"Flat (精确搜索)\", \"value\": \"Flat\"}, {\"label\": \"IVF (倒排索引)\", \"value\": \"IVF\"}, {\"label\": \"HNSW (近似图)\", \"value\": \"HNSW\"}, {\"label\": \"LSH (局部敏感哈希)\", \"value\": \"LSH\"}], \"required\": true}, {\"name\": \"endpoint\", \"type\": \"string\", \"label\": \"访问节点\", \"widget\": \"input\", \"default\": \"\", \"required\": false}, {\"name\": \"api_key\", \"type\": \"string\", \"label\": \"访问凭证\", \"widget\": \"password\", \"default\": \"\", \"required\": false}]',1,'2025-12-23 14:17:47','2025-12-24 01:38:48'),(3,'Zilliz','Zilliz / Milvus','Milvus','Milvus','开源向量数据库，高性能',1,'[{\"name\": \"dimension\", \"type\": \"number\", \"label\": \"向量维度\", \"widget\": \"select\", \"default\": 768, \"options\": [{\"label\": \"768\", \"value\": 768}, {\"label\": \"1024\", \"value\": 1024}, {\"label\": \"1536\", \"value\": 1536}, {\"label\": \"2048\", \"value\": 2048}, {\"label\": \"32768 (最大值)\", \"value\": 32768}], \"required\": true}, {\"name\": \"index_type\", \"type\": \"string\", \"label\": \"索引模式\", \"widget\": \"select\", \"default\": \"HNSW\", \"options\": [{\"label\": \"FLAT\", \"value\": \"FLAT\"}, {\"label\": \"IVF_FLAT\", \"value\": \"IVF_FLAT\"}, {\"label\": \"IVF_SQ8\", \"value\": \"IVF_SQ8\"}, {\"label\": \"HNSW\", \"value\": \"HNSW\"}, {\"label\": \"DISKANN (磁盘索引)\", \"value\": \"DISKANN\"}], \"required\": true}, {\"name\": \"endpoint\", \"type\": \"string\", \"label\": \"访问节点\", \"widget\": \"input\", \"default\": \"\", \"required\": false}, {\"name\": \"api_key\", \"type\": \"string\", \"label\": \"访问凭证\", \"widget\": \"password\", \"default\": \"\", \"required\": false}]',1,'2025-12-23 14:17:47','2025-12-23 14:17:47'),(4,'Qdrant','Qdrant Open Source','Qdrant','Qdrant','高性能向量搜索引擎',1,'[{\"name\": \"dimension\", \"type\": \"number\", \"label\": \"向量维度\", \"widget\": \"select\", \"default\": 1536, \"options\": [{\"label\": \"768\", \"value\": 768}, {\"label\": \"1024\", \"value\": 1024}, {\"label\": \"1536\", \"value\": 1536}, {\"label\": \"3072\", \"value\": 3072}, {\"label\": \"65535 (最大值)\", \"value\": 65535}], \"required\": true}, {\"name\": \"index_type\", \"type\": \"string\", \"label\": \"索引模式\", \"widget\": \"select\", \"default\": \"hnsw\", \"options\": [{\"label\": \"HNSW (默认)\", \"value\": \"hnsw\"}, {\"label\": \"Plain (无索引)\", \"value\": \"plain\"}], \"required\": true}, {\"name\": \"endpoint\", \"type\": \"string\", \"label\": \"访问节点\", \"widget\": \"input\", \"default\": \"\", \"required\": false}, {\"name\": \"api_key\", \"type\": \"string\", \"label\": \"访问凭证\", \"widget\": \"password\", \"default\": \"\", \"required\": false}]',1,'2025-12-23 14:17:47','2025-12-24 01:38:48'),(5,'Weaviate','Weaviate Open Source','Weaviate','Weaviate','开源向量搜索引擎',1,'[{\"name\": \"dimension\", \"type\": \"number\", \"label\": \"向量维度\", \"widget\": \"select\", \"default\": 1536, \"options\": [{\"label\": \"768\", \"value\": 768}, {\"label\": \"1024\", \"value\": 1024}, {\"label\": \"1536\", \"value\": 1536}], \"required\": true}, {\"name\": \"index_type\", \"type\": \"string\", \"label\": \"索引模式\", \"widget\": \"select\", \"default\": \"hnsw\", \"options\": [{\"label\": \"HNSW\", \"value\": \"hnsw\"}, {\"label\": \"Flat\", \"value\": \"flat\"}], \"required\": true}, {\"name\": \"endpoint\", \"type\": \"string\", \"label\": \"访问节点\", \"widget\": \"input\", \"default\": \"\", \"required\": false}, {\"name\": \"api_key\", \"type\": \"string\", \"label\": \"访问凭证\", \"widget\": \"password\", \"default\": \"\", \"required\": false}]',1,'2025-12-23 14:17:47','2025-12-24 01:38:48'),(6,'Elastic','Elasticsearch / ELK','Elasticsearch','Elasticsearch','分布式搜索和分析引擎',1,'[{\"name\": \"dimension\", \"type\": \"number\", \"label\": \"向量维度\", \"widget\": \"select\", \"default\": 1024, \"options\": [{\"label\": \"768\", \"value\": 768}, {\"label\": \"1024\", \"value\": 1024}, {\"label\": \"1536\", \"value\": 1536}, {\"label\": \"2048\", \"value\": 2048}, {\"label\": \"4096 (常规上限)\", \"value\": 4096}], \"required\": true}, {\"name\": \"index_type\", \"type\": \"string\", \"label\": \"索引模式\", \"widget\": \"select\", \"default\": \"hnsw\", \"options\": [{\"label\": \"HNSW (近似搜索)\", \"value\": \"hnsw\"}, {\"label\": \"Flat (暴力搜索)\", \"value\": \"flat\"}], \"required\": true}, {\"name\": \"endpoint\", \"type\": \"string\", \"label\": \"访问节点\", \"widget\": \"input\", \"default\": \"\", \"required\": false}, {\"name\": \"api_key\", \"type\": \"string\", \"label\": \"访问凭证\", \"widget\": \"password\", \"default\": \"\", \"required\": false}]',1,'2025-12-23 14:17:47','2025-12-24 01:38:48'),(7,'Alibaba','阿里云 (Alibaba Cloud)','DashVector','阿里云 DashVector','全托管向量数据库服务',0,'[{\"name\": \"dimension\", \"type\": \"number\", \"label\": \"向量维度\", \"widget\": \"select\", \"default\": 1536, \"options\": [{\"label\": \"512\", \"value\": 512}, {\"label\": \"768\", \"value\": 768}, {\"label\": \"1024\", \"value\": 1024}, {\"label\": \"1536\", \"value\": 1536}, {\"label\": \"20000 (最大上限)\", \"value\": 20000}], \"required\": true}, {\"name\": \"index_type\", \"type\": \"string\", \"label\": \"索引模式\", \"widget\": \"select\", \"default\": \"hnsw\", \"options\": [{\"label\": \"HNSW (自研优化)\", \"value\": \"hnsw\"}, {\"label\": \"Flat (即时查询)\", \"value\": \"flat\"}], \"required\": true}, {\"name\": \"endpoint\", \"type\": \"string\", \"label\": \"访问节点\", \"widget\": \"input\", \"default\": \"\", \"required\": false}, {\"name\": \"api_key\", \"type\": \"string\", \"label\": \"访问凭证\", \"widget\": \"password\", \"default\": \"\", \"required\": false}]',1,'2025-12-23 14:17:47','2025-12-23 14:31:18'),(8,'Tencent','腾讯云 (Tencent Cloud)','VectorDB','腾讯云 VectorDB','全托管分布式向量数据库',0,'[{\"name\": \"dimension\", \"type\": \"number\", \"label\": \"向量维度\", \"widget\": \"select\", \"default\": 768, \"options\": [{\"label\": \"768\", \"value\": 768}, {\"label\": \"1024\", \"value\": 1024}, {\"label\": \"1536\", \"value\": 1536}, {\"label\": \"16000 (最大上限)\", \"value\": 16000}], \"required\": true}, {\"name\": \"index_type\", \"type\": \"string\", \"label\": \"索引模式\", \"widget\": \"select\", \"default\": \"HNSW\", \"options\": [{\"label\": \"HNSW (高召回)\", \"value\": \"HNSW\"}, {\"label\": \"IVF (高性能)\", \"value\": \"IVF\"}], \"required\": true}, {\"name\": \"endpoint\", \"type\": \"string\", \"label\": \"访问节点\", \"widget\": \"input\", \"default\": \"\", \"required\": false}, {\"name\": \"api_key\", \"type\": \"string\", \"label\": \"访问凭证\", \"widget\": \"password\", \"default\": \"\", \"required\": false}]',1,'2025-12-23 14:17:47','2025-12-24 01:38:48'),(9,'Bytedance','火山引擎 (ByteDance)','VikingDB','火山引擎 VikingDB','大模型专用向量数据库',0,'[{\"name\": \"dimension\", \"type\": \"number\", \"label\": \"向量维度\", \"widget\": \"select\", \"default\": 1024, \"options\": [{\"label\": \"768\", \"value\": 768}, {\"label\": \"1024\", \"value\": 1024}, {\"label\": \"1536\", \"value\": 1536}, {\"label\": \"3072 (最新上限)\", \"value\": 3072}], \"required\": true}, {\"name\": \"index_type\", \"type\": \"string\", \"label\": \"索引模式\", \"widget\": \"select\", \"default\": \"hnsw\", \"options\": [{\"label\": \"HNSW\", \"value\": \"hnsw\"}, {\"label\": \"IVF\", \"value\": \"ivf\"}], \"required\": true}, {\"name\": \"endpoint\", \"type\": \"string\", \"label\": \"访问节点\", \"widget\": \"input\", \"default\": \"\", \"required\": false}, {\"name\": \"api_key\", \"type\": \"string\", \"label\": \"访问凭证\", \"widget\": \"password\", \"default\": \"\", \"required\": false}]',1,'2025-12-23 14:17:47','2025-12-24 01:38:48');
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2025-12-24  9:39:44

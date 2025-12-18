-- ============================================================================
-- 数据库 DDL (v4 - 统一参数定义版)
-- ============================================================================

DROP TABLE IF EXISTS `document_loaders`;

DROP TABLE IF EXISTS `file_types`;

DROP TABLE IF EXISTS `chunking_strategies`;

-- 1. 文件类型表
CREATE TABLE `file_types` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '物理主键',
    `type_code` VARCHAR(50) NOT NULL COMMENT '业务主键',
    `display_name` VARCHAR(100) NOT NULL,
    `extensions` JSON NOT NULL,
    `sort_order` INT DEFAULT 0,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_type_code` (`type_code`)
) ENGINE = InnoD是否B DEFAULT CHARSET = utf8mb4;

-- 2. 文档加载器表 (统一 parameters)
CREATE TABLE `document_loaders` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '物理主键',
  `loader_code` VARCHAR(100) NOT NULL COMMENT '业务主键',
  `file_type_code` VARCHAR(50) NOT NULL COMMENT '逻辑关联 file_types',
  `display_name` VARCHAR(100) NOT NULL,
  `description` VARCHAR(255),
  `class_path` VARCHAR(255) NOT NULL,
  `is_enable` TINYINT(1) DEFAULT 1,

-- [核心修改] 统一参数定义 (Schema + Default Value)
-- 包含 name, label, type, widget, default, options, children 等
`parameters` JSON COMMENT '统一参数定义列表',

  `supported_splitters` JSON COMMENT '支持的切分器ID列表',
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_loader_code` (`loader_code`),
  KEY `idx_file_type` (`file_type_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 3. 分块策略表 (统一 parameters)
CREATE TABLE `chunking_strategies` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '物理主键',
  `strategy_code` VARCHAR(50) NOT NULL COMMENT '业务主键',
  `category` VARCHAR(50),
  `display_name` VARCHAR(100) NOT NULL,
  `icon` VARCHAR(10),
  `description` TEXT,
  `use_cases` JSON,

-- [核心修改] 统一参数定义
`parameters` JSON COMMENT '统一参数定义列表',

  `is_enable` TINYINT(1) DEFAULT 1,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_strategy_code` (`strategy_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
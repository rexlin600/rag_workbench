-- Migration: Add Rerank Score Direction Configuration
-- Date: 2025-01-26
-- Description: Add fields to configure Rerank model score direction and range for normalization

-- Add new columns to rerank_config table
ALTER TABLE `rerank_config`
ADD COLUMN `score_direction` VARCHAR(20) DEFAULT 'higher_better' COMMENT '分数方向: higher_better(越大越好)/lower_better(越小越好)' AFTER `is_enabled`,
ADD COLUMN `score_min` FLOAT DEFAULT 0.0 COMMENT '分数最小值（用于标准化）' AFTER `score_direction`,
ADD COLUMN `score_max` FLOAT DEFAULT 1.0 COMMENT '分数最大值（用于标准化）' AFTER `score_min`;

-- Update existing Rerank models with appropriate score direction
-- All current models (Zhipu AI, Alibaba Cloud, HuggingFace) return similarity scores (higher_b better)
UPDATE `rerank_config` SET
  `score_direction` = 'higher_better',
  `score_min` = 0.0,
  `score_max` = 1.0
WHERE `provider` IN ('Z.ai', 'Alibaba', 'HuggingFace');

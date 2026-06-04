-- 迁移：vector_database 增加 hybrid_support 列
-- 适用：从 v6.1（及更早）升级到 v6.2 引入混合检索能力的现有 graphrag_app 数据库
-- 幂等：使用 ADD COLUMN IF NOT EXISTS；回填已有行的能力声明

ALTER TABLE graphrag.vector_database
    ADD COLUMN IF NOT EXISTS hybrid_support character varying(16) DEFAULT 'none' NOT NULL;

COMMENT ON COLUMN graphrag.vector_database.hybrid_support
    IS '混合检索支持级别: native（原生支持 BM25 + 向量 RRF 融合）| none（不支持，纯向量检索）';

-- 回填：已知支持原生混合的向量库。
-- 仅回填仍为默认 'none' 的行，避免重跑覆盖运维已手动调整的值。
UPDATE graphrag.vector_database
    SET hybrid_support = 'native'
    WHERE provider IN ('Zilliz', 'Alibaba')
      AND hybrid_support = 'none'
      AND deleted_flag = false;

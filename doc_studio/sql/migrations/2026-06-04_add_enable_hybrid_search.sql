-- 迁移：collection_metadata 增加 enable_hybrid_search 列
-- 适用：从 v6.1（及更早）升级到 v6.2 引入混合检索能力的现有 doc_studio 数据库
-- 幂等：使用 ADD COLUMN IF NOT EXISTS

ALTER TABLE platform.collection_metadata
    ADD COLUMN IF NOT EXISTS enable_hybrid_search boolean DEFAULT false NOT NULL;

COMMENT ON COLUMN platform.collection_metadata.enable_hybrid_search
    IS '是否启用 BM25 + 向量 RRF 混合检索（建表时决定，落入库与查询）';

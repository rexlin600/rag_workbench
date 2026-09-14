-- 第一阶段检索方案不再持久化集合级 DF/IDF 统计。
-- 幂等执行，兼容从未创建过该表的环境。
DROP TABLE IF EXISTS public.studio_collection_sparse_stats CASCADE;

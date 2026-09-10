export const METRIC_KEYS = [
  'avg_faithfulness', 'avg_answer_relevancy',
  'avg_context_precision', 'avg_context_recall', 'avg_answer_correctness',
] as const

export const METRIC_LABELS = [
  'Faithfulness', 'Answer Relevancy', 'Context Precision', 'Context Recall', 'Answer Correctness',
]

export const METRIC_LABELS_CN = ['忠实度', '答案相关性', '上下文精确率', '上下文召回率', '答案正确性']

export const METRIC_COLORS = ['#6366f1', '#10b981', '#f59e0b', '#ef4444', '#3b82f6']

export const fmtTime = (s: string) => s.replace('T', ' ').slice(0, 16)

export const statusLabel = (s: string) =>
  ({ pending: '等待中', running: '运行中', done: '已完成', failed: '失败' }[s] ?? s)

<template>
  <div class="eval-history-page">
    <div class="eval-history">
      <section class="eval-header card">
        <h1 class="eval-title">评估历史</h1>
        <p class="eval-subtitle">
          追踪每次迭代后的质量指标变化，支持批次对比，并复用系统内已有的知识库与模型配置创建评估任务。
        </p>
      </section>

      <section class="eval-toolbar card">
        <input
          v-model="filterCollection"
          class="filter-input"
          placeholder="按知识库名称筛选..."
          @input="onFilterChange"
        />
        <button class="btn-secondary btn-accent-soft" @click="loadData">刷新</button>
        <button class="btn-primary" @click="showNewTaskDialog = true">新建评估</button>
      </section>

      <!-- Top-level Tabs -->
      <div class="page-tabs">
        <button :class="['page-tab', activePageTab === 'batches' ? 'active' : '']" @click="activePageTab = 'batches'">
          <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="1" y="2" width="14" height="3" rx="1"/><line x1="4" y1="8" x2="12" y2="8"/><line x1="4" y1="11" x2="10" y2="11"/><line x1="4" y1="14" x2="8" y2="14"/></svg>
          评估批次
          <span v-if="selected.size >= 2" class="tab-badge">可对比</span>
        </button>
        <button :class="['page-tab', activePageTab === 'overview' ? 'active' : '']" @click="activePageTab = 'overview'">
          <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="1" y="1" width="6" height="6" rx="1.5"/><rect x="9" y="1" width="6" height="6" rx="1.5"/><rect x="1" y="9" width="6" height="6" rx="1.5"/><rect x="9" y="9" width="6" height="6" rx="1.5"/></svg>
          指标趋势
        </button>
      </div>

      <!-- Tab: 指标趋势 -->
      <template v-if="activePageTab === 'overview'">
        <div class="charts-row">
          <!-- Chart A: RAG 质量指标趋势 (0~1) -->
          <section class="card chart-card">
            <div class="card-header">
              <span class="card-title">RAG 质量指标趋势</span>
              <div class="chart-legend">
                <span v-for="s in ragSeries" :key="s.metricKey" class="legend-item" :class="{ 'legend-zero': s.allZero }">
                  <span class="legend-dot" :style="{ background: s.color }" />
                  {{ s.label }}
                </span>
              </div>
            </div>
            <div class="chart-area">
              <svg v-if="recentTrend.length >= 1" :viewBox="`0 0 ${CHART_W} ${CHART_H}`" class="trend-svg">
                <line v-for="line in ragYGrid" :key="line.val" :x1="PADDING_L" :y1="line.py" :x2="CHART_W - PADDING_R" :y2="line.py" class="grid-line" />
                <text v-for="line in ragYGrid" :key="`yl-${line.val}`" :x="PADDING_L - 6" :y="line.py + 4" class="axis-label" text-anchor="end">{{ line.val.toFixed(1) }}</text>

                <template v-for="s in ragSeries" :key="s.metricKey">
                  <line
                    v-if="getTrendBaselineValue(s.metricKey) != null"
                    :x1="PADDING_L"
                    :y1="ragBaselineY(getTrendBaselineValue(s.metricKey))"
                    :x2="CHART_W - PADDING_R"
                    :y2="ragBaselineY(getTrendBaselineValue(s.metricKey))"
                    class="baseline-line"
                  />
                  <polyline :points="s.linePoints" class="trend-line" :class="{ 'trend-line-zero': s.allZero }" fill="none" :stroke="s.color" />
                  <circle v-for="(dot, di) in s.dots" :key="`${s.metricKey}-${di}`" :cx="dot.x" :cy="dot.y" r="1.5" class="trend-dot" :style="{ fill: s.color }" @mouseenter="hoveredPoint = { ...dot, metricKey: s.metricKey }" @mouseleave="hoveredPoint = null" />
                </template>

                <text v-for="(tick, i) in xTickLabels" :key="`xt-${i}`" :x="tick.x" :y="CHART_H - PADDING_B + 16" class="axis-label" text-anchor="middle">{{ tick.label }}</text>

                <g v-if="hoveredPoint && !hoveredPoint.isLatency">
                  <rect :x="hoveredPoint.x + 6" :y="hoveredPoint.y - 18" :width="Math.max(230, (hoveredTooltipText.length + 6) * 6)" height="16" rx="3" class="tooltip-bg" />
                  <text :x="hoveredPoint.x + 10" :y="hoveredPoint.y - 7" class="tooltip-text">{{ hoveredTooltipText }}</text>
                </g>
              </svg>
              <div v-else class="chart-empty">暂无评估数据</div>
            </div>
          </section>

          <!-- Chart B: 响应延迟趋势 -->
          <section class="card chart-card">
            <div class="card-header">
              <span class="card-title">响应延迟趋势</span>
              <div class="chart-legend">
                <span class="legend-item">
                  <span class="legend-dot" :style="{ background: getMetricColor('avg_latency_s') }" />
                  延迟(s)
                </span>
              </div>
            </div>
            <div class="chart-area">
              <svg v-if="recentTrend.length >= 1" :viewBox="`0 0 ${CHART_W} ${CHART_H}`" class="trend-svg">
                <line v-for="line in latencyYGrid" :key="line.val" :x1="PADDING_L" :y1="line.py" :x2="CHART_W - PADDING_R" :y2="line.py" class="grid-line" />
                <text v-for="line in latencyYGrid" :key="`yl-${line.val}`" :x="PADDING_L - 6" :y="line.py + 4" class="axis-label" text-anchor="end">{{ line.val.toFixed(1) }}</text>

                <line
                  v-if="getTrendBaselineValue('avg_latency_s') != null"
                  :x1="PADDING_L"
                  :y1="latencyBaselineY(getTrendBaselineValue('avg_latency_s'))"
                  :x2="CHART_W - PADDING_R"
                  :y2="latencyBaselineY(getTrendBaselineValue('avg_latency_s'))"
                  class="baseline-line"
                />
                <polyline :points="latencySeries.linePoints" class="trend-line" fill="none" :stroke="getMetricColor('avg_latency_s')" />
                <template v-for="(dot, di) in latencySeries.dots" :key="`lat-${di}`">
                  <circle :cx="dot.x" :cy="dot.y" r="1.5" class="trend-dot" :style="{ fill: getMetricColor('avg_latency_s') }" @mouseenter="hoveredPoint = { ...dot, metricKey: 'avg_latency_s', isLatency: true }" @mouseleave="hoveredPoint = null" />
                  <text :x="dot.x" :y="dot.y - 6" class="dot-label" text-anchor="middle">{{ dot.val?.toFixed(1) }}s</text>
                </template>

                <text v-for="(tick, i) in xTickLabels" :key="`xt-${i}`" :x="tick.x" :y="CHART_H - PADDING_B + 16" class="axis-label" text-anchor="middle">{{ tick.label }}</text>

                <g v-if="hoveredPoint && hoveredPoint.isLatency">
                  <rect :x="hoveredPoint.x + 6" :y="hoveredPoint.y - 18" :width="Math.max(220, (hoveredTooltipText.length + 6) * 6)" height="16" rx="3" class="tooltip-bg" />
                  <text :x="hoveredPoint.x + 10" :y="hoveredPoint.y - 7" class="tooltip-text">{{ hoveredTooltipText }}</text>
                </g>
              </svg>
              <div v-else class="chart-empty">暂无评估数据</div>
            </div>
          </section>
        </div>
      </template>

      <!-- Tab: 评估批次 -->
      <template v-if="activePageTab === 'batches'">
      <section class="card">
        <div class="card-header">
          <span class="card-title">评估批次（最新 {{ runs.length }} 条）</span>
        </div>

        <div v-if="loading" class="loading">加载中...</div>
        <div v-else class="table-scroll">
          <table class="eval-table">
            <thead>
              <tr>
                <th class="col-check"></th>
                <th>批次名称</th>
                <th>知识库</th>
                <th>数据集</th>
                <th>抽样</th>
                <th>
                  样本
                  <span
                    class="th-tip"
                    tabindex="0"
                    role="note"
                    aria-label="抽样数 / 候选总数"
                    @mouseenter="showHeaderTip('抽样数 / 候选总数', $event)"
                    @mouseleave="hideHeaderTip"
                    @focus="showHeaderTip('抽样数 / 候选总数', $event)"
                    @blur="hideHeaderTip"
                  >?</span>
                </th>
                <th>
                  题数
                  <span
                    class="th-tip"
                    tabindex="0"
                    role="note"
                    aria-label="成功题数（无error）/ 创建任务时固定的评估总题数"
                    @mouseenter="showHeaderTip('成功题数（无error）/ 创建任务时固定的评估总题数', $event)"
                    @mouseleave="hideHeaderTip"
                    @focus="showHeaderTip('成功题数（无error）/ 创建任务时固定的评估总题数', $event)"
                    @blur="hideHeaderTip"
                  >?</span>
                </th>
                <th>上下文召回</th>
                <th>命中率<br><span class="th-label-sub">无LLM</span></th>
                <th>MRR<br><span class="th-label-sub">无LLM</span></th>
                <th>ROUGE-L<br><span class="th-label-sub">无LLM</span></th>
                <th>答案F1<br><span class="th-label-sub">无LLM</span></th>
                <th>答案相关性<br><span class="th-label-sub">RAGAS</span></th>
                <th>忠实度<br><span class="th-label-sub">RAGAS</span></th>
                <th>上下文精度<br><span class="th-label-sub">RAGAS</span></th>
                <th>延迟(s)</th>
                <th>时间</th>
                <th class="col-action"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="runs.length === 0">
                <td colspan="18" style="text-align: center; padding: 40px; color: #999;">暂无评估记录</td>
              </tr>
              <template v-for="run in runs" :key="run.id">
                <tr :class="['run-row', selected.has(run.id) ? 'selected' : '']" @click="toggleSelect(run.id)">
                  <td class="col-check">
                    <input type="checkbox" :checked="selected.has(run.id)" @click.stop="toggleSelect(run.id)" />
                  </td>
                  <td>
                    <div class="run-name">{{ run.name }}</div>
                    <div v-if="run.notes" class="run-notes">{{ run.notes }}</div>
                    <div v-if="run.is_baseline" class="baseline-badge">当前基线</div>
                  </td>
                  <td class="mono">{{ run.collection_name }}</td>
                  <td class="mono">{{ run.eval_set_name || '-' }}</td>
                  <td>
                    <div class="run-sampling">
                      <div class="run-sampling-mode">{{ formatSampleStrategy(run.sample_strategy) }}</div>
                      <div class="run-sampling-categories mono">{{ formatSamplingCategories(run.sample_strategy, run.selected_categories_text) }}</div>
                    </div>
                  </td>
                  <td>{{ run.sample_size }}/{{ run.total_candidates }}</td>
                  <td>{{ run.success_count }}/{{ run.total_questions }}</td>
                  <td>
                    <div class="metric-value-cell">
                      <span>{{ fmt(getRunContextRecallValue(run)) }}</span>
                      <span class="metric-source-badge">{{ getContextRecallMethodLabel(run) }}</span>
                    </div>
                  </td>
                  <td>
                    <div class="metric-value-cell">
                      <span>{{ fmt(run.avg_context_hit_rate) }}</span>
                      <span class="metric-source-badge">无LLM</span>
                    </div>
                  </td>
                  <td>
                    <div class="metric-value-cell">
                      <span>{{ fmt(run.avg_mrr) }}</span>
                      <span class="metric-source-badge">无LLM</span>
                    </div>
                  </td>
                  <td>
                    <div class="metric-value-cell">
                      <span>{{ fmt(run.avg_rouge_l) }}</span>
                      <span class="metric-source-badge">无LLM</span>
                    </div>
                  </td>
                  <td>
                    <div class="metric-value-cell">
                      <span>{{ fmt(run.avg_answer_f1) }}</span>
                      <span class="metric-source-badge">无LLM</span>
                    </div>
                  </td>
                  <td>
                    <div class="metric-value-cell">
                      <span>{{ fmt(run.avg_answer_relevance) }}</span>
                      <span class="metric-source-badge">RAGAS</span>
                    </div>
                  </td>
                  <td>
                    <div class="metric-value-cell">
                      <span>{{ fmt(run.avg_faithfulness) }}</span>
                      <span class="metric-source-badge">RAGAS</span>
                    </div>
                  </td>
                  <td>
                    <div class="metric-value-cell">
                      <span>{{ fmt(run.avg_context_precision) }}</span>
                      <span class="metric-source-badge">RAGAS</span>
                    </div>
                  </td>
                  <td>
                    <div class="metric-value-cell">
                      <span>{{ run.avg_latency_s.toFixed(2) }}</span>
                      <span class="metric-source-badge">{{ getMetricMethodLabel('avg_latency_s') }}</span>
                    </div>
                  </td>
                  <td class="mono">{{ fmtDate(run.created_at) }}</td>
                  <td class="col-action">
                    <button class="btn-text" @click.stop="toggleExpand(run.id)">
                      {{ expanded.has(run.id) ? '收起' : '展开' }}
                    </button>
                    <button class="btn-text" @click.stop="handleSetBaseline(run.id)" :disabled="run.is_baseline">
                      {{ run.is_baseline ? '已设基线' : '设为基线' }}
                    </button>
                    <button class="btn-delete" @click.stop="requestDeleteRun(run.id)">删除</button>
                  </td>
                </tr>
                <tr v-if="expanded.has(run.id)" class="detail-row">
                  <td colspan="15">
                    <div class="detail-panel">
                      <div v-if="!resultMap[run.id]" class="loading">加载题目结果...</div>
                      <template v-else>
                        <table class="result-table">
                          <thead>
                            <tr>
                              <th>题目</th>
                              <th>分类</th>
                              <th>
                                上下文召回
                                <span class="metric-source-badge">{{ getContextRecallMethodLabel(run) }}</span>
                                <span
                                  class="th-tip"
                                  tabindex="0"
                                  role="note"
                                  @mouseenter="showMetricTip('avg_context_recall', $event)"
                                  @mouseleave="hideHeaderTip"
                                  @focus="showMetricTip('avg_context_recall', $event)"
                                  @blur="hideHeaderTip"
                                >?</span>
                              </th>
                              <th>
                                命中率
                                <span class="metric-source-badge">无LLM</span>
                                <span class="th-tip" tabindex="0" role="note" @mouseenter="showMetricTip('avg_context_hit_rate', $event)" @mouseleave="hideHeaderTip" @focus="showMetricTip('avg_context_hit_rate', $event)" @blur="hideHeaderTip">?</span>
                              </th>
                              <th>
                                MRR
                                <span class="metric-source-badge">无LLM</span>
                                <span class="th-tip" tabindex="0" role="note" @mouseenter="showMetricTip('avg_mrr', $event)" @mouseleave="hideHeaderTip" @focus="showMetricTip('avg_mrr', $event)" @blur="hideHeaderTip">?</span>
                              </th>
                              <th>
                                NDCG@5
                                <span class="metric-source-badge">无LLM</span>
                                <span class="th-tip" tabindex="0" role="note" @mouseenter="showMetricTip('avg_ndcg', $event)" @mouseleave="hideHeaderTip" @focus="showMetricTip('avg_ndcg', $event)" @blur="hideHeaderTip">?</span>
                              </th>
                              <th>
                                MAP
                                <span class="metric-source-badge">ranx</span>
                                <span class="th-tip" tabindex="0" role="note" @mouseenter="showMetricTip('avg_map', $event)" @mouseleave="hideHeaderTip" @focus="showMetricTip('avg_map', $event)" @blur="hideHeaderTip">?</span>
                              </th>
                              <th>
                                Recall@5
                                <span class="metric-source-badge">ranx</span>
                                <span class="th-tip" tabindex="0" role="note" @mouseenter="showMetricTip('avg_recall_at_k', $event)" @mouseleave="hideHeaderTip" @focus="showMetricTip('avg_recall_at_k', $event)" @blur="hideHeaderTip">?</span>
                              </th>
                              <th>
                                Hits@1
                                <span class="metric-source-badge">ranx</span>
                                <span class="th-tip" tabindex="0" role="note" @mouseenter="showMetricTip('avg_hits_at_k', $event)" @mouseleave="hideHeaderTip" @focus="showMetricTip('avg_hits_at_k', $event)" @blur="hideHeaderTip">?</span>
                              </th>
                              <th>
                                ROUGE-L
                                <span class="metric-source-badge">无LLM</span>
                                <span class="th-tip" tabindex="0" role="note" @mouseenter="showMetricTip('avg_rouge_l', $event)" @mouseleave="hideHeaderTip" @focus="showMetricTip('avg_rouge_l', $event)" @blur="hideHeaderTip">?</span>
                              </th>
                              <th>
                                BLEU-1
                                <span class="metric-source-badge">无LLM</span>
                                <span class="th-tip" tabindex="0" role="note" @mouseenter="showMetricTip('avg_bleu', $event)" @mouseleave="hideHeaderTip" @focus="showMetricTip('avg_bleu', $event)" @blur="hideHeaderTip">?</span>
                              </th>
                              <th>
                                答案F1
                                <span class="metric-source-badge">无LLM</span>
                                <span class="th-tip" tabindex="0" role="note" @mouseenter="showMetricTip('avg_answer_f1', $event)" @mouseleave="hideHeaderTip" @focus="showMetricTip('avg_answer_f1', $event)" @blur="hideHeaderTip">?</span>
                              </th>
                              <th>答案相关性 <span class="metric-source-badge">RAGAS</span></th>
                              <th>忠实度 <span class="metric-source-badge">RAGAS</span></th>
                              <th>上下文精度 <span class="metric-source-badge">RAGAS</span></th>
                              <th>延迟 <span class="metric-source-badge">{{ getMetricMethodLabel('latency_s') }}</span></th>
                              <th>错误</th>
                            </tr>
                          </thead>
                          <tbody>
                            <tr v-for="result in resultMap[run.id]" :key="result.id">
                              <td class="q-cell" :title="result.question">{{ truncate(result.question, 40) }}</td>
                              <td>{{ result.category }}</td>
                              <td>
                                {{ fmt(getResultContextRecallValue(result)) }}
                                <span v-if="getResultContextRecallDelta(result) != null" :class="(getResultContextRecallDelta(result) ?? 0) > 0 ? 'diff-pos' : 'diff-neg'">
                                  ({{ (getResultContextRecallDelta(result) ?? 0) > 0 ? '+' : '' }}{{ (getResultContextRecallDelta(result) ?? 0).toFixed(3) }})
                                </span>
                              </td>
                              <td>
                                {{ fmt(result.context_hit_rate) }}
                                <span v-if="result.metric_deltas?.context_hit_rate" :class="result.metric_deltas.context_hit_rate > 0 ? 'diff-pos' : 'diff-neg'">
                                  ({{ result.metric_deltas.context_hit_rate > 0 ? '+' : '' }}{{ result.metric_deltas.context_hit_rate.toFixed(3) }})
                                </span>
                              </td>
                              <td>
                                {{ fmt(result.mrr) }}
                                <span v-if="result.metric_deltas?.mrr" :class="result.metric_deltas.mrr > 0 ? 'diff-pos' : 'diff-neg'">
                                  ({{ result.metric_deltas.mrr > 0 ? '+' : '' }}{{ result.metric_deltas.mrr.toFixed(3) }})
                                </span>
                              </td>
                              <td>
                                {{ fmt(result.ndcg) }}
                                <span v-if="result.metric_deltas?.ndcg" :class="result.metric_deltas.ndcg > 0 ? 'diff-pos' : 'diff-neg'">
                                  ({{ result.metric_deltas.ndcg > 0 ? '+' : '' }}{{ result.metric_deltas.ndcg.toFixed(3) }})
                                </span>
                              </td>
                              <td>
                                {{ fmt(result.map_score) }}
                                <span v-if="result.metric_deltas?.map_score" :class="result.metric_deltas.map_score > 0 ? 'diff-pos' : 'diff-neg'">
                                  ({{ result.metric_deltas.map_score > 0 ? '+' : '' }}{{ result.metric_deltas.map_score.toFixed(3) }})
                                </span>
                              </td>
                              <td>
                                {{ fmt(result.recall_at_k) }}
                                <span v-if="result.metric_deltas?.recall_at_k" :class="result.metric_deltas.recall_at_k > 0 ? 'diff-pos' : 'diff-neg'">
                                  ({{ result.metric_deltas.recall_at_k > 0 ? '+' : '' }}{{ result.metric_deltas.recall_at_k.toFixed(3) }})
                                </span>
                              </td>
                              <td>
                                {{ fmt(result.hits_at_k) }}
                                <span v-if="result.metric_deltas?.hits_at_k" :class="result.metric_deltas.hits_at_k > 0 ? 'diff-pos' : 'diff-neg'">
                                  ({{ result.metric_deltas.hits_at_k > 0 ? '+' : '' }}{{ result.metric_deltas.hits_at_k.toFixed(3) }})
                                </span>
                              </td>
                              <td>
                                {{ fmt(result.rouge_l) }}
                                <span v-if="result.metric_deltas?.rouge_l" :class="result.metric_deltas.rouge_l > 0 ? 'diff-pos' : 'diff-neg'">
                                  ({{ result.metric_deltas.rouge_l > 0 ? '+' : '' }}{{ result.metric_deltas.rouge_l.toFixed(3) }})
                                </span>
                              </td>
                              <td>
                                {{ fmt(result.bleu) }}
                                <span v-if="result.metric_deltas?.bleu" :class="result.metric_deltas.bleu > 0 ? 'diff-pos' : 'diff-neg'">
                                  ({{ result.metric_deltas.bleu > 0 ? '+' : '' }}{{ result.metric_deltas.bleu.toFixed(3) }})
                                </span>
                              </td>
                              <td>
                                {{ fmt(result.answer_f1) }}
                                <span v-if="result.metric_deltas?.answer_f1" :class="result.metric_deltas.answer_f1 > 0 ? 'diff-pos' : 'diff-neg'">
                                  ({{ result.metric_deltas.answer_f1 > 0 ? '+' : '' }}{{ result.metric_deltas.answer_f1.toFixed(3) }})
                                </span>
                              </td>
                              <td>
                                {{ fmt(result.answer_relevance) }}
                                <span v-if="result.metric_deltas?.answer_relevance" :class="result.metric_deltas.answer_relevance > 0 ? 'diff-pos' : 'diff-neg'">
                                  ({{ result.metric_deltas.answer_relevance > 0 ? '+' : '' }}{{ result.metric_deltas.answer_relevance.toFixed(3) }})
                                </span>
                              </td>
                              <td>
                                {{ fmt(result.faithfulness) }}
                                <span v-if="result.metric_deltas?.faithfulness" :class="result.metric_deltas.faithfulness > 0 ? 'diff-pos' : 'diff-neg'">
                                  ({{ result.metric_deltas.faithfulness > 0 ? '+' : '' }}{{ result.metric_deltas.faithfulness.toFixed(3) }})
                                </span>
                              </td>
                              <td>
                                {{ fmt(result.context_precision) }}
                                <span v-if="result.metric_deltas?.context_precision" :class="result.metric_deltas.context_precision > 0 ? 'diff-pos' : 'diff-neg'">
                                  ({{ result.metric_deltas.context_precision > 0 ? '+' : '' }}{{ result.metric_deltas.context_precision.toFixed(3) }})
                                </span>
                              </td>
                              <td>
                                {{ result.latency_s?.toFixed(2) ?? '-' }}s
                                <span v-if="result.metric_deltas?.latency_s" :class="result.metric_deltas.latency_s < 0 ? 'diff-pos' : 'diff-neg'">
                                  ({{ result.metric_deltas.latency_s > 0 ? '+' : '' }}{{ result.metric_deltas.latency_s.toFixed(2) }}s)
                                </span>
                              </td>
                              <td class="error-cell">{{ result.error ?? '-' }}</td>
                            </tr>
                          </tbody>
                        </table>
                        <div v-if="resultPagination[run.id] && resultPagination[run.id].total > 20" class="pagination mini">
                          <button :disabled="resultPagination[run.id].page <= 1" @click="loadResults(run.id, resultPagination[run.id].page - 1)">上一页</button>
                          <span>{{ resultPagination[run.id].page }} / {{ Math.ceil(resultPagination[run.id].total / 20) }}</span>
                          <button :disabled="resultPagination[run.id].page >= Math.ceil(resultPagination[run.id].total / 20)" @click="loadResults(run.id, resultPagination[run.id].page + 1)">下一页</button>
                        </div>
                      </template>
                    </div>
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>

        <div v-if="total > pageSize" class="pagination">
          <button :disabled="page <= 1" @click="page--; loadRuns()">上一页</button>
          <span>第 {{ page }} 页 / 共 {{ Math.ceil(total / pageSize) }} 页</span>
          <button :disabled="page >= Math.ceil(total / pageSize)" @click="page++; loadRuns()">下一页</button>
        </div>
      </section>

      <section class="card">
        <div class="card-header">
          <span class="card-title">雷达图{{ compareRuns.length >= 2 ? ` · ${compareRuns.length} 批次对比` : '' }}</span>
        </div>

        <div class="radar-container">
          <svg :viewBox="`0 0 ${RADAR_SIZE} ${RADAR_SIZE}`" class="radar-svg">
            <polygon v-for="level in [0.2, 0.4, 0.6, 0.8, 1]" :key="level" :points="radarPolygon(level)" class="radar-grid" />
            <line
              v-for="(axis, index) in radarAxes"
              :key="index"
              :x1="RADAR_CX"
              :y1="RADAR_CY"
              :x2="axis.x"
              :y2="axis.y"
              class="radar-axis"
            />
            <g
              v-for="(axis, index) in radarAxes"
              :key="`axis-${index}`"
            >
              <text
                :x="axis.lx"
                :y="axis.ly"
                class="radar-label"
                :style="{ fill: getMetricColor(radarMetrics[index].key) }"
                text-anchor="middle"
              >
                {{ axis.label }}
              </text>
              <text
                :x="axis.lx"
                :y="axis.ly + 14"
                class="radar-max-label"
                text-anchor="middle"
              >
                {{ axis.maxLabel }}
              </text>
            </g>
            <polygon
              v-for="(run, ri) in compareRuns"
              :key="`poly-${ri}`"
              :points="radarDataPolygon(run)"
              class="radar-data"
              :style="{ fill: RADAR_RUN_COLORS[ri] + '22', stroke: RADAR_RUN_COLORS[ri] }"
            />
            <g v-for="(run, ri) in compareRuns" :key="`leg-${ri}`">
              <rect :x="10" :y="10 + ri * 16" width="12" height="12" :style="{ fill: RADAR_RUN_COLORS[ri] }" />
              <text :x="26" :y="20 + ri * 16" class="legend-text">{{ run.name }}</text>
            </g>
          </svg>

          <div class="diff-table">
            <table>
              <thead>
                <tr>
                  <th>指标</th>
                  <th v-for="(run, ri) in compareRuns" :key="`th-${ri}`">
                    {{ run.name }}
                    <span v-if="ri === 0" class="run-order-tag">旧</span>
                    <span v-else-if="ri === compareRuns.length - 1 && compareRuns.length > 1" class="run-order-tag">新</span>
                  </th>
                  <template v-if="compareRuns.length === 2">
                    <th>变化</th>
                    <th>比例</th>
                  </template>
                </tr>
              </thead>
              <tbody>
                <tr v-for="metric in radarMetrics" :key="metric.key">
                  <td :style="{ color: getMetricColor(metric.key), fontWeight: 600 }">
                    <div class="metric-name-cell">
                      <span>{{ metric.label }}</span>
                      <span
                        class="th-tip"
                        tabindex="0"
                        role="note"
                        @mouseenter="showMetricTip(metric.key, $event)"
                        @mouseleave="hideHeaderTip"
                        @focus="showMetricTip(metric.key, $event)"
                        @blur="hideHeaderTip"
                      >?</span>
                    </div>
                  </td>
                  <td v-for="(run, ri) in compareRuns" :key="`v-${ri}`">
                    {{ fmtMetric(metric.key, getMetricVal(run, metric.key)) }}
                  </td>
                  <template v-if="compareRuns.length === 2">
                    <td :class="diffClass(getMetricVal(compareRuns[0], metric.key), getMetricVal(compareRuns[1], metric.key), metric.invert)">
                      {{ diffStr(getMetricVal(compareRuns[0], metric.key), getMetricVal(compareRuns[1], metric.key)) }}
                    </td>
                    <td :class="diffClass(getMetricVal(compareRuns[0], metric.key), getMetricVal(compareRuns[1], metric.key), metric.invert)">
                      {{ pctStr(getMetricVal(compareRuns[0], metric.key), getMetricVal(compareRuns[1], metric.key)) }}
                    </td>
                  </template>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>
      </template>
    </div>

    <div v-if="showNewTaskDialog" class="dialog-overlay">
      <div class="dialog">
        <h3 class="dialog-title">新建评估任务</h3>
        <p class="dialog-subtitle">
          选择本次评估使用的知识库、检索配置与生成模型。系统会根据知识库自动补全可用配置，避免无效组合。
        </p>

        <div class="dialog-form dialog-layout">
          <div v-if="taskDialogError" class="form-error-banner">{{ taskDialogError }}</div>

          <section class="dialog-section">
            <h4 class="section-title">评估集</h4>
            <label class="form-label">评估集</label>
            <div :class="['custom-select', { disabled: loadingTaskConfig }]">
              <button
                type="button"
                class="custom-select-trigger"
                :disabled="loadingTaskConfig"
                @click="toggleDropdown('evalSet')"
              >
                <span :class="['custom-select-text', { placeholder: !selectedEvalSet }]">
                  {{ selectedEvalSet ? formatEvalSetLabel(selectedEvalSet) : (loadingTaskConfig ? '加载中...' : '请选择评估集') }}
                </span>
                <svg class="custom-select-arrow" viewBox="0 0 12 12"><path d="M3 5l3 3 3-3" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
              </button>
              <div v-if="openDropdown === 'evalSet'" class="custom-select-menu">
                <button
                  v-for="set in evalSets"
                  :key="set.id"
                  type="button"
                  :class="['custom-select-option', { active: selectedEvalSet?.id === set.id }]"
                  @mousedown.prevent="selectEvalSet(set)"
                >
                  {{ formatEvalSetLabel(set) }}
                </button>
                <div v-if="evalSets.length === 0" class="custom-select-empty">
                  暂无可用评估集
                </div>
              </div>
            </div>
            <div v-if="selectedEvalSet" class="selection-summary-card">
              <span class="selection-summary-label">当前评估集</span>
              <span class="selection-summary-value">{{ formatEvalSetLabel(selectedEvalSet) }}</span>
            </div>
            <p class="field-help">本次评估使用的问题集。</p>
          </section>

          <section class="dialog-section">
            <h4 class="section-title">评估指标配置</h4>
            <div class="stacked-fields dialog-tight-stack">
              <div>
                <p class="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">无 LLM 指标（即时计算，无额外成本）</p>
                <div class="space-y-2">
                  <label class="flex items-center gap-2 cursor-pointer select-none">
                    <input v-model="taskForm.metric_config.enable_retrieval_ranking" type="checkbox" class="w-4 h-4" />
                    <span class="text-sm font-medium text-gray-700">检索排名指标</span>
                    <span class="text-xs text-gray-400">MRR · NDCG@5 · 上下文命中率</span>
                  </label>
                  <p class="field-help ml-6">需要评估题目填写 expected_keywords 字段。</p>
                  <label class="flex items-center gap-2 cursor-pointer select-none">
                    <input v-model="taskForm.metric_config.enable_generation_text" type="checkbox" class="w-4 h-4" />
                    <span class="text-sm font-medium text-gray-700">生成质量指标</span>
                    <span class="text-xs text-gray-400">ROUGE-L · Token F1</span>
                  </label>
                  <p class="field-help ml-6">需要评估题目填写 reference_answer 字段。</p>
                </div>
              </div>
              <div class="border-t border-gray-100 pt-3">
                <p class="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">LLM-as-Judge（需要 LLM API，耗时较长）</p>
                <div>
                  <label class="flex items-center gap-2 cursor-pointer select-none">
                    <input v-model="taskForm.judge_enabled" type="checkbox" class="w-4 h-4" />
                    <span class="text-sm font-medium text-gray-700">启用 RAGAS LLM-as-Judge</span>
                  </label>
                  <p class="field-help mt-1">
                    开启后计算 Faithfulness、Answer Relevance、Context Precision、Context Recall 四项指标，会增加评估耗时和 API 用量。
                  </p>
                </div>
                <div class="selection-summary-card mt-2">
                  <span class="selection-summary-label">Judge 模型</span>
                  <span class="selection-summary-value">{{ selectedLlmLabel || '未匹配到启用中的评估模型' }}</span>
                </div>
                <p class="field-help">开启后将直接复用当前评估回答模型作为 Judge LLM，无需额外配置。</p>
              </div>
            </div>
          </section>

          <section class="dialog-section">
            <h4 class="section-title">评估范围</h4>
            <div class="form-grid">
              <div>
                <label class="form-label">评估题量</label>
                <div class="segmented-control">
                  <button
                    v-for="size in sampleSizeOptions"
                    :key="size"
                    type="button"
                    :class="['segmented-option', taskForm.sample_size === size ? 'active' : '']"
                    @click="taskForm.sample_size = size"
                  >
                    {{ size }}
                  </button>
                </div>
                <p class="field-help">默认抽样 50 题，兼顾执行效率、成本和趋势可信度。</p>
              </div>
              <div>
                <label class="form-label">抽样方式</label>
                <div class="segmented-control">
                  <button
                    v-for="item in sampleStrategyOptions"
                    :key="item.value"
                    type="button"
                    :class="['segmented-option', taskForm.sample_strategy === item.value ? 'active' : '']"
                    @click="taskForm.sample_strategy = item.value"
                  >
                    {{ item.label }}
                  </button>
                </div>
                <p class="field-help">随机抽样默认；分类抽样会先按分类过滤，再从匹配题目中随机抽样，不会固定命中同一批数据。</p>
              </div>
            </div>

            <div v-if="taskForm.sample_strategy === 'category'" class="category-block">
              <label class="form-label">分类选择</label>
              <p class="field-help">仅在所选分类范围内随机抽样，每次任务可能抽到不同题目。</p>
              <div v-if="loadingTaskCategories" class="field-help">加载分类中...</div>
              <div v-else-if="evalSetCategories.length === 0" class="field-help">当前评估集暂无可选分类。</div>
              <div v-else class="category-chips">
                <button
                  v-for="category in evalSetCategories"
                  :key="category"
                  type="button"
                  :class="['category-chip', taskForm.selected_categories.includes(category) ? 'active' : '']"
                  @click="toggleSampleCategory(category)"
                >
                  {{ category }}
                </button>
              </div>
            </div>
          </section>

          <section class="dialog-section">
            <h4 class="section-title">检索目标</h4>
            <label class="form-label">知识库类型</label>
            <div class="segmented-control">
              <button
                v-for="item in deploymentTypes"
                :key="item.value"
                type="button"
                :class="['segmented-option', deploymentType === item.value ? 'active' : '']"
                @click="deploymentType = item.value"
              >
                {{ item.label }}
              </button>
            </div>

            <div class="form-grid">
              <div>
                <label class="form-label">向量库</label>
                <div :class="['custom-select', { disabled: !deploymentType || loadingTaskConfig }]">
                  <button
                    type="button"
                    class="custom-select-trigger"
                    :disabled="!deploymentType || loadingTaskConfig"
                    @click="toggleDropdown('vectorDb')"
                  >
                    <span :class="['custom-select-text', { placeholder: !selectedVectorDb }]">
                      {{ selectedVectorDb ? selectedVectorDbLabel : (deploymentType ? '请选择向量库' : '请先选择知识库类型') }}
                    </span>
                    <svg class="custom-select-arrow" viewBox="0 0 12 12"><path d="M3 5l3 3 3-3" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
                  </button>
                  <div v-if="openDropdown === 'vectorDb'" class="custom-select-menu">
                    <button
                      v-for="db in filteredVectorDbs"
                      :key="db.id"
                      type="button"
                      :class="['custom-select-option', { active: selectedVectorDb?.id === db.id }]"
                      @mousedown.prevent="pickVectorDb(db)"
                    >
                      {{ db.provider_display_name }} · {{ db.vector_db_display_name }}
                    </button>
                    <div v-if="filteredVectorDbs.length === 0" class="custom-select-empty">暂无可用向量库</div>
                  </div>
                </div>
                <p class="field-help">仅显示已启用向量库。</p>
                <p v-if="selectedVectorDbLabel" class="field-help selection-summary">{{ selectedVectorDbLabel }}</p>
              </div>

              <div>
                <label class="form-label">知识库</label>
                <div :class="['custom-select', { disabled: !selectedVectorDb || loadingCollections }]">
                  <button
                    type="button"
                    class="custom-select-trigger"
                    :disabled="!selectedVectorDb || loadingCollections"
                    @click="toggleDropdown('collection')"
                  >
                    <span :class="['custom-select-text', { placeholder: !selectedCollection }]">
                      {{ selectedCollection ? selectedCollection.name : (selectedVectorDb ? '请选择知识库' : '请先选择向量库') }}
                    </span>
                    <svg class="custom-select-arrow" viewBox="0 0 12 12"><path d="M3 5l3 3 3-3" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
                  </button>
                  <div v-if="openDropdown === 'collection'" class="custom-select-menu">
                    <button
                      v-for="collection in collections"
                      :key="collection.name"
                      type="button"
                      :class="['custom-select-option', { active: selectedCollection?.name === collection.name }]"
                      @mousedown.prevent="pickCollection(collection)"
                    >
                      {{ collection.name }}
                    </button>
                    <div v-if="collections.length === 0" class="custom-select-empty">暂无可用知识库</div>
                  </div>
                </div>
                <p class="field-help">
                  {{ selectedCollection ? `当前维度：${selectedCollection.dimension}D` : '仅展示当前向量库下的知识库集合。' }}
                </p>
                <p v-if="selectedCollection" class="field-help selection-summary">{{ selectedCollection.name }}</p>
              </div>
            </div>
          </section>

          <section class="dialog-section">
            <h4 class="section-title">检索配置</h4>
            <div class="stacked-fields">
              <div class="compact-field">
                <label class="form-label">Embedding 模型</label>
                <div :class="['custom-select', { disabled: !selectedCollection || compatibleEmbeddingModels.length === 0 }]">
                  <button
                    type="button"
                    class="custom-select-trigger"
                    :disabled="!selectedCollection || compatibleEmbeddingModels.length === 0"
                    @click="toggleDropdown('embedding')"
                  >
                    <span :class="['custom-select-text', { placeholder: !selectedEmbeddingModel }]">
                      {{ selectedEmbeddingModel ? selectedEmbeddingModelLabel : (selectedCollection ? '请选择 Embedding 模型' : '请先选择知识库') }}
                    </span>
                    <svg class="custom-select-arrow" viewBox="0 0 12 12"><path d="M3 5l3 3 3-3" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
                  </button>
                  <div v-if="openDropdown === 'embedding'" class="custom-select-menu">
                    <button
                      v-for="model in compatibleEmbeddingModels"
                      :key="model.id"
                      type="button"
                      :class="['custom-select-option', { active: selectedEmbeddingModel?.id === model.id }]"
                      @mousedown.prevent="pickEmbeddingModel(model)"
                    >
                      {{ model.provider_display_name }} / {{ model.model_display_name }}
                    </button>
                    <div v-if="compatibleEmbeddingModels.length === 0" class="custom-select-empty">暂无兼容模型</div>
                  </div>
                </div>
                <p v-if="selectedCollection && compatibleEmbeddingModels.length > 0" class="field-help">
                  已按维度筛选，并优先匹配历史 Embedding。
                </p>
                <p v-else-if="selectedCollection" class="field-help warning">
                  当前知识库无兼容 Embedding 模型。
                </p>
                <p v-if="selectedEmbeddingModelLabel" class="field-help selection-summary">{{ selectedEmbeddingModelLabel }}</p>
              </div>

              <div class="compact-field compact-card">
                <label class="form-label form-checkbox-label">
                  <input v-model="taskForm.rerank_enabled" type="checkbox" />
                  <span>启用 Rerank</span>
                </label>
                <p class="field-help compact-help">独立开关，沿用系统重排序配置。</p>
              </div>
            </div>
          </section>

          <section class="dialog-section">
            <h4 class="section-title">生成配置</h4>
            <div class="stacked-fields">
              <div>
                <label class="form-label">评估回答模型</label>
                <div class="selection-summary-card">
                  <span class="selection-summary-label">来源</span>
                  <span class="selection-summary-value">问答默认配置 / 评估LLM配置</span>
                </div>
                <p class="field-help">评估任务不再单独选模型，实际回答模型由默认配置统一控制。</p>
              </div>

              <div>
                <label class="form-label">当前模型</label>
                <div class="selection-summary-card">
                  <span class="selection-summary-label">模型</span>
                  <span class="selection-summary-value">{{ selectedLlmLabel || '未匹配到启用中的评估模型' }}</span>
                </div>
                <p class="field-help">若这里为空，请先在“问答默认配置”的“评估LLM配置”里设置并启用模型。</p>
              </div>
            </div>
          </section>
        </div>

        <div class="dialog-actions">
          <button class="btn-secondary" @click="closeTaskDialog">取消</button>
          <button class="btn-primary" :disabled="submitting || loadingTaskConfig" @click="submitNewTask">
            {{ submitting ? '创建中...' : '开始评估' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 删除确认弹窗 -->
    <DeleteConfirmDialog
      v-model:visible="showDeleteDialog"
      title="评估批次"
      message="确认删除该评估批次？此操作不可恢复。"
      :loading="deleteLoading"
      @confirm="handleDeleteConfirm"
      @cancel="deleteRunId = null"
    />

    <div
      v-if="headerTip.visible"
      class="header-tooltip"
      :style="{ left: `${headerTip.left}px`, top: `${headerTip.top}px` }"
    >
      {{ headerTip.text }}
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { evaluationApi, type EvaluationResultInfo, type EvaluationRunInfo, type EvaluationTrendPoint } from '@/services/evaluation/evaluationApi'
import { listEvalSetCategories, listEvalSets, type EvalSetInfo } from '@/services/evaluation/evalSetApi'
import { listCollections, type CollectionInfo } from '@/services/resource/collectionApi'
import DeleteConfirmDialog from '@/components/ui/DeleteConfirmDialog.vue'
import { getEmbeddingModels, type EmbeddingModel } from '@/services/configuration/embeddingModelApi'
import { getLLMConfigs, type LLMConfig } from '@/services/configuration/llmConfigApi'
import { getQAConfigDefaults } from '@/services/configuration/qaConfigApi'
import { getVectorDatabases, type VectorDatabase } from '@/services/configuration/vectorDatabaseApi'
import { useToast } from '@/composables/useToast'

const CHART_W = 420
const CHART_H = 220
const PADDING_L = 48
const PADDING_R = 16
const PADDING_T = 16
const PADDING_B = 40

const RADAR_SIZE = 520
const RADAR_RUN_COLORS = ['#4c84ff', '#ec6e4c', '#2ec4a0', '#f5a623', '#9b59b6']
const RADAR_CX = RADAR_SIZE / 2
const RADAR_CY = RADAR_SIZE / 2
const RADAR_R = 155

const METRIC_META = {
  // ── 检索覆盖指标（无LLM）──────────────────────────────────────────────────
  avg_keyword_recall: {
    label: '关键词覆盖',
    method: '关键词匹配（无LLM）',
    range: '0 ~ 1',
    compute: '关键词匹配（检索上下文）',
    desc: 'expected_keywords 在检索上下文中的命中数 / 关键词总数。衡量检索结果是否覆盖了题目所有关键词，是最基础的无LLM检索指标。',
    ragas: '无直接对应；独立规则指标',
  },
  avg_context_hit_rate: {
    label: '上下文命中率',
    method: '关键词匹配（无LLM）',
    range: '0 ~ 1',
    compute: '含关键词的段落数 / 总段落数',
    desc: '检索到的段落中含有至少一个关键词的比例。衡量检索精度——有多少段落是真正相关的。与关键词覆盖互补：覆盖看关键词能否被检索到，命中率看检索到的段落是否有价值。',
    ragas: '近似于 Context Precision（无LLM版）',
  },
  // ── 检索排名指标（无LLM）──────────────────────────────────────────────────
  avg_mrr: {
    label: 'MRR',
    method: 'ranx（无LLM）',
    range: '0 ~ 1',
    compute: '1 / 第一个相关段落排名',
    desc: '平均倒数排名（Mean Reciprocal Rank）：衡量第一个相关段落出现位置的质量。MRR=1.0 表示第一个段落即相关，MRR=0.5 表示第二个段落相关，以此类推。适合用于评估检索排序质量。',
    ragas: '无直接对应；标准检索评估指标',
  },
  avg_ndcg: {
    label: 'NDCG@5',
    method: 'ranx（无LLM）',
    range: '0 ~ 1',
    compute: 'DCG / IDCG（前5个段落，以关键词覆盖率为相关度）',
    desc: '归一化折损累计增益（Normalized Discounted Cumulative Gain）：考虑排名折损的综合检索质量指标。越靠前的段落权重越高，综合衡量检索结果的整体排序质量。',
    ragas: '无直接对应；标准信息检索指标',
  },
  avg_map: {
    label: 'MAP',
    method: 'ranx（无LLM，需 relevant_doc_ids）',
    range: '0 ~ 1',
    compute: '各排名位置精度的均值（Mean Average Precision）',
    desc: 'MAP（Mean Average Precision）：综合衡量所有相关文档被检索到的效率，同时考虑精度和排名位置。需在 QA 题目中设置 relevant_doc_ids 字段（方案B），否则返回空值。',
    ragas: '无直接对应；标准信息检索指标',
  },
  avg_recall_at_k: {
    label: 'Recall@5',
    method: 'ranx（无LLM，需 relevant_doc_ids）',
    range: '0 ~ 1',
    compute: '前5个结果中相关文档数 / 总相关文档数',
    desc: 'Recall@5：检索到的相关文档比例，衡量召回能力。需在 QA 题目中设置 relevant_doc_ids 字段（方案B），否则返回空值。',
    ragas: '近似 Context Recall（无LLM版）',
  },
  avg_hits_at_k: {
    label: 'Hits@1',
    method: 'ranx（无LLM）',
    range: '0 或 1',
    compute: '第1个结果是否相关（二值）',
    desc: 'Hits@1：第一个检索结果是否为相关文档。有 relevant_doc_ids 时使用真实 ID 判断，否则通过关键词覆盖判断。',
    ragas: '无直接对应；标准检索评估指标',
  },
  // ── 生成质量指标（无LLM）──────────────────────────────────────────────────
  avg_rouge_l: {
    label: 'ROUGE-L',
    method: 'rouge-chinese（无LLM）',
    range: '0 ~ 1',
    compute: 'LCS F1（最长公共子序列，jieba 分词）',
    desc: '基于最长公共子序列的 F1 分数：衡量生成答案与参考答案之间的字面重合度，保留词序信息。使用 rouge-chinese 库（jieba 分词，正确支持中文），需要 reference_answer 字段。',
    ragas: '无直接对应；是 RAGAS 的规则版补充',
  },
  avg_bleu: {
    label: 'BLEU-1',
    method: 'nltk（无LLM）',
    range: '0 ~ 1',
    compute: '1-gram 精确率（字符级，SmoothingMethod1）',
    desc: 'BLEU-1（BiLingual Evaluation Understudy）：机器翻译领域标准指标，衡量生成文本与参考答案的 n-gram 重叠度。使用 nltk 库字符级 unigram，SmoothingMethod1 避免短句零分，需要 reference_answer 字段。',
    ragas: '无直接对应；生成质量经典指标',
  },
  avg_answer_f1: {
    label: '答案 F1',
    method: 'Token F1（无LLM）',
    range: '0 ~ 1',
    compute: '词袋 F1（token 精确率和召回率的调和平均）',
    desc: '词袋级别的 Token F1 分数：不计词序，仅看答案与参考答案共享了多少 token。等价于问答系统中常用的 Exact Match 的软化版本，需要 reference_answer 字段。',
    ragas: '无直接对应；是 SQuAD 风格的标准指标',
  },
  // ── LLM-as-Judge 指标（RAGAS）─────────────────────────────────────────────
  avg_answer_relevance: {
    label: '答案相关性',
    method: 'RAGAS LLM-as-Judge',
    range: '0 ~ 1',
    compute: 'LLM-as-Judge',
    desc: '回答是否直接、准确地回答了用户问题。RAGAS 标准从答案反向生成问题并计算与原问题的语义相似度；本实现使用 LLM 直接评分。需开启 LLM 评判模式。',
    ragas: 'Answer Relevance',
  },
  avg_faithfulness: {
    label: '忠实度',
    method: 'RAGAS LLM-as-Judge',
    range: '0 ~ 1',
    compute: 'LLM-as-Judge',
    desc: '回答是否完全基于检索上下文、没有虚构（幻觉）。RAGAS 标准将答案分解为原子陈述，逐一验证是否能从上下文推导；本实现使用 LLM 直接评分。需开启 LLM 评判模式。',
    ragas: 'Faithfulness',
  },
  avg_context_precision: {
    label: '上下文精度',
    method: 'RAGAS LLM-as-Judge',
    range: '0 ~ 1',
    compute: 'LLM-as-Judge',
    desc: '检索结果中相关内容的比例。RAGAS 标准对每条检索结果判断其与问题的相关性，计算加权精度；本实现使用 LLM 直接评分。需开启 LLM 评判模式。',
    ragas: 'Context Precision',
  },
  avg_context_recall: {
    label: '上下文召回',
    method: 'RAGAS LLM-as-Judge / 历史兼容',
    range: '0 ~ 1',
    compute: '默认由 RAGAS 计算；历史批次可回退展示兼容值',
    desc: '检索上下文对参考答案的覆盖程度。当前默认评估流程仅在启用 RAGAS LLM-as-Judge 时产出该值；若历史批次没有存储 context_recall，前端兼容回退到旧数据的替代展示逻辑。',
    ragas: 'Context Recall',
  },
  // ── 系统指标 ─────────────────────────────────────────────────────────────
  avg_latency_s: {
    label: '延迟(s)',
    method: '系统计时',
    range: '≥ 0（秒）',
    compute: '计时统计',
    desc: '单次 RAG 查询端到端耗时，包含检索 + 可选重排 + 生成全过程。越低越好。',
  },
  total_questions: {
    label: '题数',
    method: '计数统计',
    range: '≥ 1',
    compute: '计数统计',
    desc: '本次评估实际评测的题目总数，反映样本规模。',
  },
} as const

const metricOptions = [
  { key: 'avg_context_recall', label: METRIC_META.avg_context_recall.label },
  { key: 'avg_keyword_recall', label: METRIC_META.avg_keyword_recall.label },
  { key: 'avg_context_hit_rate', label: METRIC_META.avg_context_hit_rate.label },
  { key: 'avg_mrr', label: METRIC_META.avg_mrr.label },
  { key: 'avg_ndcg', label: METRIC_META.avg_ndcg.label },
  { key: 'avg_map', label: METRIC_META.avg_map.label },
  { key: 'avg_recall_at_k', label: METRIC_META.avg_recall_at_k.label },
  { key: 'avg_hits_at_k', label: METRIC_META.avg_hits_at_k.label },
  { key: 'avg_rouge_l', label: METRIC_META.avg_rouge_l.label },
  { key: 'avg_bleu', label: METRIC_META.avg_bleu.label },
  { key: 'avg_answer_f1', label: METRIC_META.avg_answer_f1.label },
  { key: 'avg_answer_relevance', label: METRIC_META.avg_answer_relevance.label },
  { key: 'avg_faithfulness', label: METRIC_META.avg_faithfulness.label },
  { key: 'avg_context_precision', label: METRIC_META.avg_context_precision.label },
  { key: 'avg_latency_s', label: METRIC_META.avg_latency_s.label },
] as const

const METRIC_COLORS: Record<string, string> = {
  // 检索覆盖
  avg_keyword_recall: '#4A90E2',
  avg_context_recall: '#4A90E2',
  avg_context_hit_rate: '#34A853',
  // 检索排名（无LLM）
  avg_mrr: '#00BFA5',
  avg_ndcg: '#26C6DA',
  avg_map: '#00897B',
  avg_recall_at_k: '#0097A7',
  avg_hits_at_k: '#00ACC1',
  // 生成质量（无LLM）
  avg_rouge_l: '#FF7043',
  avg_bleu: '#FF8A65',
  avg_answer_f1: '#FFA726',
  // LLM-as-Judge
  avg_answer_relevance: '#EF8C38',
  avg_faithfulness: '#9B59B6',
  avg_context_precision: '#17A2B8',
  // 系统
  avg_latency_s: '#E74C6F',
  total_questions: '#8B5CF6',
}

function getMetricColor(key: string): string {
  return METRIC_COLORS[key] ?? '#111111'
}

const metricDescriptions: Record<string, { method: string; range: string; compute: string; desc: string; ragas?: string }> = METRIC_META

const toast = useToast()

const activePageTab = ref<'overview' | 'batches'>('batches')

const radarMetrics = [
  { key: 'avg_keyword_recall', label: METRIC_META.avg_keyword_recall.label, maxLabel: '≤1.0' },
  { key: 'avg_mrr', label: METRIC_META.avg_mrr.label, maxLabel: '≤1.0' },
  { key: 'avg_rouge_l', label: METRIC_META.avg_rouge_l.label, maxLabel: '≤1.0' },
  { key: 'avg_answer_relevance', label: METRIC_META.avg_answer_relevance.label, maxLabel: '≤1.0' },
  { key: 'avg_faithfulness', label: METRIC_META.avg_faithfulness.label, maxLabel: '≤1.0' },
  { key: 'avg_latency_s', label: METRIC_META.avg_latency_s.label, invert: true, maxLabel: '≤30s' },
] as const

type MetricKey = (typeof metricOptions)[number]['key']

const deploymentTypes = [
  { value: 'local' as const, label: '本地知识库' },
  { value: 'cloud' as const, label: '远程知识库' },
]

const sampleStrategyOptions = [
  { value: 'random', label: '随机抽样' },
  { value: 'head', label: '顺序抽样' },
  { value: 'category', label: '分类抽样' },
]

const sampleSizeOptions = [10, 30, 50, 100, 500]

const runs = ref<EvaluationRunInfo[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 5
const loading = ref(false)
const filterCollection = ref('')
const filterTimer = ref<ReturnType<typeof setTimeout> | null>(null)

const selected = ref<Set<number>>(new Set())
const expanded = ref<Set<number>>(new Set())
const resultMap = ref<Record<number, EvaluationResultInfo[]>>({})
const resultPagination = ref<Record<number, { page: number; total: number }>>({})

const trendPoints = ref<EvaluationTrendPoint[]>([])
const hoveredPoint = ref<{
  x: number
  y: number
  val: number | null
  name: string
  label: string
  metricKey: string
  sampleSize: number
  totalCandidates: number
  sampleStrategy: string
  runId: number
  isLatency?: boolean
} | null>(null)

const headerTip = reactive({
  visible: false,
  text: '',
  left: 0,
  top: 0,
})

const ragMetrics = [
  { key: 'avg_keyword_recall', label: METRIC_META.avg_keyword_recall.label },
  { key: 'avg_context_hit_rate', label: METRIC_META.avg_context_hit_rate.label },
  { key: 'avg_mrr', label: METRIC_META.avg_mrr.label },
  { key: 'avg_rouge_l', label: METRIC_META.avg_rouge_l.label },
  { key: 'avg_answer_f1', label: METRIC_META.avg_answer_f1.label },
  { key: 'avg_answer_relevance', label: METRIC_META.avg_answer_relevance.label },
  { key: 'avg_faithfulness', label: METRIC_META.avg_faithfulness.label },
  { key: 'avg_context_precision', label: METRIC_META.avg_context_precision.label },
] as const

const showNewTaskDialog = ref(false)
const submitting = ref(false)
const loadingTaskConfig = ref(false)
const loadingCollections = ref(false)

const evalSets = ref<EvalSetInfo[]>([])
const vectorDbs = ref<VectorDatabase[]>([])
const collections = ref<CollectionInfo[]>([])
const embeddingModels = ref<EmbeddingModel[]>([])
const llmConfigs = ref<LLMConfig[]>([])
const deploymentType = ref<'local' | 'cloud' | null>(null)
const selectedVectorDb = ref<VectorDatabase | null>(null)
const selectedCollection = ref<CollectionInfo | null>(null)
const selectedEmbeddingModel = ref<EmbeddingModel | null>(null)
const selectedLlmConfig = ref<LLMConfig | null>(null)
const preferredEvaluationLlmId = ref<number | null>(null)
const openDropdown = ref<string | null>(null)
const isInitializingTaskDefaults = ref(false)
const taskDialogError = ref('')
const evalSetCategories = ref<string[]>([])
const loadingTaskCategories = ref(false)

const taskForm = reactive({
  eval_set_id: 0,
  provider: '',
  vector_db_name: '',
  collection_name: '',
  embedding_provider: '',
  embedding_model: '',
  llm_provider: '',
  llm_model: '',
  rerank_enabled: false,
  eval_mode: 'baseline',
  sample_size: 50,
  sample_strategy: 'random',
  selected_categories: [] as string[],
  metric_config: {
    enable_retrieval_ranking: true,
    enable_generation_text: true,
  },
  judge_enabled: false,
})

let postCreateRefreshTimers: ReturnType<typeof setTimeout>[] = []

function unwrapApiPayload<T>(payload: T | { data?: T } | null | undefined): T | null {
  if (payload == null) return null
  if (typeof payload === 'object' && 'data' in (payload as Record<string, unknown>)) {
    return ((payload as { data?: T }).data) ?? null
  }
  return payload as T
}

function formatEvalSetLabel(set: EvalSetInfo): string {
  return `${set.name}（${set.question_count} 题）`
}

function formatSampleStrategy(strategy: string): string {
  return sampleStrategyOptions.find(item => item.value === strategy)?.label ?? strategy
}

function formatCategories(text: string | null | undefined): string {
  if (!text) return '-'
  try {
    const arr = JSON.parse(text)
    if (Array.isArray(arr) && arr.length > 0) return arr.join('、')
    return '-'
  } catch {
    return text
  }
}

function formatSamplingCategories(strategy: string, text: string | null | undefined): string {
  if (strategy !== 'category') return '-'
  return formatCategories(text)
}

function getRunContextRecallValue(run: EvaluationRunInfo): number | null {
  return run.avg_context_recall ?? run.avg_keyword_recall ?? null
}

function getResultContextRecallValue(result: EvaluationResultInfo): number | null {
  return result.context_recall ?? result.keyword_recall ?? null
}

function getResultContextRecallDelta(result: EvaluationResultInfo): number | null {
  return result.metric_deltas?.context_recall ?? result.metric_deltas?.keyword_recall ?? null
}

function getContextRecallMethodLabel(item: Pick<EvaluationRunInfo, 'avg_context_recall' | 'avg_keyword_recall'>): string {
  if (item.avg_context_recall != null) return 'RAGAS'
  if (item.avg_keyword_recall != null) return '历史兼容'
  return getMetricMethodLabel('avg_context_recall')
}

const filteredVectorDbs = computed(() => {
  if (!deploymentType.value) return []
  return vectorDbs.value.filter(db => (
    deploymentType.value === 'local' ? db.is_local === true : db.is_local === false
  ))
})

const compatibleEmbeddingModels = computed(() => {
  if (!selectedCollection.value) return []
  return embeddingModels.value.filter(model => (
    model.is_enabled && model.dimensions.includes(selectedCollection.value?.dimension ?? -1)
  ))
})

const selectedEvalSet = computed(() => (
  evalSets.value.find(set => set.id === taskForm.eval_set_id) ?? null
))

const selectedVectorDbLabel = computed(() => (
  selectedVectorDb.value
    ? `${selectedVectorDb.value.provider_display_name} / ${selectedVectorDb.value.vector_db_display_name}`
    : ''
))

const selectedEmbeddingModelLabel = computed(() => (
  selectedEmbeddingModel.value
    ? `${selectedEmbeddingModel.value.provider_display_name} / ${selectedEmbeddingModel.value.model_display_name}`
    : ''
))

const selectedLlmLabel = computed(() => (
  selectedLlmConfig.value
    ? `${selectedLlmConfig.value.provider} / ${selectedLlmConfig.value.model_display_name}`
    : ''
))

const compareRuns = computed(() => {
  if (selected.value.size > 0) {
    const ids = Array.from(selected.value)
    const matched = runs.value.filter(run => ids.includes(run.id)).slice(0, 5)
    return matched.sort((a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime())
  }
  if (runs.value.length === 0) return []
  const sorted = [...runs.value].sort((a, b) =>
    new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
  )
  return sorted.slice(0, 5).reverse()
})

const activeTrendBaselineRun = computed(() => {
  const baselineRunId = recentTrend.value.find(item => item.is_baseline)?.id
    ?? recentTrend.value.find(item => item.baseline_run_id != null)?.baseline_run_id
  if (baselineRunId == null) return null
  return recentTrend.value.find(item => item.id === baselineRunId)
    ?? trendPoints.value.find(item => item.id === baselineRunId)
    ?? runs.value.find(item => item.id === baselineRunId)
    ?? null
})

const hoveredTooltipText = computed(() => {
  const point = hoveredPoint.value
  if (!point) return ''
  const current = point.metricKey === 'avg_latency_s'
    ? `${point.val?.toFixed(2) ?? 'N/A'}s`
    : `${point.val?.toFixed(3) ?? 'N/A'}`
  const baselineVal = getTrendBaselineValue(point.metricKey)
  if (baselineVal == null) {
    return `${point.name}: ${current}`
  }
  const baselineText = point.metricKey === 'avg_latency_s'
    ? `${baselineVal.toFixed(2)}s`
    : `${baselineVal.toFixed(3)}`
  return `${point.name}: ${current} · 基线 ${baselineText}`
})

function showHeaderTip(text: string, event: MouseEvent | FocusEvent) {
  const target = event.currentTarget as HTMLElement | null
  if (!target) return
  const rect = target.getBoundingClientRect()
  headerTip.text = text
  headerTip.left = rect.left + rect.width / 2
  headerTip.top = rect.top - 10
  headerTip.visible = true
}

function showMetricTip(key: string, event: MouseEvent | FocusEvent) {
  const info = metricDescriptions[key]
  if (!info) return
  const lines = [
    `范围: ${info.range}`,
    `计算: ${info.compute}`,
    `说明: ${info.desc}`,
  ]
  if (info.ragas) {
    lines.push(`RAGAS: ${info.ragas}`)
  }
  showHeaderTip(lines.join('\n'), event)
}

function hideHeaderTip() {
  headerTip.visible = false
}

async function loadRuns(options: { silent?: boolean } = {}) {
  if (!options.silent) {
    loading.value = true
  }
  try {
    const res = unwrapApiPayload(await evaluationApi.listRuns({
      page: page.value,
      page_size: pageSize,
      collection_name: filterCollection.value || undefined,
    }))
    runs.value = res?.items ?? []
    total.value = res?.total ?? 0
    // Default select the latest run if none selected
    if (selected.value.size === 0 && runs.value.length > 0) {
      const sorted = [...runs.value].sort((a, b) =>
        new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
      )
      const defaultIds = sorted.slice(0, 1).map(r => r.id)
      selected.value = new Set(defaultIds)
    }
  } catch (error) {
    runs.value = []
    total.value = 0
    console.error('加载评估批次失败', error)
  } finally {
    if (!options.silent) {
      loading.value = false
    }
  }
}

async function loadTrend() {
  try {
    const res = unwrapApiPayload(await evaluationApi.getTrend({
      collection_name: filterCollection.value || undefined,
      limit: 30,
    }))
    trendPoints.value = res?.points ?? []
  } catch (error) {
    trendPoints.value = []
    console.error('加载趋势数据失败', error)
  }
}

async function loadData(options: { silent?: boolean } = {}) {
  await Promise.allSettled([loadRuns(options), loadTrend()])
}

async function loadEvalSetCategories(evalSetId: number) {
  if (!evalSetId) {
    evalSetCategories.value = []
    taskForm.selected_categories = []
    return
  }
  loadingTaskCategories.value = true
  try {
    const res = await listEvalSetCategories(evalSetId)
    evalSetCategories.value = res.items ?? []
    taskForm.selected_categories = taskForm.selected_categories.filter(item => evalSetCategories.value.includes(item))
  } catch (error) {
    evalSetCategories.value = []
    taskForm.selected_categories = []
    console.error('加载评估集分类失败', error)
  } finally {
    loadingTaskCategories.value = false
  }
}

async function selectEvalSet(set: EvalSetInfo) {
  taskForm.eval_set_id = set.id
  openDropdown.value = null
  await loadEvalSetCategories(set.id)
}

function toggleSampleCategory(category: string) {
  const next = new Set(taskForm.selected_categories)
  if (next.has(category)) {
    next.delete(category)
  } else {
    next.add(category)
  }
  taskForm.selected_categories = Array.from(next)
}

function toggleDropdown(name: string) {
  openDropdown.value = openDropdown.value === name ? null : name
}

function pickVectorDb(db: any) {
  selectedVectorDb.value = db
  openDropdown.value = null
  handleVectorDbChange()
}

function pickCollection(collection: any) {
  selectedCollection.value = collection
  openDropdown.value = null
}

function pickEmbeddingModel(model: any) {
  selectedEmbeddingModel.value = model
  openDropdown.value = null
}

async function initializeTaskDialogDefaults() {
  isInitializingTaskDefaults.value = true

  if (evalSets.value.length > 0) {
    selectEvalSet(evalSets.value[0])
  }

  const hasLocalVectorDb = vectorDbs.value.some(db => db.is_local === true)
  const hasCloudVectorDb = vectorDbs.value.some(db => db.is_local === false)
  deploymentType.value = hasLocalVectorDb
    ? 'local'
    : (hasCloudVectorDb ? 'cloud' : null)

  if (deploymentType.value && filteredVectorDbs.value.length > 0) {
    selectedVectorDb.value = filteredVectorDbs.value[0]
    await handleVectorDbChange(true)
  }

  if (llmConfigs.value.length > 0) {
    const preferredConfig = llmConfigs.value.find(config => config.id === preferredEvaluationLlmId.value) ?? null
    selectedLlmConfig.value = preferredConfig
  }

  if (!selectedLlmConfig.value) {
    taskDialogError.value = '未匹配到可用的评估回答模型，请先在问答默认配置中设置评估LLM配置。'
  }

  isInitializingTaskDefaults.value = false
}

function resetTaskSelections() {
  deploymentType.value = null
  selectedVectorDb.value = null
  selectedCollection.value = null
  selectedEmbeddingModel.value = null
  preferredEvaluationLlmId.value = null
  selectedLlmConfig.value = null
  isInitializingTaskDefaults.value = false
  collections.value = []
  evalSetCategories.value = []
  taskDialogError.value = ''
  taskForm.eval_set_id = 0
  taskForm.provider = ''
  taskForm.vector_db_name = ''
  taskForm.collection_name = ''
  taskForm.embedding_provider = ''
  taskForm.embedding_model = ''
  taskForm.llm_provider = ''
  taskForm.llm_model = ''
  taskForm.rerank_enabled = false
  taskForm.eval_mode = 'baseline'
  taskForm.sample_size = 50
  taskForm.sample_strategy = 'random'
  taskForm.selected_categories = []
  taskForm.metric_config.enable_retrieval_ranking = true
  taskForm.metric_config.enable_generation_text = true
  taskForm.judge_enabled = false
}

function closeTaskDialog() {
  showNewTaskDialog.value = false
  resetTaskSelections()
}

async function loadTaskDialogConfigs() {
  loadingTaskConfig.value = true
  taskDialogError.value = ''
  try {
    const [evalSetRes, vectorDbRes, embeddingRes, llmRes, qaDefaultRes] = await Promise.all([
      listEvalSets(),
      getVectorDatabases(1, 100),
      getEmbeddingModels(1, 100),
      getLLMConfigs(1, 100),
      getQAConfigDefaults().catch(() => null),
    ])

    evalSets.value = evalSetRes.items ?? []
    vectorDbs.value = vectorDbRes.success ? vectorDbRes.data.items.filter(db => db.enable) : []
    embeddingModels.value = embeddingRes.success ? embeddingRes.data.items.filter(model => model.is_enabled) : []
    llmConfigs.value = llmRes.success ? llmRes.data.items.filter(config => config.is_enabled) : []
    taskForm.rerank_enabled = qaDefaultRes?.success ? !!qaDefaultRes.data.retrieval_config?.enable_rerank : false
    preferredEvaluationLlmId.value =
      qaDefaultRes?.success
        ? (
            qaDefaultRes.data.evaluation_llm_config?.llm_config_id ??
            qaDefaultRes.data.answer_llm_config?.llm_config_id ??
            null
          )
        : null

    await initializeTaskDialogDefaults()
  } catch (error) {
    taskDialogError.value = '加载评估配置失败，请稍后重试'
    console.error('加载评估任务配置失败', error)
  } finally {
    loadingTaskConfig.value = false
  }
}

async function handleVectorDbChange(autoSelectFirstCollection = true) {
  selectedCollection.value = null
  selectedEmbeddingModel.value = null
  collections.value = []
  taskDialogError.value = ''
  taskForm.collection_name = ''
  taskForm.embedding_provider = ''
  taskForm.embedding_model = ''

  if (!selectedVectorDb.value) {
    taskForm.provider = ''
    taskForm.vector_db_name = ''
    return
  }

  taskForm.provider = selectedVectorDb.value.provider
  taskForm.vector_db_name = selectedVectorDb.value.vector_db_name
  loadingCollections.value = true
  try {
    const res = await listCollections(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      1,
      100
    )
    collections.value = res.success ? res.data.items : []
    if (autoSelectFirstCollection) {
      selectedCollection.value = collections.value[0] ?? null
    }
  } catch (error) {
    collections.value = []
    taskDialogError.value = '加载知识库失败，请切换向量库后重试'
    console.error('加载知识库失败', error)
  } finally {
    loadingCollections.value = false
  }
}

function autoSelectEmbeddingModel(collection: CollectionInfo | null) {
  if (!collection) {
    selectedEmbeddingModel.value = null
    return
  }

  const storedModel = collection.embedding_models_used?.primary
  let matchedModel: EmbeddingModel | null = null

  if (storedModel) {
    matchedModel = compatibleEmbeddingModels.value.find(model => (
      model.provider === storedModel.provider &&
      model.model_name === storedModel.model_name
    )) ?? null
  }

  if (!matchedModel) {
    matchedModel = compatibleEmbeddingModels.value[0] ?? null
  }

  selectedEmbeddingModel.value = matchedModel
}

async function refreshExpandedResults() {
  const expandedRunIds = Array.from(expanded.value)
  if (expandedRunIds.length === 0) return
  await Promise.all(expandedRunIds.map(runId => loadResults(runId, resultPagination.value[runId]?.page || 1, true)))
}

function clearPostCreateRefreshTimers() {
  postCreateRefreshTimers.forEach(timer => clearTimeout(timer))
  postCreateRefreshTimers = []
}

function schedulePostCreateRefresh() {
  clearPostCreateRefreshTimers()
  const delays = [1200, 3500, 7000]
  postCreateRefreshTimers = delays.map(delay => (
    window.setTimeout(async () => {
      await Promise.allSettled([loadRuns({ silent: true }), loadTrend(), refreshExpandedResults()])
    }, delay)
  ))
}

async function submitNewTask() {
  if (
    !taskForm.eval_set_id ||
    !deploymentType.value ||
    !taskForm.provider ||
    !taskForm.vector_db_name ||
    !taskForm.collection_name ||
    !taskForm.embedding_provider ||
    !taskForm.embedding_model ||
    !taskForm.llm_provider ||
    !taskForm.llm_model
  ) {
    toast.warning('请先完成必填配置')
    return
  }

  if (selectedCollection.value && compatibleEmbeddingModels.value.length === 0) {
    toast.warning('当前知识库没有兼容的 Embedding 模型，请先完善知识库配置')
    return
  }

  if (taskForm.sample_strategy === 'category' && taskForm.selected_categories.length === 0) {
    toast.warning('分类抽样至少需要选择一个分类')
    return
  }

  submitting.value = true
  try {
    await evaluationApi.createTask({ ...taskForm })
    closeTaskDialog()
    toast.success('评估任务已创建，正在运行中')
    await Promise.allSettled([loadRuns({ silent: true }), loadTrend(), refreshExpandedResults()])
    schedulePostCreateRefresh()
  } catch (error: unknown) {
    const err = error as { response?: { status?: number }; message?: string }
    if (err.response?.status === 409) {
      toast.warning('该评估集正在运行，请等待完成后重试')
    } else {
      toast.error(`创建评估任务失败：${err.message || '未知错误'}`)
    }
  } finally {
    submitting.value = false
  }
}

function onFilterChange() {
  if (filterTimer.value) clearTimeout(filterTimer.value)
  filterTimer.value = setTimeout(() => {
    page.value = 1
    loadData({ silent: true })
  }, 400)
}

async function loadResults(runId: number, pageNum = 1, force = false) {
  if (!force && resultMap.value[runId] && resultPagination.value[runId]?.page === pageNum) return
  
  const run = runs.value.find(r => r.id === runId)
  const baselineRunId = run?.baseline_run_id ?? null

  try {
    const res = unwrapApiPayload(await evaluationApi.getResults(runId, { 
      page: pageNum, 
      page_size: 20,
      baseline_run_id: baselineRunId ?? undefined
    }))
    resultMap.value[runId] = res?.items ?? []
    resultPagination.value[runId] = {
      page: pageNum,
      total: res?.total ?? 0
    }
  } catch (error) {
    console.error('加载逐题评估结果失败', error)
  }
}

async function handleSetBaseline(runId: number) {
  try {
    await evaluationApi.setBaseline(runId)
    await loadData({ silent: true })
    await refreshExpandedResults()
    toast.success('已更新基线批次')
  } catch (error) {
    console.error('设置基线失败', error)
    toast.error('设置基线失败')
  }
}

// ── 删除确认弹窗 ────────────────────────────────────────────────────────────
const showDeleteDialog = ref(false)
const deleteRunId = ref<number | null>(null)
const deleteLoading = ref(false)

function requestDeleteRun(id: number) {
  deleteRunId.value = id
  showDeleteDialog.value = true
}

async function handleDeleteConfirm() {
  if (deleteRunId.value == null) return
  deleteLoading.value = true
  try {
    await evaluationApi.deleteRun(deleteRunId.value)
    selected.value.delete(deleteRunId.value)
    expanded.value.delete(deleteRunId.value)
    await loadData()
    showDeleteDialog.value = false
    deleteRunId.value = null
  } catch (error) {
    console.error('删除评估批次失败', error)
  } finally {
    deleteLoading.value = false
  }
}

function toggleSelect(id: number) {
  if (selected.value.has(id)) {
    selected.value.delete(id)
  } else {
    if (selected.value.size >= 5) {
      const first = selected.value.values().next().value
      if (first != null) selected.value.delete(first)
    }
    selected.value.add(id)
  }
  selected.value = new Set(selected.value)
}

function toggleExpand(id: number) {
  if (expanded.value.has(id)) {
    expanded.value.delete(id)
  } else {
    expanded.value.add(id)
    loadResults(id)
  }
  expanded.value = new Set(expanded.value)
}

interface TrendSeries {
  metricKey: string
  color: string
  label: string
  linePoints: string
  dots: {
    x: number
    y: number
    val: number | null
    name: string
    label: string
    metricKey: string
    sampleSize: number
    totalCandidates: number
    sampleStrategy: string
    runId: number
  }[]
}

const TREND_LIMIT = 30

const recentTrend = computed(() => trendPoints.value.slice(-TREND_LIMIT))

function getTrendBaselineValue(metricKey: string): number | null {
  const baseline = activeTrendBaselineRun.value
  if (!baseline) return null
  return (baseline as unknown as Record<string, number | null>)[metricKey] ?? null
}

function ragBaselineY(value: number | null): number {
  const innerH = CHART_H - PADDING_T - PADDING_B
  const safeValue = value ?? 0
  return PADDING_T + innerH - safeValue * innerH
}

function latencyBaselineY(value: number | null): number {
  const innerH = CHART_H - PADDING_T - PADDING_B
  const safeValue = value ?? 0
  const maxVal = latencyYGrid.value[2]?.val || 1
  return PADDING_T + innerH - (safeValue / maxVal) * innerH
}

const allDots = computed(() => {
  const pts = recentTrend.value
  const n = pts.length
  if (n === 0) return []
  const innerW = CHART_W - PADDING_L - PADDING_R
  return pts.map((p, i) => ({
    x: PADDING_L + (n === 1 ? innerW / 2 : (i / (n - 1)) * innerW),
    label: p.name,  }))
})

const xTickLabels = computed(() => {
  const dots = allDots.value
  const n = dots.length
  if (n <= 15) return dots
  const step = (n - 1) / 14
  return Array.from({ length: 15 }, (_, k) => {
    const idx = Math.round(k * step)
    return dots[Math.min(idx, n - 1)]
  })
})

const ragYGrid = computed(() => {
  const innerH = CHART_H - PADDING_T - PADDING_B
  return [0, 0.5, 1.0].map(val => ({
    val,
    py: PADDING_T + innerH - val * innerH,
  }))
})

const latencyYGrid = computed(() => {
  let maxVal = 0
  for (const p of recentTrend.value) {
    if (p.avg_latency_s > maxVal) maxVal = p.avg_latency_s
  }
  if (maxVal === 0) maxVal = 1
  const range = Math.ceil(maxVal)
  const innerH = CHART_H - PADDING_T - PADDING_B
  return [0, 0.5, 1].map(rate => ({
    val: rate * range,
    py: PADDING_T + innerH - rate * innerH,
  }))
})

const ragSeries = computed<TrendSeries[]>(() => {
  const pts = recentTrend.value
  if (pts.length === 0) return []
  const innerW = CHART_W - PADDING_L - PADDING_R
  const innerH = CHART_H - PADDING_T - PADDING_B
  const n = pts.length

  return ragMetrics.map(m => {
    const dots = pts.map((p, i) => {
      const rawVal = (p as unknown as Record<string, number | null>)[m.key] ?? null
      const x = PADDING_L + (n === 1 ? innerW / 2 : (i / (n - 1)) * innerW)
      const y = rawVal != null ? PADDING_T + innerH - rawVal * innerH : PADDING_T + innerH
      return { x, y, val: rawVal, name: p.name, label: p.name, metricKey: m.key, sampleSize: p.sample_size, totalCandidates: p.total_candidates, sampleStrategy: p.sample_strategy, runId: p.id }
    }).filter(d => d.val != null)
    const linePoints = dots.map(d => `${d.x},${d.y}`).join(' ')
    const allZero = dots.length > 0 && dots.every(d => d.val === 0)
    return { metricKey: m.key, color: getMetricColor(m.key), label: m.label, linePoints, dots, allZero }
  }).filter(s => s.dots.length > 0)
})

const latencySeries = computed<TrendSeries>(() => {
  const pts = recentTrend.value
  const innerW = CHART_W - PADDING_L - PADDING_R
  const innerH = CHART_H - PADDING_T - PADDING_B
  const n = pts.length
  if (n === 0) return { metricKey: 'avg_latency_s', color: getMetricColor('avg_latency_s'), label: '延迟(s)', linePoints: '', dots: [] as TrendSeries['dots'] }

  let maxVal = 0
  for (const p of pts) {
    if (p.avg_latency_s > maxVal) maxVal = p.avg_latency_s
  }
  const range = Math.ceil(maxVal) || 1

  const dots = pts.map((p, i) => {
    const rawVal = p.avg_latency_s as number | null
    const x = PADDING_L + (n === 1 ? innerW / 2 : (i / (n - 1)) * innerW)
    const y = rawVal != null ? PADDING_T + innerH - (rawVal / range) * innerH : PADDING_T + innerH
    return { x, y, val: rawVal, name: p.name, label: p.name, metricKey: 'avg_latency_s', sampleSize: p.sample_size, totalCandidates: p.total_candidates, sampleStrategy: p.sample_strategy, runId: p.id }
  }).filter(d => d.val != null)
  const linePoints = dots.map(d => `${d.x},${d.y}`).join(' ')
  return { metricKey: 'avg_latency_s', color: getMetricColor('avg_latency_s'), label: '延迟(s)', linePoints, dots }
})

const radarAxes = computed(() => (
  radarMetrics.map((metric, index) => {
    const angle = (index / radarMetrics.length) * 2 * Math.PI - Math.PI / 2
    const x = RADAR_CX + RADAR_R * Math.cos(angle)
    const y = RADAR_CY + RADAR_R * Math.sin(angle)
    const lx = RADAR_CX + (RADAR_R + 44) * Math.cos(angle)
    const ly = RADAR_CY + (RADAR_R + 44) * Math.sin(angle)
    return { x, y, lx, ly, label: metric.label, maxLabel: metric.maxLabel }
  })
))

function radarPolygon(level: number): string {
  return radarMetrics
    .map((_, index) => {
      const angle = (index / radarMetrics.length) * 2 * Math.PI - Math.PI / 2
      const radius = RADAR_R * level
      return `${RADAR_CX + radius * Math.cos(angle)},${RADAR_CY + radius * Math.sin(angle)}`
    })
    .join(' ')
}

function getMetricVal(run: EvaluationRunInfo, key: string): number | null {
  if (key === 'avg_context_recall') {
    return getRunContextRecallValue(run)
  }
  return (run as unknown as Record<string, number | null>)[key] ?? null
}

function fmtMetric(key: string, value: number | null | undefined): string {
  if (value == null) return 'N/A'
  return key === 'avg_latency_s' ? value.toFixed(2) + 's' : value.toFixed(3)
}

function getMetricMethodLabel(key: string): string {
  const normalizedKey = key.startsWith('avg_') ? key : `avg_${key}`
  const info = metricDescriptions[normalizedKey]
  return info?.method ?? '未知'
}

function radarMetricDisplay(run: EvaluationRunInfo, axisIndex: number): string {
  const metric = radarMetrics[axisIndex]
  const value = getMetricVal(run, metric.key)
  return fmtMetric(metric.key, value)
}

const LATENCY_MAX_S = 30

function radarNormalize(metric: { key: string; invert?: boolean; maxVal?: number }, value: number | null): number {
  if (value == null) return 0
  if (metric.invert) {
    return Math.min(Math.max(value / LATENCY_MAX_S, 0), 1)
  }
  if (metric.maxVal) {
    return Math.min(Math.max(value / metric.maxVal, 0), 1)
  }
  return Math.min(Math.max(value, 0), 1)
}

function radarDataPolygon(run: EvaluationRunInfo): string {
  return radarMetrics
    .map((metric, index) => {
      const value = getMetricVal(run, metric.key) ?? 0
      const normalized = radarNormalize(metric, value)
      const angle = (index / radarMetrics.length) * 2 * Math.PI - Math.PI / 2
      const radius = RADAR_R * normalized
      return `${RADAR_CX + radius * Math.cos(angle)},${RADAR_CY + radius * Math.sin(angle)}`
    })
    .join(' ')
}

function fmt(value: number | null | undefined): string {
  if (value == null) return 'N/A'
  return value.toFixed(3)
}

function fmtDate(value?: string | null): string {
  if (!value) return '-'
  return value.slice(0, 16).replace('T', ' ')
}

function truncate(text: string, size: number): string {
  return text.length > size ? `${text.slice(0, size)}...` : text
}

function diffStr(a: number | null, b: number | null): string {
  if (a == null || b == null) return 'N/A'
  const delta = b - a
  const sign = delta >= 0 ? '+' : ''
  return `${sign}${delta.toFixed(3)}`
}

function pctStr(a: number | null, b: number | null): string {
  if (a == null || b == null) return 'N/A'
  if (a === 0) return b === 0 ? '0%' : '∞'
  const pct = ((b - a) / Math.abs(a)) * 100
  const sign = pct >= 0 ? '+' : ''
  return `${sign}${pct.toFixed(1)}%`
}

function diffClass(a: number | null, b: number | null, lowerBetter = false): string {
  if (a == null || b == null) return ''
  const delta = b - a
  const positive = lowerBetter ? delta < 0 : delta > 0
  if (Math.abs(delta) < 0.001) return ''
  return positive ? 'diff-pos' : 'diff-neg'
}

watch(showNewTaskDialog, async open => {
  if (open) {
    resetTaskSelections()
    await loadTaskDialogConfigs()
  }
})

watch(() => taskForm.sample_strategy, strategy => {
  if (strategy !== 'category') {
    taskForm.selected_categories = []
  }
})

watch(deploymentType, async type => {
  if (isInitializingTaskDefaults.value) return

  selectedVectorDb.value = null
  selectedCollection.value = null
  selectedEmbeddingModel.value = null
  collections.value = []
  taskDialogError.value = ''
  taskForm.provider = ''
  taskForm.vector_db_name = ''
  taskForm.collection_name = ''
  taskForm.embedding_provider = ''
  taskForm.embedding_model = ''

  if (type && filteredVectorDbs.value.length > 0) {
    selectedVectorDb.value = filteredVectorDbs.value[0]
    await handleVectorDbChange(true)
  }
})

watch(selectedCollection, collection => {
  taskForm.collection_name = collection?.name ?? ''
  autoSelectEmbeddingModel(collection)
})

watch(selectedEmbeddingModel, model => {
  taskForm.embedding_provider = model?.provider ?? ''
  taskForm.embedding_model = model?.model_name ?? ''
})

watch(selectedLlmConfig, config => {
  taskForm.llm_provider = config?.provider ?? ''
  taskForm.llm_model = config?.model_name ?? ''
})

onMounted(async () => {
  await loadData()
  document.addEventListener('click', closeDropdownOnOutsideClick)
})

onUnmounted(() => {
  clearPostCreateRefreshTimers()
  if (filterTimer.value) clearTimeout(filterTimer.value)
  document.removeEventListener('click', closeDropdownOnOutsideClick)
})

function closeDropdownOnOutsideClick(e: MouseEvent) {
  const target = e.target as HTMLElement
  if (!target.closest('.custom-select')) {
    openDropdown.value = null
  }
}
</script>

<style scoped>
.eval-history-page {
  --surface: #ffffff;
  --surface-muted: #f7f7f5;
  --surface-soft: #fbfbfa;
  --border: #dfdfd8;
  --border-strong: #171717;
  --text: #111111;
  --text-muted: #5e5e56;
  --shadow: 0 18px 48px rgba(0, 0, 0, 0.06);
}

.eval-history {
  margin: 0 auto;
  padding: 28px 24px 40px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 22px;
  padding: 18px 20px;
  box-shadow: var(--shadow);
}

.eval-header {
  border-color: var(--border-strong);
  background:
    radial-gradient(circle at top right, rgba(0, 0, 0, 0.05), transparent 28%),
    linear-gradient(180deg, #ffffff 0%, #f7f7f5 100%);
}

.eval-title {
  margin: 0 0 8px;
  font-size: 28px;
  font-weight: 700;
  letter-spacing: -0.03em;
  color: var(--text);
}

.eval-subtitle {
  max-width: 780px;
  margin: 0;
  font-size: 14px;
  line-height: 1.6;
  color: var(--text-muted);
}

.page-tabs {
  display: flex;
  gap: 4px;
  margin-bottom: 20px;
}

.page-tab {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 10px 20px;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--surface-soft);
  color: var(--text-muted);
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s, color 0.15s, border-color 0.15s;
}

.page-tab:hover {
  background: var(--surface);
  border-color: var(--border-strong);
  color: var(--text);
}

.page-tab.active {
  background: #111111;
  color: #ffffff;
  border-color: #111111;
}

.tab-badge {
  padding: 1px 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.22);
  font-size: 11px;
  font-weight: 700;
}

.page-tab:not(.active) .tab-badge {
  background: #dbeafe;
  color: #1d4ed8;
}

.eval-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.filter-input,
.form-input {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: 12px;
  font-size: 13px;
  color: var(--text);
  background: var(--surface-soft);
  box-sizing: border-box;
  transition: border-color 0.2s ease, background 0.2s ease, box-shadow 0.2s ease;
}

.filter-input {
  min-width: 240px;
  max-width: 320px;
}

.filter-input:focus,
.form-input:focus {
  outline: none;
  border-color: var(--border-strong);
  background: var(--surface);
  box-shadow: 0 0 0 3px rgba(17, 17, 17, 0.08);
}

.btn-primary,
.btn-secondary,
.btn-text,
.btn-delete,
.pagination button,
.segmented-option {
  border-radius: 12px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: transform 0.18s ease, border-color 0.18s ease, background 0.18s ease, color 0.18s ease;
}

.btn-primary {
  padding: 10px 16px;
  border: 1px solid #111111;
  background: #111111;
  color: #ffffff;
}

.btn-primary:hover:not(:disabled) {
  background: #262626;
}

.btn-primary:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.btn-secondary,
.pagination button,
.btn-text {
  padding: 10px 14px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
}

.btn-secondary:hover,
.pagination button:hover:not(:disabled),
.btn-text:hover {
  transform: translateY(-1px);
  border-color: var(--border-strong);
}

.btn-accent-soft {
  min-height: 40px;
  border-color: #bfdbfe;
  background: #eff6ff;
  color: #1d4ed8;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.btn-accent-soft:hover {
  border-color: #93c5fd;
  background: #dbeafe;
  color: #1d4ed8;
}

.btn-delete {
  padding: 10px 14px;
  border: 1px solid #ead9d9;
  background: #fff6f6;
  color: #ac3232;
}

.btn-delete:hover {
  border-color: #ac3232;
}

.compare-hint {
  padding: 8px 12px;
  border-radius: 999px;
  background: #f2f6ff;
  color: #3159b8;
  font-size: 12px;
  font-weight: 600;
}

.compare-hint.muted {
  background: var(--surface-muted);
  color: var(--text-muted);
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}

.card-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--text);
}

.chart-legend {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}

.legend-item {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-muted);
}

.legend-dot {
  display: inline-block;
  width: 10px;
  height: 10px;
  border-radius: 50%;
}

.chart-area {
  width: 100%;
  padding-top: 8px;
}

.trend-svg,
.radar-svg {
  width: 100%;
  height: auto;
  overflow: visible;
}

.charts-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}
@media (max-width: 900px) {
  .charts-row { grid-template-columns: 1fr; }
}
.chart-card { min-width: 0; }
.grid-line { stroke: #ecece6; stroke-width: 1; }
.axis-label { font-size: 8px; fill: #555; font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }
.trend-line { stroke-width: 1; }
.trend-line-zero { stroke-dasharray: 4 3; opacity: 0.45; }
.dot-label { font-size: 7px; fill: #6b6b63; font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }
.legend-zero { opacity: 0.4; }
.legend-zero .legend-dot { border: 1px dashed currentColor; }
.th-tip {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: var(--border);
  color: var(--text-muted);
  font-size: 10px;
  font-style: normal;
  cursor: help;
  vertical-align: middle;
  margin-left: 2px;
  outline: none;
}

.th-tip:focus-visible {
  box-shadow: 0 0 0 2px rgba(49, 89, 184, 0.2);
}

.header-tooltip {
  position: fixed;
  transform: translate(-50%, -100%);
  max-width: 360px;
  padding: 10px 14px;
  border-radius: 12px;
  background: rgba(17, 17, 17, 0.98);
  color: #fff;
  font-size: 13px;
  line-height: 1.6;
  text-align: left;
  white-space: pre-wrap;
  box-shadow: 0 12px 32px rgba(17, 17, 17, 0.24);
  pointer-events: none;
  z-index: 2000;
  border: 1px solid rgba(255, 255, 255, 0.1);
}

.header-tooltip::after {
  content: '';
  position: absolute;
  left: 50%;
  top: 100%;
  transform: translateX(-50%);
  border-width: 6px 5px 0 5px;
  border-style: solid;
  border-color: rgba(17, 17, 17, 0.96) transparent transparent transparent;
}
.baseline-line {
  stroke: rgba(17, 17, 17, 0.42);
  stroke-dasharray: 4 4;
  stroke-width: 1;
}

.trend-dot { cursor: pointer; }
.trend-dot:hover { filter: brightness(0.8); }
.trend-dot-clickable { r: 2.5; }
.tooltip-bg { fill: #111111; opacity: 0.92; }
.tooltip-text { font-size: 11px; fill: #ffffff; }
.chart-empty,
.loading,
.empty {
  padding: 40px 20px;
  text-align: center;
  color: var(--text-muted);
}

.table-scroll {
  overflow-x: auto;
}

.eval-table,
.result-table,
.diff-table table {
  width: 100%;
  border-collapse: collapse;
}

.eval-table th,
.eval-table td,
.result-table th,
.result-table td,
.diff-table th,
.diff-table td {
  padding: 12px 10px;
  border-bottom: 1px solid #ededeb;
  font-size: 13px;
  text-align: left;
  vertical-align: top;
}

.eval-table th:nth-child(6),
.eval-table th:nth-child(7),
.eval-table th:nth-child(8),
.eval-table th:nth-child(9),
.eval-table th:nth-child(10),
.eval-table th:nth-child(11),
.eval-table th:nth-child(12),
.eval-table th:nth-child(13),
.eval-table th:nth-child(14),
.eval-table td:nth-child(6),
.eval-table td:nth-child(7),
.eval-table td:nth-child(8),
.eval-table td:nth-child(9),
.eval-table td:nth-child(10),
.eval-table td:nth-child(11),
.eval-table td:nth-child(12),
.eval-table td:nth-child(13),
.eval-table td:nth-child(14) {
  text-align: center;
}

.eval-table th,
.result-table th,
.diff-table th {
  color: var(--text-muted);
  font-weight: 600;
}

.run-row {
  cursor: pointer;
}

.run-row.selected {
  background: #fafaf8;
}

.run-name {
  font-weight: 700;
  color: var(--text);
}

.run-notes {
  margin-top: 4px;
  font-size: 12px;
  color: var(--text-muted);
}

.run-sampling {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.run-sampling-mode {
  color: var(--text);
  font-weight: 600;
}

.run-sampling-categories {
  font-size: 12px;
  color: var(--text-muted);
}

.baseline-badge {
  display: inline-flex;
  margin-top: 6px;
  padding: 2px 8px;
  border-radius: 999px;
  background: #111111;
  color: #ffffff;
  font-size: 10px;
  font-weight: 700;
}

.metric-source-badge {
  display: inline-flex;
  align-items: center;
  padding: 4px 8px;
  border-radius: 999px;
  background: #f3f3ef;
  color: #4f4f47;
  font-size: 10px;
  font-weight: 700;
  line-height: 1;
}

.th-label-sub {
  display: block;
  font-size: 9px;
  font-weight: 600;
  color: #00bfa5;
  letter-spacing: 0.02em;
  margin-top: 1px;
}

.metric-name-cell {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.metric-value-cell {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  text-align: center;
}

.mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
}

.col-check {
  width: 36px;
}

.col-action {
  white-space: nowrap;
}

.col-action > * + * {
  margin-left: 8px;
}

.detail-row td {
  background: #fbfbfa;
}

.detail-panel {
  padding: 8px 0;
}

.q-cell {
  max-width: 260px;
}

.error-cell {
  color: #b43a3a;
}

.pagination {
  margin-top: 16px;
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: 12px;
}

.pagination.mini {
  margin-top: 12px;
  justify-content: center;
  padding: 8px;
  background: var(--surface-soft);
  border-radius: 12px;
}

.pagination.mini button {
  padding: 6px 10px;
  font-size: 12px;
}

.pagination.mini span {
  font-size: 12px;
  color: var(--text-muted);
}

.pagination button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.radar-container {
  display: grid;
  grid-template-columns: minmax(320px, 420px) minmax(0, 1fr);
  gap: 20px;
  align-items: center;
}

.radar-grid {
  fill: none;
  stroke: #ecece6;
}

.radar-axis {
  stroke: #d6d6d0;
}

.radar-label,
.legend-text {
  font-size: 11px;
  fill: #5e5e56;
  font-weight: 600;
}

.radar-max-label {
  font-size: 9px;
  fill: #999990;
  font-weight: 400;
}

.radar-val {
  font-size: 10px;
  fill: #909088;
}

.radar-data {
  stroke-width: 2;
}

.radar-a {
  fill: rgba(76, 132, 255, 0.18);
  stroke: #4c84ff;
}

.radar-b {
  fill: rgba(236, 110, 76, 0.16);
  stroke: #ec6e4c;
}

.legend-a { fill: #4c84ff; }
.legend-b { fill: #ec6e4c; }

.run-order-tag {
  display: inline-block;
  padding: 0 5px;
  margin-left: 4px;
  border-radius: 999px;
  font-size: 10px;
  font-weight: 700;
  vertical-align: middle;
}

.run-order-tag:first-of-type {
  background: #f0f0ea;
  color: #808078;
}

.run-order-tag:last-of-type {
  background: #111111;
  color: #ffffff;
}

.diff-pos {
  color: #207a45;
  font-weight: 700;
}

.diff-neg {
  color: #b43a3a;
  font-weight: 700;
}

.dialog-overlay {
  position: fixed;
  inset: 0;
  z-index: 50;
  display: grid;
  place-items: center;
  padding: 24px;
  background: rgba(15, 15, 15, 0.42);
  backdrop-filter: blur(6px);
}

.dialog {
  width: min(1240px, 100%);
  max-height: calc(100vh - 32px);
  overflow: auto;
  border: 1px solid var(--border);
  border-radius: 28px;
  background: #ffffff;
  box-shadow: 0 32px 80px rgba(0, 0, 0, 0.18);
  padding: 24px 28px;
}

.dialog-title {
  margin: 0;
  font-size: 20px;
  font-weight: 700;
  color: var(--text);
}

.dialog-subtitle {
  margin: 10px 0 0;
  color: var(--text-muted);
  font-size: 13px;
  line-height: 1.6;
}

.dialog-form {
  margin-top: 18px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.dialog-layout {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-items: start;
  gap: 14px;
}

.dialog-layout > .form-error-banner {
  grid-column: 1 / -1;
}

.dialog-section {
  padding: 14px 16px;
  border: 1px solid var(--border);
  border-radius: 18px;
  background: var(--surface-soft);
}

.section-span-2 {
  grid-column: 1 / -1;
}

.section-title {
  margin: 0 0 10px;
  font-size: 13px;
  font-weight: 700;
  color: var(--text);
}

.compact-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.8fr) minmax(260px, 1fr);
  gap: 16px;
  align-items: start;
}

.stacked-fields {
  display: grid;
  grid-template-columns: 1fr;
  gap: 14px;
}

.dialog-tight-stack {
  gap: 10px;
}

.compact-field {
  min-width: 0;
}

.compact-card {
  padding: 14px 16px;
  border: 1px solid #e8e8e2;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.7);
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.form-label {
  display: block;
  margin-bottom: 7px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text);
}

.field-help {
  margin: 6px 0 0;
  font-size: 11px;
  line-height: 1.45;
  color: var(--text-muted);
  opacity: 0.88;
}

.search-select {
  position: relative;
}

.search-select.has-selection .form-input {
  border-color: #9ec5ff;
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.98), rgba(240, 247, 255, 0.98));
  box-shadow: 0 0 0 3px rgba(96, 165, 250, 0.14);
}

.search-select-menu {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  right: 0;
  z-index: 5;
  max-height: 240px;
  overflow: auto;
  padding: 6px;
  border: 1px solid var(--border);
  border-radius: 14px;
  background: #ffffff;
  box-shadow: 0 14px 28px rgba(0, 0, 0, 0.08);
}

.search-select-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
  padding: 10px 12px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: var(--text);
  text-align: left;
  cursor: pointer;
  transition: background 0.18s ease, color 0.18s ease, transform 0.18s ease;
}

.search-select-option:hover {
  background: var(--surface-soft);
  transform: translateY(-1px);
}

.search-select-option.active {
  background: linear-gradient(135deg, #eff6ff 0%, #dbeafe 100%);
  color: #1d4ed8;
  box-shadow: 0 12px 20px rgba(96, 165, 250, 0.14);
}

.search-select-primary,
.selection-summary {
  word-break: break-word;
}

.search-select-badge {
  flex-shrink: 0;
  padding: 4px 8px;
  border-radius: 999px;
  background: rgba(37, 99, 235, 0.12);
  color: #1d4ed8;
  font-size: 11px;
  font-weight: 700;
}

.selection-summary {
  color: #4f4f48;
}

.selection-summary-card {
  margin-top: 10px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 10px;
  padding: 10px 12px;
  border: 1px solid #d8d8d1;
  border-radius: 14px;
  background: linear-gradient(135deg, #fcfcfb 0%, #f4f4f1 100%);
}

.selection-summary-label {
  display: inline-flex;
  align-items: center;
  padding: 4px 8px;
  border-radius: 999px;
  background: #dbeafe;
  color: #1d4ed8;
  font-size: 11px;
  font-weight: 700;
}

.selection-summary-value {
  color: var(--text);
  font-size: 13px;
  font-weight: 600;
  word-break: break-word;
}

.search-select-empty {
  padding: 10px 12px;
  font-size: 11px;
  color: var(--text-muted);
}

/* custom-select（与 search-select 视觉一致，无搜索输入） */
.custom-select {
  position: relative;
}
.custom-select-trigger {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  padding: 10px 14px;
  border: 1px solid var(--border);
  border-radius: 14px;
  background: #ffffff;
  color: var(--text);
  font-size: inherit;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s, box-shadow 0.15s;
}
.custom-select-trigger:hover:not(:disabled) {
  border-color: #c0c0b8;
}
.custom-select-trigger:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  background: #f8f8f5;
}
.custom-select-text {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  word-break: break-word;
}
.custom-select-text.placeholder {
  color: var(--text-muted);
}
.custom-select-arrow {
  flex-shrink: 0;
  width: 14px;
  height: 14px;
  margin-left: 8px;
  opacity: 0.4;
}
.custom-select-menu {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  right: 0;
  z-index: 5;
  max-height: 240px;
  overflow: auto;
  padding: 6px;
  border: 1px solid var(--border);
  border-radius: 14px;
  background: #ffffff;
  box-shadow: 0 14px 28px rgba(0, 0, 0, 0.08);
}
.custom-select-option {
  width: 100%;
  padding: 10px 12px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: var(--text);
  font-size: inherit;
  text-align: left;
  cursor: pointer;
}
.custom-select-option:hover {
  background: var(--surface-soft);
}
.custom-select-option.active {
  background: linear-gradient(135deg, rgba(219, 234, 254, 0.86), rgba(239, 246, 255, 0.94));
  border: 1px solid rgba(96, 165, 250, 0.34);
  color: #1d4ed8;
  font-weight: 700;
}
.custom-select-empty {
  padding: 10px 12px;
  font-size: 11px;
  color: var(--text-muted);
}

.field-help.warning {
  color: #b43a3a;
}

.form-checkbox-label {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-top: 16px;
}

.compact-card .form-checkbox-label {
  margin-top: 0;
}

.compact-help {
  margin-top: 6px;
}

.form-error-banner {
  padding: 12px 14px;
  border: 1px solid #e7c9c9;
  border-radius: 14px;
  background: #fff5f5;
  color: #b43a3a;
  font-size: 13px;
}

.segmented-control {
  display: inline-flex;
  gap: 8px;
  margin-bottom: 10px;
  flex-wrap: wrap;
}

.segmented-option {
  position: relative;
  min-width: 72px;
  padding: 10px 14px;
  border: 1px solid var(--border);
  background: #ffffff;
  color: var(--text-muted);
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.22);
}

.segmented-option:hover {
  border-color: #b8bcc8;
  background: #f8fafc;
  color: var(--text);
}

.segmented-option.active {
  border-color: #93c5fd;
  background: linear-gradient(135deg, #eff6ff 0%, #dbeafe 100%);
  color: #1d4ed8;
  box-shadow: 0 12px 22px rgba(96, 165, 250, 0.16);
  transform: translateY(-1px);
}

.segmented-option.active::after {
  content: '';
  position: absolute;
  inset: auto 10px 6px;
  height: 2px;
  border-radius: 999px;
  background: rgba(37, 99, 235, 0.45);
}

.category-block {
  margin-top: 6px;
}

.category-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.category-chip {
  padding: 8px 12px;
  border: 1px solid var(--border);
  border-radius: 999px;
  background: #ffffff;
  color: var(--text-muted);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: border-color 0.18s ease, background 0.18s ease, color 0.18s ease;
}

.category-chip:hover {
  border-color: #bfc6d4;
  color: var(--text);
}

.category-chip.active {
  border-color: #93c5fd;
  background: linear-gradient(135deg, #eff6ff 0%, #dbeafe 100%);
  color: #1d4ed8;
  box-shadow: 0 10px 18px rgba(96, 165, 250, 0.14);
  transform: translateY(-1px);
}

.dialog-actions {
  margin-top: 18px;
  display: flex;
  justify-content: flex-end;
  gap: 12px;
}

@media (max-width: 960px) {
  .radar-container,
  .form-grid,
  .dialog-layout,
  .compact-grid {
    grid-template-columns: 1fr;
  }

  .section-span-2,
  .dialog-layout > .form-error-banner {
    grid-column: auto;
  }
}

@media (max-width: 720px) {
  .eval-history {
    padding: 20px 16px 32px;
  }

  .dialog {
    padding: 22px 18px;
  }

  .dialog-actions {
    flex-direction: column-reverse;
  }

  .dialog-actions .btn-primary,
  .dialog-actions .btn-secondary {
    width: 100%;
  }

  .segmented-control {
    width: 100%;
    flex-wrap: wrap;
  }
}
</style>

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
        <span v-if="selected.size === 2" class="compare-hint">
          已选择 2 个批次，可查看下方雷达图对比
        </span>
        <span v-else-if="selected.size === 1" class="compare-hint muted">
          再选择 1 个批次即可对比
        </span>
      </section>

      <section class="card">
        <div class="card-header">
          <span class="card-title">指标趋势</span>
          <div class="metric-tabs">
            <button
              v-for="metric in metricOptions"
              :key="metric.key"
              :class="['metric-tab', activeMetric === metric.key ? 'active' : '']"
              @click="activeMetric = metric.key"
            >
              {{ metric.label }}
            </button>
          </div>
        </div>

        <div class="chart-area">
          <svg v-if="trendPoints.length >= 2" :viewBox="`0 0 ${CHART_W} ${CHART_H}`" class="trend-svg">
            <line
              v-for="line in yGridLines"
              :key="line.val"
              :x1="PADDING_L"
              :y1="line.py"
              :x2="CHART_W - PADDING_R"
              :y2="line.py"
              class="grid-line"
            />
            <text
              v-for="line in yGridLines"
              :key="`label-${line.val}`"
              :x="PADDING_L - 6"
              :y="line.py + 4"
              class="axis-label"
              text-anchor="end"
            >
              {{ line.val.toFixed(2) }}
            </text>

            <polyline :points="linePoints" class="trend-line" fill="none" />

            <circle
              v-for="(point, index) in trendDots"
              :key="index"
              :cx="point.x"
              :cy="point.y"
              r="4"
              class="trend-dot"
              @mouseenter="hoveredPoint = point"
              @mouseleave="hoveredPoint = null"
            />

            <text
              v-for="(point, index) in trendDots"
              :key="`tick-${index}`"
              :x="point.x"
              :y="CHART_H - PADDING_B + 16"
              class="axis-label"
              text-anchor="middle"
            >
              {{ point.label }}
            </text>

            <line
              v-if="globalSatisfaction != null"
              :x1="PADDING_L"
              :y1="toY(globalSatisfaction)"
              :x2="CHART_W - PADDING_R"
              :y2="toY(globalSatisfaction)"
              class="satisfaction-line"
            />
            <text
              v-if="globalSatisfaction != null"
              :x="CHART_W - PADDING_R + 4"
              :y="toY(globalSatisfaction) + 4"
              class="satisfaction-label"
            >
              满意度 {{ (globalSatisfaction * 100).toFixed(1) }}%
            </text>

            <rect v-if="globalSatisfaction != null" x="10" y="8" width="18" height="3" class="legend-metric-line" />
            <text v-if="globalSatisfaction != null" x="32" y="12" class="axis-label">评估指标</text>
            <rect v-if="globalSatisfaction != null" x="10" y="20" width="18" height="3" class="legend-satisfaction-line" />
            <text v-if="globalSatisfaction != null" x="32" y="24" class="axis-label">用户满意度</text>

            <g v-if="hoveredPoint">
              <rect
                :x="hoveredPoint.x + 8"
                :y="hoveredPoint.y - 22"
                width="112"
                height="20"
                rx="4"
                class="tooltip-bg"
              />
              <text :x="hoveredPoint.x + 12" :y="hoveredPoint.y - 8" class="tooltip-text">
                {{ hoveredPoint.name }}: {{ hoveredPoint.val?.toFixed(3) ?? 'N/A' }}
              </text>
            </g>
          </svg>

          <div v-else class="chart-empty">
            数据不足，至少需要 2 次评估结果才能展示趋势。请先运行评估任务并将结果写入数据库。
          </div>
        </div>
      </section>

      <section v-if="activeTasks.length > 0" class="card">
        <div class="card-header">
          <span class="card-title">评估任务进度</span>
        </div>

        <div v-for="task in activeTasks" :key="task.id" class="task-progress-item">
          <div class="task-progress-header">
            <span class="task-info">任务 #{{ task.id }} · {{ task.collection_name }} / {{ task.llm_provider }}/{{ task.llm_model }}</span>
            <span v-if="task.status === 'done'" class="task-status-done">完成</span>
            <span v-else-if="task.status === 'failed'" class="task-status-failed">失败</span>
            <span v-else class="task-status-running">运行中</span>
          </div>
          <div class="progress-bar-wrap">
            <div class="progress-bar-fill" :style="{ width: `${task.progress}%` }" />
          </div>
          <div class="task-detail">
            {{ task.progress_detail || task.status }}
            <span v-if="task.status === 'failed' && task.error_message" class="task-error-msg">
              {{ task.error_message }}
            </span>
          </div>
        </div>
      </section>

      <section class="card">
        <div class="card-header">
          <span class="card-title">评估批次（共 {{ total }} 条）</span>
        </div>

        <div v-if="loading" class="loading">加载中...</div>
        <div v-else-if="runs.length === 0" class="empty">暂无评估记录</div>
        <div v-else class="table-scroll">
          <table class="eval-table">
            <thead>
              <tr>
                <th class="col-check"></th>
                <th>批次名称</th>
                <th>知识库</th>
                <th>LLM</th>
                <th>关键词召回</th>
                <th>命中率</th>
                <th>答案相关性</th>
                <th>忠实度</th>
                <th>延迟(s)</th>
                <th>题数</th>
                <th>时间</th>
                <th class="col-action"></th>
              </tr>
            </thead>
            <tbody>
              <template v-for="run in runs" :key="run.id">
                <tr :class="['run-row', selected.has(run.id) ? 'selected' : '']" @click="toggleSelect(run.id)">
                  <td class="col-check">
                    <input type="checkbox" :checked="selected.has(run.id)" @click.stop="toggleSelect(run.id)" />
                  </td>
                  <td>
                    <div class="run-name">{{ run.name }}</div>
                    <div v-if="run.notes" class="run-notes">{{ run.notes }}</div>
                  </td>
                  <td class="mono">{{ run.collection_name }}</td>
                  <td class="mono">{{ run.llm_provider }}/{{ run.llm_model }}</td>
                  <td>{{ fmt(run.avg_keyword_recall) }}</td>
                  <td>{{ fmt(run.avg_context_hit_rate) }}</td>
                  <td>{{ fmt(run.avg_answer_relevance) }}</td>
                  <td>{{ fmt(run.avg_faithfulness) }}</td>
                  <td>{{ run.avg_latency_s.toFixed(2) }}</td>
                  <td>{{ run.success_count }}/{{ run.total_questions }}</td>
                  <td class="mono">{{ fmtDate(run.created_at) }}</td>
                  <td class="col-action">
                    <button class="btn-text" @click.stop="toggleExpand(run.id)">
                      {{ expanded.has(run.id) ? '收起' : '展开' }}
                    </button>
                    <button class="btn-delete" @click.stop="requestDeleteRun(run.id)">删除</button>
                  </td>
                </tr>
                <tr v-if="expanded.has(run.id)" class="detail-row">
                  <td colspan="12">
                    <div class="detail-panel">
                      <div v-if="!resultMap[run.id]" class="loading">加载题目结果...</div>
                      <table v-else class="result-table">
                        <thead>
                          <tr>
                            <th>题目</th>
                            <th>分类</th>
                            <th>关键词召回</th>
                            <th>命中率</th>
                            <th>答案相关性</th>
                            <th>忠实度</th>
                            <th>上下文精度</th>
                            <th>延迟</th>
                            <th>错误</th>
                          </tr>
                        </thead>
                        <tbody>
                          <tr v-for="result in resultMap[run.id]" :key="result.id">
                            <td class="q-cell" :title="result.question">{{ truncate(result.question, 40) }}</td>
                            <td>{{ result.category }}</td>
                            <td>{{ fmt(result.keyword_recall) }}</td>
                            <td>{{ fmt(result.context_hit_rate) }}</td>
                            <td>{{ fmt(result.answer_relevance) }}</td>
                            <td>{{ fmt(result.faithfulness) }}</td>
                            <td>{{ fmt(result.context_precision) }}</td>
                            <td>{{ result.latency_s?.toFixed(2) ?? '-' }}s</td>
                            <td class="error-cell">{{ result.error ?? '-' }}</td>
                          </tr>
                        </tbody>
                      </table>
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

      <section v-if="compareRuns.length === 2" class="card">
        <div class="card-header">
          <span class="card-title">批次对比 · 雷达图</span>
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
            <text
              v-for="(axis, index) in radarAxes"
              :key="`axis-${index}`"
              :x="axis.lx"
              :y="axis.ly"
              class="radar-label"
              text-anchor="middle"
            >
              {{ axis.label }}
            </text>
            <polygon :points="radarDataPolygon(compareRuns[0])" class="radar-data radar-a" />
            <polygon :points="radarDataPolygon(compareRuns[1])" class="radar-data radar-b" />
            <rect x="10" y="10" width="12" height="12" class="legend-a" />
            <text x="26" y="20" class="legend-text">{{ compareRuns[0].name }}</text>
            <rect x="10" y="28" width="12" height="12" class="legend-b" />
            <text x="26" y="38" class="legend-text">{{ compareRuns[1].name }}</text>
          </svg>

          <div class="diff-table">
            <table>
              <thead>
                <tr>
                  <th>指标</th>
                  <th>{{ compareRuns[0].name }}</th>
                  <th>{{ compareRuns[1].name }}</th>
                  <th>变化</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="metric in radarMetrics" :key="metric.key">
                  <td>{{ metric.label }}</td>
                  <td>{{ fmt(getMetricVal(compareRuns[0], metric.key)) }}</td>
                  <td>{{ fmt(getMetricVal(compareRuns[1], metric.key)) }}</td>
                  <td :class="diffClass(getMetricVal(compareRuns[0], metric.key), getMetricVal(compareRuns[1], metric.key))">
                    {{ diffStr(getMetricVal(compareRuns[0], metric.key), getMetricVal(compareRuns[1], metric.key)) }}
                  </td>
                </tr>
                <tr>
                  <td>延迟(s)</td>
                  <td>{{ compareRuns[0].avg_latency_s.toFixed(2) }}</td>
                  <td>{{ compareRuns[1].avg_latency_s.toFixed(2) }}</td>
                  <td :class="diffClass(compareRuns[0].avg_latency_s, compareRuns[1].avg_latency_s, true)">
                    {{ diffStr(compareRuns[0].avg_latency_s, compareRuns[1].avg_latency_s) }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </div>

    <div v-if="showNewTaskDialog" class="dialog-overlay">
      <div class="dialog">
        <h3 class="dialog-title">新建评估任务</h3>
        <p class="dialog-subtitle">
          选择本次评估使用的知识库、检索配置与生成模型。系统会根据知识库自动补全可用配置，避免无效组合。
        </p>

        <div class="dialog-form dialog-layout">
          <div v-if="taskDialogError" class="form-error-banner">{{ taskDialogError }}</div>

          <section class="dialog-section section-span-2">
            <h4 class="section-title">评估集</h4>
            <label class="form-label">评估集</label>
            <div class="search-select">
              <input
                v-model="evalSetSearch"
                class="form-input"
                type="text"
                autocomplete="off"
                :disabled="loadingTaskConfig"
                :placeholder="loadingTaskConfig ? '加载中...' : '搜索并选择评估集...'"
                @focus="handleEvalSetFocus"
                @input="showEvalSetOptions = true"
                @blur="handleEvalSetBlur"
              />
              <div v-if="showEvalSetOptions" class="search-select-menu">
                <button
                  v-for="set in filteredEvalSets"
                  :key="set.id"
                  type="button"
                  class="search-select-option"
                  @mousedown.prevent="selectEvalSet(set)"
                >
                  <span class="search-select-primary">{{ formatEvalSetLabel(set) }}</span>
                </button>
                <div v-if="filteredEvalSets.length === 0" class="search-select-empty">
                  未找到匹配的评估集
                </div>
              </div>
            </div>
            <p class="field-help">本次评估使用的问题集。</p>
          </section>

          <section class="dialog-section section-span-2">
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
                <label class="form-label">LLM Provider</label>
                <div :class="['custom-select', { disabled: llmProviderOptions.length === 0 }]">
                  <button
                    type="button"
                    class="custom-select-trigger"
                    :disabled="llmProviderOptions.length === 0"
                    @click="toggleDropdown('llmProvider')"
                  >
                    <span :class="['custom-select-text', { placeholder: !selectedLlmProvider }]">
                      {{ selectedLlmProvider || '请选择 LLM Provider' }}
                    </span>
                    <svg class="custom-select-arrow" viewBox="0 0 12 12"><path d="M3 5l3 3 3-3" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
                  </button>
                  <div v-if="openDropdown === 'llmProvider'" class="custom-select-menu">
                    <button
                      v-for="provider in llmProviderOptions"
                      :key="provider"
                      type="button"
                      :class="['custom-select-option', { active: selectedLlmProvider === provider }]"
                      @mousedown.prevent="pickLlmProvider(provider)"
                    >
                      {{ provider }}
                    </button>
                    <div v-if="llmProviderOptions.length === 0" class="custom-select-empty">暂无可用 Provider</div>
                  </div>
                </div>
              </div>

              <div>
                <label class="form-label">LLM Model</label>
                <div :class="['custom-select', { disabled: filteredLlmConfigs.length === 0 }]">
                  <button
                    type="button"
                    class="custom-select-trigger"
                    :disabled="filteredLlmConfigs.length === 0"
                    @click="toggleDropdown('llmModel')"
                  >
                    <span :class="['custom-select-text', { placeholder: !selectedLlmConfig }]">
                      {{ selectedLlmConfig ? selectedLlmLabel : (selectedLlmProvider ? '请选择 LLM Model' : '请先选择 LLM Provider') }}
                    </span>
                    <svg class="custom-select-arrow" viewBox="0 0 12 12"><path d="M3 5l3 3 3-3" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
                  </button>
                  <div v-if="openDropdown === 'llmModel'" class="custom-select-menu">
                    <button
                      v-for="config in filteredLlmConfigs"
                      :key="config.id"
                      type="button"
                      :class="['custom-select-option', { active: selectedLlmConfig?.id === config.id }]"
                      @mousedown.prevent="pickLlmConfig(config)"
                    >
                      {{ config.model_display_name }}
                    </button>
                    <div v-if="filteredLlmConfigs.length === 0" class="custom-select-empty">暂无可用模型</div>
                  </div>
                </div>
                <p v-if="selectedLlmLabel" class="field-help selection-summary">{{ selectedLlmLabel }}</p>
              </div>
            </div>
            <p class="field-help">仅显示已启用 LLM 配置。</p>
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
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { evaluationApi, type EvaluationResultInfo, type EvaluationRunInfo, type EvaluationTaskInfo, type EvaluationTrendPoint } from '@/services/evaluationApi'
import { listEvalSets, type EvalSetInfo } from '@/services/evalSetApi'
import { listCollections, type CollectionInfo } from '@/services/collectionApi'
import DeleteConfirmDialog from '@/components/ui/DeleteConfirmDialog.vue'
import { getEmbeddingModels, type EmbeddingModel } from '@/services/embeddingModelApi'
import { getLLMConfigs, type LLMConfig } from '@/services/llmConfigApi'
import { getQAConfigDefaults } from '@/services/qaConfigApi'
import { getVectorDatabases, type VectorDatabase } from '@/services/vectorDatabaseApi'

const CHART_W = 800
const CHART_H = 220
const PADDING_L = 50
const PADDING_R = 20
const PADDING_T = 20
const PADDING_B = 30

const RADAR_SIZE = 300
const RADAR_CX = RADAR_SIZE / 2
const RADAR_CY = RADAR_SIZE / 2
const RADAR_R = 110

const metricOptions = [
  { key: 'avg_keyword_recall', label: '关键词召回' },
  { key: 'avg_context_hit_rate', label: '命中率' },
  { key: 'avg_answer_relevance', label: '答案相关性' },
  { key: 'avg_faithfulness', label: '忠实度' },
  { key: 'avg_context_precision', label: '上下文精度' },
  { key: 'avg_latency_s', label: '延迟(s)' },
] as const

const radarMetrics = [
  { key: 'avg_keyword_recall', label: '关键词召回' },
  { key: 'avg_context_hit_rate', label: '命中率' },
  { key: 'avg_answer_relevance', label: '答案相关性' },
  { key: 'avg_faithfulness', label: '忠实度' },
  { key: 'avg_context_precision', label: '上下文精度' },
] as const

type MetricKey = (typeof metricOptions)[number]['key']

const deploymentTypes = [
  { value: 'local' as const, label: '本地知识库' },
  { value: 'cloud' as const, label: '远程知识库' },
]

const runs = ref<EvaluationRunInfo[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const filterCollection = ref('')
const filterTimer = ref<ReturnType<typeof setTimeout> | null>(null)

const selected = ref<Set<number>>(new Set())
const expanded = ref<Set<number>>(new Set())
const resultMap = ref<Record<number, EvaluationResultInfo[]>>({})

const trendPoints = ref<EvaluationTrendPoint[]>([])
const activeMetric = ref<MetricKey>('avg_keyword_recall')
const hoveredPoint = ref<{ x: number; y: number; val: number | null; name: string; label: string } | null>(null)
const globalSatisfaction = ref<number | null>(null)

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
const selectedLlmProvider = ref('')
const selectedLlmConfig = ref<LLMConfig | null>(null)
const evalSetSearch = ref('')
const showEvalSetOptions = ref(false)
const openDropdown = ref<string | null>(null)
const isInitializingTaskDefaults = ref(false)
const taskDialogError = ref('')
const activeTasks = ref<EvaluationTaskInfo[]>([])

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
})

let pollingTimer: ReturnType<typeof setInterval> | null = null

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

const filteredEvalSets = computed(() => {
  const keyword = evalSetSearch.value.trim().toLowerCase()
  if (!keyword) return evalSets.value
  return evalSets.value.filter(set => (
    set.name.toLowerCase().includes(keyword) ||
    `${set.question_count}`.includes(keyword)
  ))
})

const llmProviderOptions = computed(() => (
  Array.from(new Set(llmConfigs.value.map(config => config.provider)))
))

const filteredLlmConfigs = computed(() => (
  llmConfigs.value.filter(config => config.provider === selectedLlmProvider.value)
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
  const ids = Array.from(selected.value)
  return runs.value.filter(run => ids.includes(run.id)).slice(0, 2)
})

async function loadRuns() {
  loading.value = true
  try {
    const res = unwrapApiPayload(await evaluationApi.listRuns({
      page: page.value,
      page_size: pageSize,
      collection_name: filterCollection.value || undefined,
    }))
    runs.value = res?.items ?? []
    total.value = res?.total ?? 0
  } catch (error) {
    runs.value = []
    total.value = 0
    console.error('加载评估批次失败', error)
  } finally {
    loading.value = false
  }
}

async function loadTrend() {
  try {
    const res = unwrapApiPayload(await evaluationApi.getTrend({
      collection_name: filterCollection.value || undefined,
      limit: 50,
    }))
    trendPoints.value = res?.points ?? []
  } catch (error) {
    trendPoints.value = []
    console.error('加载趋势数据失败', error)
  }
}

async function loadFeedbackStats() {
  try {
    const res = await evaluationApi.getFeedbackStats()
    globalSatisfaction.value = res.satisfaction_rate ?? null
  } catch (error) {
    console.error('加载用户满意度失败', error)
  }
}

async function loadActiveTasks() {
  try {
    const res = unwrapApiPayload(await evaluationApi.listTasks({ page: 1, page_size: 50 }))
    const items = res?.items ?? []
    activeTasks.value = items.filter(task => task.status !== 'done')
  } catch (error) {
    console.error('加载评估任务失败', error)
  }
}

async function loadData() {
  await Promise.all([loadRuns(), loadTrend(), loadFeedbackStats(), loadActiveTasks()])
}

function handleEvalSetFocus() {
  if (selectedEvalSet.value && evalSetSearch.value === formatEvalSetLabel(selectedEvalSet.value)) {
    evalSetSearch.value = ''
  }
  showEvalSetOptions.value = true
}

function handleEvalSetBlur() {
  window.setTimeout(() => {
    showEvalSetOptions.value = false
    evalSetSearch.value = selectedEvalSet.value ? formatEvalSetLabel(selectedEvalSet.value) : ''
  }, 120)
}

function selectEvalSet(set: EvalSetInfo) {
  taskForm.eval_set_id = set.id
  evalSetSearch.value = formatEvalSetLabel(set)
  showEvalSetOptions.value = false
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

function pickLlmProvider(provider: string) {
  selectedLlmProvider.value = provider
  openDropdown.value = null
}

function pickLlmConfig(config: any) {
  selectedLlmConfig.value = config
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
    const firstConfig = llmConfigs.value[0]
    selectedLlmProvider.value = firstConfig.provider
    selectedLlmConfig.value = filteredLlmConfigs.value[0] ?? firstConfig
  }

  isInitializingTaskDefaults.value = false
}

function resetTaskSelections() {
  deploymentType.value = null
  selectedVectorDb.value = null
  selectedCollection.value = null
  selectedEmbeddingModel.value = null
  selectedLlmProvider.value = ''
  selectedLlmConfig.value = null
  evalSetSearch.value = ''
  showEvalSetOptions.value = false
  isInitializingTaskDefaults.value = false
  collections.value = []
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

function startTaskPolling() {
  if (pollingTimer) return

  pollingTimer = setInterval(async () => {
    try {
      const before = activeTasks.value.length
      await loadActiveTasks()
      const after = activeTasks.value.length
      if (before > 0 && after === 0) {
        await loadRuns()
        await loadTrend()
      }
      if (!activeTasks.value.some(task => !['done', 'failed'].includes(task.status))) {
        stopTaskPolling()
      }
    } catch (error) {
      console.error('轮询评估任务状态失败', error)
    }
  }, 3000)
}

function stopTaskPolling() {
  if (pollingTimer) {
    clearInterval(pollingTimer)
    pollingTimer = null
  }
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
    alert('请先完成必填配置')
    return
  }

  if (selectedCollection.value && compatibleEmbeddingModels.value.length === 0) {
    alert('当前知识库没有兼容的 Embedding 模型，请先完善知识库配置')
    return
  }

  submitting.value = true
  try {
    await evaluationApi.createTask({ ...taskForm })
    closeTaskDialog()
    await loadActiveTasks()
    startTaskPolling()
  } catch (error: unknown) {
    const err = error as { response?: { status?: number }; message?: string }
    if (err.response?.status === 409) {
      alert('该评估集正在运行，请等待完成后重试')
    } else {
      alert(`创建评估任务失败：${err.message || '未知错误'}`)
    }
  } finally {
    submitting.value = false
  }
}

function onFilterChange() {
  if (filterTimer.value) clearTimeout(filterTimer.value)
  filterTimer.value = setTimeout(() => {
    page.value = 1
    loadData()
  }, 400)
}

async function loadResults(runId: number) {
  if (resultMap.value[runId]) return
  try {
    const res = unwrapApiPayload(await evaluationApi.getResults(runId, { page_size: 200 }))
    resultMap.value[runId] = res?.items ?? []
  } catch (error) {
    console.error('加载逐题评估结果失败', error)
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
    if (selected.value.size >= 2) {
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

const trendDots = computed(() => {
  if (trendPoints.value.length === 0) return []
  const values = trendPoints.value.map(point => (
    (point as unknown as Record<string, number | null>)[activeMetric.value] ?? null
  ))
  const validValues = values.filter((value): value is number => value != null)
  if (validValues.length === 0) return []

  const minValue = Math.min(...validValues)
  const maxValue = Math.max(...validValues)
  const range = maxValue - minValue || 1
  const innerW = CHART_W - PADDING_L - PADDING_R
  const innerH = CHART_H - PADDING_T - PADDING_B
  const count = trendPoints.value.length

  return trendPoints.value.map((point, index) => {
    const rawValue = (point as unknown as Record<string, number | null>)[activeMetric.value] ?? null
    const x = PADDING_L + (index / Math.max(count - 1, 1)) * innerW
    const y = rawValue != null
      ? PADDING_T + innerH - ((rawValue - minValue) / range) * innerH
      : PADDING_T + innerH / 2
    const label = point.created_at ? point.created_at.slice(5, 10) : `#${point.id}`
    return { x, y, val: rawValue, name: point.name, label }
  })
})

const linePoints = computed(() => (
  trendDots.value
    .filter(point => point.val != null)
    .map(point => `${point.x},${point.y}`)
    .join(' ')
))

const yGridLines = computed(() => {
  if (trendDots.value.length === 0) return []
  const values = trendDots.value.map(point => point.val).filter((value): value is number => value != null)
  if (values.length === 0) return []
  const minValue = Math.min(...values)
  const maxValue = Math.max(...values)
  const range = maxValue - minValue || 1
  const innerH = CHART_H - PADDING_T - PADDING_B

  return [0, 0.25, 0.5, 0.75, 1].map(rate => ({
    val: minValue + rate * range,
    py: PADDING_T + innerH - rate * innerH,
  }))
})

function toY(value: number): number {
  const values = trendDots.value.map(point => point.val).filter((item): item is number => item != null)
  if (values.length === 0) return PADDING_T
  const minValue = Math.min(...values)
  const maxValue = Math.max(...values)
  const range = maxValue - minValue || 1
  const innerH = CHART_H - PADDING_T - PADDING_B
  return PADDING_T + innerH - ((value - minValue) / range) * innerH
}

const radarAxes = computed(() => (
  radarMetrics.map((metric, index) => {
    const angle = (index / radarMetrics.length) * 2 * Math.PI - Math.PI / 2
    const x = RADAR_CX + RADAR_R * Math.cos(angle)
    const y = RADAR_CY + RADAR_R * Math.sin(angle)
    const lx = RADAR_CX + (RADAR_R + 22) * Math.cos(angle)
    const ly = RADAR_CY + (RADAR_R + 22) * Math.sin(angle)
    return { x, y, lx, ly, label: metric.label }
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
  return (run as unknown as Record<string, number | null>)[key] ?? null
}

function radarDataPolygon(run: EvaluationRunInfo): string {
  return radarMetrics
    .map((metric, index) => {
      const value = getMetricVal(run, metric.key) ?? 0
      const clamped = Math.min(Math.max(value, 0), 1)
      const angle = (index / radarMetrics.length) * 2 * Math.PI - Math.PI / 2
      const radius = RADAR_R * clamped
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

watch(selectedEvalSet, set => {
  if (!showEvalSetOptions.value) {
    evalSetSearch.value = set ? formatEvalSetLabel(set) : ''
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

watch(selectedLlmProvider, provider => {
  const matches = llmConfigs.value.filter(config => config.provider === provider)
  if (!provider || matches.length === 0) {
    selectedLlmConfig.value = null
    taskForm.llm_provider = ''
    taskForm.llm_model = ''
    return
  }

  if (!selectedLlmConfig.value || selectedLlmConfig.value.provider !== provider) {
    selectedLlmConfig.value = matches[0]
  }
})

watch(selectedLlmConfig, config => {
  taskForm.llm_provider = config?.provider ?? ''
  taskForm.llm_model = config?.model_name ?? ''
})

onMounted(async () => {
  await loadData()
  if (activeTasks.value.some(task => !['done', 'failed'].includes(task.status))) {
    startTaskPolling()
  }
  document.addEventListener('click', closeDropdownOnOutsideClick)
})

onUnmounted(() => {
  stopTaskPolling()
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
  max-width: 1240px;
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
.metric-tab,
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

.metric-tabs {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.metric-tab,
.segmented-option {
  padding: 7px 12px;
  border: 1px solid var(--border);
  background: var(--surface-soft);
  color: var(--text-muted);
}

.metric-tab.active,
.segmented-option.active {
  background: #111111;
  color: #ffffff;
  border-color: #111111;
}

.chart-area {
  width: 100%;
  padding-top: 8px;
}

.trend-svg,
.radar-svg {
  width: 100%;
  height: auto;
}

.grid-line { stroke: #ecece6; stroke-width: 1; }
.axis-label { font-size: 11px; fill: #808078; }
.trend-line { stroke: #4a90e2; stroke-width: 2; }
.trend-dot { fill: #4a90e2; cursor: pointer; }
.trend-dot:hover { fill: #2171c7; }
.tooltip-bg { fill: #111111; opacity: 0.92; }
.tooltip-text { font-size: 11px; fill: #ffffff; }
.satisfaction-line { stroke: #ef8c38; stroke-width: 1.5; stroke-dasharray: 4 4; }
.satisfaction-label { font-size: 11px; fill: #ef8c38; }
.legend-metric-line { fill: #4a90e2; }
.legend-satisfaction-line { fill: #ef8c38; }

.chart-empty,
.loading,
.empty {
  padding: 40px 20px;
  text-align: center;
  color: var(--text-muted);
}

.task-progress-item {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 14px 16px;
  border: 1px solid var(--border);
  border-radius: 16px;
  background: var(--surface-soft);
}

.task-progress-item + .task-progress-item {
  margin-top: 12px;
}

.task-progress-header {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.task-info {
  font-size: 13px;
  color: var(--text);
}

.task-status-done,
.task-status-failed,
.task-status-running {
  font-size: 12px;
  font-weight: 700;
}

.task-status-done { color: #207a45; }
.task-status-failed { color: #b43a3a; }
.task-status-running { color: #3159b8; }

.progress-bar-wrap {
  width: 100%;
  height: 8px;
  overflow: hidden;
  border-radius: 999px;
  background: #ededeb;
}

.progress-bar-fill {
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #111111 0%, #606060 100%);
}

.task-detail {
  font-size: 12px;
  color: var(--text-muted);
}

.task-error-msg {
  display: inline-block;
  margin-left: 8px;
  color: #b43a3a;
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

.pagination button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.radar-container {
  display: grid;
  grid-template-columns: minmax(260px, 360px) minmax(0, 1fr);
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
  width: min(1080px, 100%);
  max-height: calc(100vh - 48px);
  overflow: auto;
  border: 1px solid var(--border);
  border-radius: 28px;
  background: #ffffff;
  box-shadow: 0 32px 80px rgba(0, 0, 0, 0.18);
  padding: 30px 32px;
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
  margin-top: 22px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.dialog-layout {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-items: start;
}

.dialog-layout > .form-error-banner {
  grid-column: 1 / -1;
}

.dialog-section {
  padding: 16px;
  border: 1px solid var(--border);
  border-radius: 18px;
  background: var(--surface-soft);
}

.section-span-2 {
  grid-column: 1 / -1;
}

.section-title {
  margin: 0 0 12px;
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
  width: 100%;
  padding: 10px 12px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: var(--text);
  text-align: left;
  cursor: pointer;
}

.search-select-option:hover {
  background: var(--surface-soft);
}

.search-select-primary,
.selection-summary {
  word-break: break-word;
}

.selection-summary {
  color: #4f4f48;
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
  background: var(--surface-soft);
  font-weight: 600;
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
  margin-bottom: 14px;
}

.dialog-actions {
  margin-top: 24px;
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

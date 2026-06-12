import sys
import re

file_path = "graphrag_app/web/src/pages/graph-rag/configuration/QAConfigDefaults.vue"
with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

# Define the full clean block for Retrieval Section
clean_retrieval_section = """
          <!-- 检索配置 -->
          <section v-show="activeTab === 'retrieval'" class="rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
            <div class="flex items-center justify-between mb-4">
              <div>
                <h3 class="text-lg font-bold text-cyan-600 flex items-center gap-2">
                  <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
                  </svg>
                  检索配置
                </h3>
                <p class="mt-1 text-sm leading-6 text-gray-500">查询重写、向量检索、BM25 混合与 Rerank 配置</p>
              </div>
            </div>

            <div class="flex gap-6">
              <!-- 左侧：配置控件 -->
              <div class="w-[65%] min-w-0 space-y-6 pb-6">

                <!-- 阶段 1：查询预处理 -->
                <div class="space-y-2">
                  <div @click="stage1Expanded = !stage1Expanded" 
                       class="flex items-center justify-between cursor-pointer p-2 rounded-lg transition-all border border-transparent"
                       :class="stage1Expanded ? 'bg-amber-50 border-amber-100 shadow-sm' : 'bg-gray-50 hover:bg-gray-100 border-gray-100'">
                    <div class="flex items-center gap-3">
                      <div class="w-1 h-6 rounded-full transition-colors" :class="stage1Expanded ? 'bg-amber-500' : 'bg-gray-300'"></div>
                      <div>
                        <h3 class="text-[12px] font-bold uppercase tracking-wider flex items-center gap-2"
                            :class="stage1Expanded ? 'text-amber-800' : 'text-gray-500'">
                          阶段 1：查询预处理
                        </h3>
                        <p v-if="!stage1Expanded" class="text-[10px] text-gray-400 mt-0.5 font-normal lowercase">查询改写与语义扩展配置</p>
                      </div>
                    </div>
                    <div class="flex items-center gap-2">
                      <span v-if="!stage1Expanded" class="text-[10px] text-amber-600 bg-amber-100/50 px-1.5 py-0.5 rounded font-medium">点击展开配置</span>
                      <svg class="w-4 h-4 transition-transform duration-300" :class="stage1Expanded ? 'rotate-180 text-amber-500' : 'text-gray-400'" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" /></svg>
                    </div>
                  </div>
                  <div v-if="stage1Expanded" class="pl-8 space-y-3 mt-2 animate-in fade-in slide-in-from-left-1 duration-200">

                    <!-- 卡片 1：查询重写 -->
                    <div class="border rounded-xl p-3 transition-colors shadow-sm" 
                         :class="config.retrieval_config.rewrite_scene?.enabled ? 'border-amber-400 bg-amber-50/30 ring-1 ring-amber-400/10 shadow-sm' : 'border-dashed border-gray-300 bg-gray-50/30'">
                      <div class="flex items-center justify-between">
                        <div class="flex items-center gap-3">
                          <div class="w-7 h-7 rounded-lg flex items-center justify-center transition-opacity" :class="config.retrieval_config.rewrite_scene?.enabled ? 'bg-amber-100 text-amber-600' : 'bg-gray-100 text-gray-400 opacity-50'">
                            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" /></svg>
                          </div>
                          <div>
                            <h4 class="text-sm font-semibold transition-colors" :class="config.retrieval_config.rewrite_scene?.enabled ? 'text-amber-700' : 'text-gray-400'">查询重写</h4>
                            <p class="text-xs text-gray-400 mt-0.5">独立 LLM 优化改写查询，提升检索效果</p>
                          </div>
                        </div>
                        <label class="relative inline-flex items-center cursor-pointer shrink-0">
                          <input type="checkbox" class="sr-only peer" :checked="config.retrieval_config.rewrite_scene?.enabled" @change="toggleRewriteScene(($event.target as HTMLInputElement).checked)">
                          <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-amber-300 rounded-full peer peer-checked:bg-amber-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                        </label>
                      </div>
                      <div v-if="config.retrieval_config.rewrite_scene?.enabled" class="mt-3 pt-3 border-t border-amber-200/60">
                        <LLMSceneSelector
                          v-model:llm-config-id="config.retrieval_config.rewrite_scene.llm_config_id"
                          v-model:params="rewriteSceneLlmParametersEditor"
                          v-model:prompt-template-id="config.retrieval_config.rewrite_scene.prompt_template_id"
                          :show-prompt-template="true"
                          :llm-list="availableLLMs"
                          :template-list="availableTemplates"
                          :loading-llm="loadingLLMs"
                          :loading-templates="loadingTemplates"
                          model-placeholder="请选择重写模型"
                          @parse-error="rewriteSceneLlmParseError = $event"
                        />
                      </div>
                    </div>

                    <!-- 卡片 2：查询扩展 -->
                    <div class="border rounded-xl p-3 transition-colors shadow-sm" 
                         :class="config.retrieval_config.query_expansion_enabled ? 'border-cyan-400 bg-cyan-50/30 ring-1 ring-cyan-400/10 shadow-sm' : 'border-dashed border-gray-300 bg-gray-50/30'">
                      <div class="flex items-center justify-between">
                        <div class="flex items-center gap-3">
                          <div class="w-7 h-7 rounded-lg flex items-center justify-center transition-opacity" :class="config.retrieval_config.query_expansion_enabled ? 'bg-cyan-100 text-cyan-600' : 'bg-gray-100 text-gray-400 opacity-50'">
                            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h8m-8 6h16" /></svg>
                          </div>
                          <div>
                            <h4 class="text-sm font-semibold transition-colors" :class="config.retrieval_config.query_expansion_enabled ? 'text-cyan-700' : 'text-gray-400'">查询扩展</h4>
                            <p class="text-xs text-gray-400 mt-0.5">独立 LLM 生成语义变体，多路 RRF 融合</p>
                          </div>
                        </div>
                        <label class="relative inline-flex items-center cursor-pointer shrink-0">
                          <input type="checkbox" class="sr-only peer" :checked="config.retrieval_config.query_expansion_enabled" @change="toggleQueryExpansion(($event.target as HTMLInputElement).checked)">
                          <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-cyan-300 rounded-full peer peer-checked:bg-cyan-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                        </label>
                      </div>
                      <div v-if="config.retrieval_config.query_expansion_enabled" class="mt-3 pt-3 border-t border-cyan-200/60">
                        <LLMSceneSelector
                          v-model:llm-config-id="config.retrieval_config.expansion_scene!.llm_config_id"
                          v-model:params="expansionSceneLlmParametersEditor"
                          :llm-list="availableLLMs"
                          :loading-llm="loadingLLMs"
                          model-placeholder="请选择扩展模型"
                          @parse-error="expansionSceneLlmParseError = $event"
                        >
                          <template #extra>
                            <div class="flex flex-wrap items-center gap-3">
                              <label class="text-xs font-medium text-gray-700 shrink-0">变体数</label>
                              <input
                                v-model.number="config.retrieval_config.query_expansion_count"
                                type="number" min="1" max="4"
                                class="w-16 px-2 py-1 text-xs border border-gray-300 rounded-lg focus:ring-1 focus:ring-cyan-500 focus:border-cyan-500"
                              >
                              <span class="text-xs leading-6 text-cyan-600">
                                生成 {{ config.retrieval_config.query_expansion_count ?? 2 }} 个变体
                              </span>
                            </div>
                          </template>
                        </LLMSceneSelector>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- 阶段 2：知识召回 -->
                <div class="space-y-2">
                  <div @click="stage2Expanded = !stage2Expanded" 
                       class="flex items-center justify-between cursor-pointer p-2 rounded-lg transition-all border border-transparent mt-4"
                       :class="stage2Expanded ? 'bg-blue-50 border-blue-100 shadow-sm' : 'bg-gray-50 hover:bg-gray-100 border-gray-100'">
                    <div class="flex items-center gap-3">
                      <div class="w-1 h-6 rounded-full transition-colors" :class="stage2Expanded ? 'bg-blue-500' : 'bg-gray-300'"></div>
                      <div>
                        <h3 class="text-[12px] font-bold uppercase tracking-wider flex items-center gap-2"
                            :class="stage2Expanded ? 'text-blue-800' : 'text-gray-500'">
                          阶段 2：知识召回
                        </h3>
                        <p v-if="!stage2Expanded" class="text-[10px] text-gray-400 mt-0.5 font-normal lowercase">向量检索与混合召回参数</p>
                      </div>
                    </div>
                    <div class="flex items-center gap-2">
                      <span v-if="!stage2Expanded" class="text-[10px] text-blue-600 bg-blue-100/50 px-1.5 py-0.5 rounded font-medium">点击展开配置</span>
                      <svg class="w-4 h-4 transition-transform duration-300" :class="stage2Expanded ? 'rotate-180 text-blue-500' : 'text-gray-400'" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" /></svg>
                    </div>
                  </div>
                  <div v-if="stage2Expanded" class="pl-8 space-y-3 mt-2 animate-in fade-in slide-in-from-left-1 duration-200">

                    <!-- 基础卡片：向量检索 -->
                    <div class="border border-blue-400 bg-blue-50/30 rounded-xl p-3 shadow-sm ring-1 ring-blue-400/10">
                      <div class="flex items-center gap-3 mb-4 transition-opacity">
                        <div class="w-7 h-7 rounded-lg bg-blue-100 text-blue-600 flex items-center justify-center">
                          <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" /></svg>
                        </div>
                        <div>
                          <h4 class="text-sm font-semibold text-blue-800">向量检索 (基础配置)</h4>
                          <p class="text-xs text-blue-600/80 mt-0.5">从向量库召回的基础参数设置</p>
                        </div>
                      </div>
                      <div class="grid grid-cols-2 md:grid-cols-4 gap-4 bg-white/60 p-3 rounded-lg border border-blue-100/50 shadow-inner">
                        <div class="flex flex-col gap-1">
                          <label class="text-[11px] font-medium text-blue-600/70 uppercase">候选数 Top-N</label>
                          <input v-model.number="config.retrieval_config.retrieve_n" type="number" min="10" max="1000" class="w-full px-2 py-1 border border-blue-200 rounded focus:ring-1 focus:ring-blue-400 focus:border-blue-400 text-sm outline-none">
                        </div>
                        <div class="flex flex-col gap-1">
                          <label class="text-[11px] font-medium text-blue-600/70 uppercase">召回数 Top-K</label>
                          <input v-model.number="config.retrieval_config.top_k" type="number" min="1" :max="config.retrieval_config.retrieve_n || 10" class="w-full px-2 py-1 border border-blue-200 rounded focus:ring-1 focus:ring-blue-400 focus:border-blue-400 text-sm outline-none">
                        </div>
                        <div class="flex flex-col gap-1 col-span-2">
                          <div class="flex justify-between items-center mb-1">
                             <label class="text-[11px] font-medium text-blue-600/70 uppercase">相似度阈值</label>
                             <span class="text-xs font-bold text-blue-600">{{ (config.retrieval_config.similarity_threshold || 0).toFixed(2) }}</span>
                          </div>
                          <input v-model.number="config.retrieval_config.similarity_threshold" type="range" min="0" max="1" step="0.01" class="w-full h-1.5 bg-blue-100 rounded-lg appearance-none cursor-pointer accent-blue-600" :style="getRangeStyle(config.retrieval_config.similarity_threshold, 0, 1, '#2563eb')">
                        </div>
                      </div>
                    </div>

                    <!-- 卡片 3：BM25 混合检索 -->
                    <div class="border rounded-xl p-3 transition-colors shadow-sm" 
                         :class="config.retrieval_config.enable_hybrid_search ? 'border-indigo-400 bg-indigo-50/30 ring-1 ring-indigo-400/10 shadow-sm' : 'border-dashed border-gray-300 bg-gray-50/30'">
                      <div class="flex items-center justify-between">
                        <div class="flex items-center gap-3">
                          <div class="w-7 h-7 rounded-lg flex items-center justify-center transition-opacity" :class="config.retrieval_config.enable_hybrid_search ? 'bg-indigo-100 text-indigo-600' : 'bg-gray-100 text-gray-400 opacity-50'">
                            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" /></svg>
                          </div>
                          <div>
                            <h4 class="text-sm font-semibold transition-colors" :class="config.retrieval_config.enable_hybrid_search ? 'text-indigo-700' : 'text-gray-400'">BM25 混合检索</h4>
                            <p class="text-xs text-gray-400 mt-0.5">稀疏与稠密向量并行召回，服务端 RRF 融合</p>
                          </div>
                        </div>
                        <label class="relative inline-flex items-center cursor-pointer shrink-0">
                          <input v-model="config.retrieval_config.enable_hybrid_search" type="checkbox" class="sr-only peer">
                          <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-indigo-300 rounded-full peer peer-checked:bg-indigo-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                        </label>
                      </div>
                      <div v-if="config.retrieval_config.enable_hybrid_search" class="mt-3 pt-3 border-t border-indigo-200/60 flex flex-wrap items-center gap-3">
                        <label class="text-xs font-medium text-gray-700 shrink-0">降级策略</label>
                        <select v-model="config.retrieval_config.hybrid_fallback_strategy" class="px-2 py-1 text-xs border border-gray-300 rounded-lg focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500">
                          <option value="dense_only">静默降级为纯向量检索（推荐）</option>
                          <option value="reject">不支持时直接报错</option>
                        </select>
                        <span class="text-[10px] text-gray-400">当前向量库不支持混合检索时的处理方式</span>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- 阶段 3：精排与后处理 -->
                <div class="space-y-2">
                  <div @click="stage3Expanded = !stage3Expanded" 
                       class="flex items-center justify-between cursor-pointer p-2 rounded-lg transition-all border border-transparent mt-4"
                       :class="stage3Expanded ? 'bg-green-50 border-green-100 shadow-sm' : 'bg-gray-50 hover:bg-gray-100 border-gray-100'">
                    <div class="flex items-center gap-3">
                      <div class="w-1 h-6 rounded-full transition-colors" :class="stage3Expanded ? 'bg-green-500' : 'bg-gray-300'"></div>
                      <div>
                        <h3 class="text-[12px] font-bold uppercase tracking-wider flex items-center gap-2"
                            :class="stage3Expanded ? 'text-green-800' : 'text-gray-500'">
                          阶段 3：精排与后处理
                        </h3>
                        <p v-if="!stage3Expanded" class="text-[10px] text-gray-400 mt-0.5 font-normal lowercase">Rerank 排序与文档分级质量控制</p>
                      </div>
                    </div>
                    <div class="flex items-center gap-2">
                      <span v-if="!stage3Expanded" class="text-[10px] text-green-600 bg-green-100/50 px-1.5 py-0.5 rounded font-medium">点击展开配置</span>
                      <svg class="w-4 h-4 transition-transform duration-300" :class="stage3Expanded ? 'rotate-180 text-green-500' : 'text-gray-400'" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" /></svg>
                    </div>
                  </div>
                  <div v-if="stage3Expanded" class="pl-8 space-y-3 mt-2 animate-in fade-in slide-in-from-left-1 duration-200">

                    <!-- 卡片 5：Rerank 精排 -->
                    <div class="border rounded-xl p-3 transition-colors shadow-sm" 
                         :class="enableRerank ? 'border-green-400 bg-green-50/30 ring-1 ring-green-400/10 shadow-sm' : 'border-dashed border-gray-300 bg-gray-50/30'">
                      <div class="flex items-center justify-between">
                        <div class="flex items-center gap-3">
                          <div class="w-7 h-7 rounded-lg flex items-center justify-center transition-opacity" :class="enableRerank ? 'bg-green-100 text-green-600' : 'bg-gray-100 text-gray-400 opacity-50'">
                            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 16V4m0 0L3 8m4-4l4 4m6 0v12m0 0l4-4m-4 4l-4-4" /></svg>
                          </div>
                          <div>
                            <h4 class="text-sm font-semibold transition-colors" :class="enableRerank ? 'text-green-700' : 'text-gray-400'">Rerank 精排</h4>
                            <p class="text-xs text-gray-400 mt-0.5">调用重排序模型，过滤无关内容并输出高相关性结果</p>
                          </div>
                        </div>
                        <label class="relative inline-flex items-center cursor-pointer shrink-0">
                          <input v-model="enableRerank" type="checkbox" class="sr-only peer">
                          <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-green-300 rounded-full peer peer-checked:bg-green-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                        </label>
                      </div>
                      <div v-if="enableRerank" class="mt-3 pt-3 border-t border-green-200/60 flex flex-wrap items-center gap-3 bg-white/40 p-3 rounded-lg border border-green-50">
                        <label class="text-xs font-medium text-gray-700">模型</label>
                        <select v-model.number="config.retrieval_config.rerank_model_id" class="w-48 px-2 py-1 text-xs border border-gray-300 rounded-lg focus:ring-1 focus:ring-green-500 focus:border-green-500" :disabled="loadingRerankModels">
                          <option :value="undefined">{{ loadingRerankModels ? '加载中' : '请选择模型' }}</option>
                          <option v-for="model in availableRerankModels" :key="model.id" :value="model.id">{{ rerankModelLabel(model) }}</option>
                        </select>

                        <label class="text-xs font-medium text-gray-700 ml-2">返回条数</label>
                        <input v-model.number="config.retrieval_config.rerank_top_n" type="number" min="1" :max="config.retrieval_config.top_k || 5" class="w-16 px-2 py-1 text-xs border border-gray-300 rounded-lg focus:ring-1 focus:ring-green-500 focus:border-green-500">

                        <label class="text-[11px] font-semibold text-green-600 ml-2 uppercase">阈值</label>
                        <input v-model.number="config.retrieval_config.rerank_threshold" type="range" min="0" max="1" step="0.01" class="w-20 h-1 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-green-600" :style="getRangeStyle(config.retrieval_config.rerank_threshold, 0, 1, '#10b981')">
                        <span class="text-xs font-semibold text-green-600 w-8">{{ (config.retrieval_config.rerank_threshold || 0).toFixed(2) }}</span>
                      </div>
                    </div>

                    <!-- 卡片 6：父块上下文注入 -->
                    <div class="border rounded-xl p-3 transition-colors shadow-sm" 
                         :class="config.retrieval_config.enable_parent_context ? 'border-sky-400 bg-sky-50/30 ring-1 ring-sky-400/10 shadow-sm' : 'border-dashed border-gray-300 bg-gray-50/30'">
                      <div class="flex items-center justify-between">
                        <div class="flex items-center gap-3">
                          <div class="w-7 h-7 rounded-lg flex items-center justify-center transition-opacity" :class="config.retrieval_config.enable_parent_context ? 'bg-sky-100 text-sky-600' : 'bg-gray-100 text-gray-400 opacity-50'">
                            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 8V6a2 2 0 012-2h2M4 16v2a2 2 0 002 2h2m8-16h2a2 2 0 012 2v2m-4 12h2a2 2 0 002-2v-2" /></svg>
                          </div>
                          <div>
                            <h4 class="text-sm font-semibold transition-colors" :class="config.retrieval_config.enable_parent_context ? 'text-sky-700' : 'text-gray-400'">父块上下文注入 (Small-to-Big)</h4>
                            <p class="text-xs text-gray-400 mt-0.5">命中子块后注入完整父块提升回答忠实度</p>
                          </div>
                        </div>
                        <label class="relative inline-flex items-center cursor-pointer shrink-0">
                          <input v-model="config.retrieval_config.enable_parent_context" type="checkbox" class="sr-only peer">
                          <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-sky-300 rounded-full peer peer-checked:bg-sky-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                        </label>
                      </div>
                      <div v-if="config.retrieval_config.enable_parent_context" class="mt-3 pt-3 border-t border-sky-200/60 flex flex-wrap items-center gap-3">
                        <label class="text-xs font-medium text-gray-700 shrink-0">父块 Token 总预算</label>
                        <input v-model.number="config.retrieval_config.parent_max_tokens" type="number" min="512" max="64000" step="512" class="w-20 px-2 py-1 text-xs border border-gray-300 rounded-lg focus:ring-1 focus:ring-sky-500 focus:border-sky-500">
                        <span class="text-[10px] text-gray-400">超出预算将截断或回退为子块</span>
                      </div>
                    </div>

                    <!-- 卡片 7：文档分级与纠错 (CRAG) -->
                    <div class="border rounded-xl p-3 transition-colors shadow-sm" 
                         :class="config.retrieval_config.grading_scene?.enabled ? 'border-amber-400 bg-amber-50/30 ring-1 ring-amber-400/10 shadow-sm' : 'border-dashed border-gray-300 bg-gray-50/30'">
                      <div class="flex items-center justify-between">
                        <div class="flex items-center gap-3">
                          <div class="w-7 h-7 rounded-lg flex items-center justify-center transition-opacity" :class="config.retrieval_config.grading_scene?.enabled ? 'bg-amber-100 text-amber-600' : 'bg-gray-100 text-gray-400 opacity-50'">
                            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4" /></svg>
                          </div>
                          <div>
                            <h4 class="text-sm font-semibold transition-colors" :class="config.retrieval_config.grading_scene?.enabled ? 'text-amber-700' : 'text-gray-400'">文档分级与纠错 (CRAG)</h4>
                            <p class="text-xs text-gray-400 mt-0.5">对结果打分，触发兜底或激活纠错循环重新检索</p>
                          </div>
                        </div>
                        <label class="relative inline-flex items-center cursor-pointer shrink-0">
                          <input type="checkbox" class="sr-only peer" :checked="config.retrieval_config.grading_scene?.enabled ?? false" @change="toggleGradingScene(($event.target as HTMLInputElement).checked)">
                          <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-amber-300 rounded-full peer peer-checked:bg-amber-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                        </label>
                      </div>

                      <div v-if="config.retrieval_config.grading_scene?.enabled" class="mt-3 pt-3 border-t border-amber-200/60 space-y-3">
                        <!-- 基础分级配置 -->
                        <div class="bg-white/60 p-3 rounded-lg border border-amber-100">
                          <LLMSceneSelector
                            v-model:llm-config-id="config.retrieval_config.grading_scene!.llm_config_id"
                            v-model:params="gradingSceneLlmParametersEditor"
                            v-model:prompt-template-id="config.retrieval_config.grading_scene!.prompt_template_id"
                            :show-prompt-template="true"
                            :llm-list="availableLLMs"
                            :template-list="availableTemplates"
                            :loading-llm="loadingLLMs"
                            :loading-templates="loadingTemplates"
                            @parse-error="gradingSceneLlmParseError = $event"
                          />
                          <div class="flex flex-wrap items-center gap-3 mt-3 pt-3 border-t border-amber-100/50">
                            <label class="text-xs font-semibold text-amber-600 shrink-0 uppercase">兜底阈值</label>
                            <input v-model.number="config.retrieval_config.grading_scene!.irrelevant_threshold" type="range" min="0" max="100" step="10" class="w-32 h-1 rounded-lg appearance-none cursor-pointer accent-amber-500" :style="getRangeStyle(config.retrieval_config.grading_scene!.irrelevant_threshold ?? 100, 0, 100, '#f59e0b')">
                            <span class="text-xs font-semibold text-amber-600 w-10">{{ config.retrieval_config.grading_scene!.irrelevant_threshold ?? 100 }}%</span>
                            <span class="text-[10px] text-gray-400">无关占比达到此值时触发兜底回复或重试</span>
                          </div>
                        </div>

                        <!-- CRAG 纠错循环 -->
                        <div class="bg-red-50/30 p-3 rounded-lg border border-red-100">
                          <div class="flex items-center justify-between mb-2">
                            <div class="flex items-center gap-2">
                              <svg class="w-3.5 h-3.5 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" /></svg>
                              <h5 class="text-xs font-semibold text-red-600">CRAG 纠错循环</h5>
                            </div>
                            <label class="relative inline-flex items-center cursor-pointer shrink-0">
                              <input type="checkbox" class="sr-only peer" :checked="cragEnabled" @change="cragEnabled = ($event.target as HTMLInputElement).checked">
                              <div class="w-9 h-5 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-red-300 rounded-full peer peer-checked:bg-red-500"></div>
                              <div class="absolute top-[2px] left-[2px] bg-white border border-gray-300 rounded-full h-4 w-4 transition-all peer-checked:translate-x-4 peer-checked:border-transparent shadow-sm"></div>
                            </label>
                          </div>
                          <p class="text-[11px] text-gray-500 mb-2">当触发兜底条件时，不直接回复，而是执行「查询重写 + 重新检索」的循环。</p>

                          <div v-if="cragEnabled" class="flex flex-col gap-2 mt-2 pt-2 border-t border-red-100/50">
                            <div class="flex items-center gap-3">
                              <label class="text-xs text-gray-700 font-medium">最大纠错轮次</label>
                              <div class="flex gap-1">
                                <button v-for="n in [1, 2, 3, 4, 5]" :key="n" type="button" @click="(config.retrieval_config as any).crag_config.max_correction_rounds = n" 
                                        class="w-6 h-6 rounded text-[11px] font-medium border transition-colors" 
                                        :class="(config.retrieval_config as any).crag_config?.max_correction_rounds === n ? 'bg-red-500 text-white border-red-500' : 'bg-white text-gray-500 border-gray-200 hover:border-red-300'">
                                  {{ n }}
                                </button>
                              </div>
                            </div>
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- 配置说明 -->
                <div class="rounded-xl border border-gray-200 bg-gray-50 p-4 mt-6">
                  <p class="mb-2 text-[13px] font-semibold text-gray-600">配置说明</p>
                  <div class="grid grid-cols-2 gap-x-4 gap-y-2 text-[12px] leading-5 text-gray-500">
                    <p>• <strong>查询重写</strong>: LLM 优化改写查询，提升检索精度</p>
                    <p>• <strong>查询扩展</strong>: 生成语义变体，多路检索后 RRF 融合</p>
                    <p>• <strong>N / K</strong>: 检索候选数 / 最终返回数量 (K ≤ N)</p>
                    <p>• <strong>相似度阈值</strong>: 0 = 不过滤</p>
                    <p>• <strong>混合检索</strong>: 需向量库支持（如 Milvus / DashVector）</p>
                    <p>• <strong>Rerank</strong>: 重排序提高相关性，会增加部分延迟</p>
                    </div>
                    </div>
                    </div>

                    <!-- 右侧：检索执行流程 -->
                    <div class="shrink-0 xl:w-[35%]">
                    <div class="sticky top-6 rounded-xl border border-gray-200 bg-gradient-to-b from-gray-50 to-white p-4">
                    <h4 class="mb-3 text-[15px] font-bold text-gray-700 text-center">检索执行流程</h4>
                    <div class="flex flex-col items-center">

                    <!-- 起点 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-gray-600 flex items-center justify-center shrink-0">
                        <svg class="w-3.5 h-3.5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 11c0 3.517-1.009 6.799-2.753 9.571m-3.44-2.04l.054-.09A10.003 10.003 0 0012 3c1.268 0 2.39.234 3.468.657m-3.468 2.343L12 6m0 14a8.967 8.967 0 01-3.064-1.536M12 14v4M12 14a2 2 0 100-4 2 2 0 000 4z" />
                        </svg>
                      </div>
                      <div class="flex-1 bg-gray-100 rounded-lg px-2 py-1.5 border border-gray-200">
                        <p class="text-sm font-semibold text-gray-700">检索输入</p>
                        <p class="text-[13px] leading-5 text-gray-500">原始问题或经过「记忆消解」后的重写问题</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Phase 1: 查询预处理 -->
                    <div class="w-full mb-1">
                      <span class="text-[11px] font-semibold text-amber-600 bg-amber-50 border border-amber-200 rounded px-2 py-0.5">阶段一：查询预处理</span>
                    </div>

                    <!-- 查询重写/扩展 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-amber-500 flex items-center justify-center shrink-0">
                        <span class="text-xs font-bold text-white">1</span>
                      </div>
                      <div class="flex-1 bg-amber-50 rounded-lg px-2 py-1.5 border border-amber-200">
                        <p class="text-sm font-semibold text-amber-700">查询改写与扩展</p>
                        <p class="text-[13px] leading-5 text-amber-600">
                          <span v-if="config.retrieval_config.rewrite_scene?.enabled">执行「查询重写」优化意图；</span>
                          <span v-if="config.retrieval_config.query_expansion_enabled">生成 {{ config.retrieval_config.query_expansion_count }} 个语义变体，开启多路检索。</span>
                          <span v-if="!config.retrieval_config.rewrite_scene?.enabled && !config.retrieval_config.query_expansion_enabled">未开启，直接进入检索。</span>
                        </p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Phase 2: 知识召回 -->
                    <div class="w-full mb-1">
                      <span class="text-[11px] font-semibold text-blue-600 bg-blue-50 border border-blue-200 rounded px-2 py-0.5">阶段二：知识召回与融合</span>
                    </div>

                    <!-- 召回执行 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-blue-500 flex items-center justify-center shrink-0">
                        <span class="text-xs font-bold text-white">2</span>
                      </div>
                      <div class="flex-1 bg-blue-50 rounded-lg px-2 py-1.5 border border-blue-200">
                        <p class="text-sm font-semibold text-blue-700">多路并行召回</p>
                        <p class="text-[13px] leading-5 text-blue-600">
                          并发执行向量检索{{ config.retrieval_config.enable_hybrid_search ? '与 BM25 检索' : '' }}；
                          每路取 Top-{{ config.retrieval_config.retrieve_n }} 候选。
                        </p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- RRF 融合 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-blue-500 flex items-center justify-center shrink-0">
                        <span class="text-xs font-bold text-white">3</span>
                      </div>
                      <div class="flex-1 bg-blue-50 rounded-lg px-2 py-1.5 border border-blue-200">
                        <p class="text-sm font-semibold text-blue-700">RRF 融合去重</p>
                        <p class="text-[13px] leading-5 text-blue-600">合并多路结果，计算互惠排名分数，保留 Top-{{ config.retrieval_config.retrieve_n }} 候选池。</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Phase 3: 精排与处理 -->
                    <div class="w-full mb-1">
                      <span class="text-[11px] font-semibold text-green-600 bg-green-50 border border-green-200 rounded px-2 py-0.5">阶段三：精排与后处理</span>
                    </div>

                    <!-- Rerank -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-green-500 flex items-center justify-center shrink-0">
                        <span class="text-xs font-bold text-white">4</span>
                      </div>
                      <div class="flex-1 bg-green-50 rounded-lg px-2 py-1.5 border border-green-200">
                        <div class="flex items-center justify-between">
                          <p class="text-sm font-semibold text-green-700">Rerank 重排序</p>
                          <span v-if="enableRerank" class="text-[10px] text-green-500 font-bold uppercase">Active</span>
                        </div>
                        <p class="text-[13px] leading-5 text-green-600">
                          <span v-if="enableRerank">调用精排模型，筛选 Top-{{ config.retrieval_config.rerank_top_n }} 核心结果。</span>
                          <span v-else>未开启精排，直接截取 Top-{{ config.retrieval_config.top_k }}。</span>
                        </p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- 父块注入 -->
                    <div v-if="config.retrieval_config.enable_parent_context" class="w-full">
                      <div class="flex items-center gap-2 w-full">
                        <div class="w-7 h-7 rounded-full bg-sky-500 flex items-center justify-center shrink-0">
                          <span class="text-xs font-bold text-white">5</span>
                        </div>
                        <div class="flex-1 bg-sky-50 rounded-lg px-2 py-1.5 border border-sky-200">
                          <p class="text-sm font-semibold text-sky-700">父块上下文注入</p>
                          <p class="text-[13px] leading-5 text-sky-600">将命中子块替换为完整父块（预算: {{ config.retrieval_config.parent_max_tokens }} tokens）。</p>
                        </div>
                      </div>
                      <svg class="w-4 h-5 text-gray-400 my-0.5 mx-auto" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>
                    </div>

                    <!-- CRAG -->
                    <div v-if="config.retrieval_config.grading_scene?.enabled" class="w-full">
                      <div class="flex items-center gap-2 w-full">
                        <div class="w-7 h-7 rounded-full bg-amber-500 flex items-center justify-center shrink-0">
                          <span class="text-xs font-bold text-white">6</span>
                        </div>
                        <div class="flex-1 bg-amber-50 rounded-lg px-2 py-1.5 border border-amber-200">
                          <p class="text-sm font-semibold text-amber-700">文档分级与纠错 (CRAG)</p>
                          <p class="text-[13px] leading-5 text-amber-600">
                            打分验证相关性；
                            <span v-if="cragEnabled">若分值过低将触发 {{ (config.retrieval_config as any).crag_config?.max_correction_rounds }} 轮纠错。</span>
                          </p>
                        </div>
                      </div>
                      <svg class="w-4 h-5 text-gray-400 my-0.5 mx-auto" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>
                    </div>

                    <!-- 输出 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-blue-500 flex items-center justify-center shrink-0">
                        <svg class="w-3.5 h-3.5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                        </svg>
                      </div>
                      <div class="flex-1 bg-blue-50 rounded-lg px-2 py-1.5 border border-blue-200">
                        <p class="text-sm font-semibold text-blue-700">最终 Context 注入 LLM</p>
                        <p class="text-[13px] leading-5 text-blue-600">完成检索管线，进入生成阶段。</p>
                      </div>
                    </div>
                    </div>

                    <div class="mt-4 pt-3 border-t border-gray-200">
                    <p class="text-[13px] leading-6 text-gray-500">
                      <span class="font-semibold text-gray-600">多路并行：</span>向量检索与 BM25（若开启）在阶段二并行执行，提升吞吐量。<br>
                      <span class="font-semibold text-gray-600">RRF 融合：</span>采用互惠排名融合算法，消除不同打分量级的差异。<br>
                      <span class="font-semibold text-gray-600">Rerank：</span>由专门的 Cross-Encoder 模型执行，计算 Query 与 Chunk 的真实相关性。<br>
                      <span v-if="config.retrieval_config.enable_parent_context" class="font-semibold text-gray-600">Small-to-Big：</span>通过子块命中保证召回率，通过父块注入保证语义完整性。
                    </p>
                    </div>
                    </div>
                    </div>
                    </div>

# Extract the context around the target section to replace
pattern = r'<!-- 检索配置 -->\s*<section v-show="activeTab === \'retrieval\'".*?<!-- 辅助 LLM 配置 -->'
# Note: Since the file is large and has multiple comments, we need to be careful with the match.
# The previous read_file showed the retrieval section starts around 518 and next is auxiliary-llm around 1121.

# Let's use a more robust splitting approach
start_marker = '<!-- 检索配置 -->'
end_marker = '<!-- 辅助 LLM 配置 -->'

parts = content.split(start_marker)
if len(parts) < 2:
    print("Start marker not found.")
    sys.exit(1)

pre_content = parts[0]
remaining = parts[1]

sub_parts = remaining.split(end_marker)
if len(sub_parts) < 2:
    print("End marker not found.")
    sys.exit(1)

post_content = sub_parts[1]

new_content = pre_content + start_marker + clean_retrieval_section + "\n          " + end_marker + post_content

with open(file_path, "w", encoding="utf-8") as f:
    f.write(new_content)
print("Retrieval section full replacement and fix completed.")

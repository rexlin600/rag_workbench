<template>
  <div class="flex flex-col h-full overflow-hidden">
    <PageHead title="知识问答默认配置" subtitle="按 RAG Graph 节点执行顺序配置，点击左侧节点进入对应配置" />

    <!-- 顶部操作栏 -->
    <div class="flex items-center gap-3 px-6 py-3 border-b border-gray-200 bg-white shrink-0">
      <div v-if="error" class="flex-1 px-3 py-1.5 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">
        {{ error }}
      </div>
      <div v-else class="flex-1"></div>
      <button
        @click="confirmRefresh"
        :disabled="loading || initialLoading"
        class="inline-flex items-center justify-center rounded-md border border-gray-300 bg-white px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed h-9"
      >
        刷新
      </button>
      <button
        @click="handleSave"
        :disabled="loading || !hasChanges || anyLlmParseError"
        :title="anyLlmParseError ? '存在参数 JSON 格式错误，请先修正' : ''"
        class="inline-flex items-center justify-center rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed h-9"
      >
        {{ loading ? '保存中...' : '保存配置' }}
      </button>
    </div>

    <!-- 主体：顶部Tab + 左侧导航 + 右侧面板 -->
    <div class="flex flex-1 flex-col overflow-hidden">

      <!-- 顶部分组Tab栏 -->
      <div class="shrink-0 border-b border-gray-200 bg-white px-6 py-4">
        <div class="flex items-center flex-wrap gap-1">
          <button
            v-for="(group, index) in navigationGroups"
            :key="group.key"
            @click="activeGroup = group.key"
            class="step-tab-item transition-all relative flex flex-col items-center justify-center"
            :class="[
              activeGroup === group.key ? 'step-tab-active' : 'step-tab-inactive'
            ]"
            :style="{
              '--tab-color': getGroupColor(group.key)
            }"
          >
            <span class="step-tab-text">{{ group.label }}</span>
            <span class="step-tab-desc">{{ group.desc }}</span>
          </button>
        </div>
      </div>

      <!-- 左侧导航 + 右侧内容 -->
      <div class="flex flex-1 overflow-hidden">

        <!-- 左侧导航栏 -->
        <nav class="w-64 shrink-0 border-r border-slate-200 bg-slate-50 overflow-y-auto">
          <div v-if="initialLoading" class="px-4 py-8 text-center text-sm text-slate-400">加载中...</div>
          <template v-else>
            <div class="py-3">
              <!-- 当前分组的导航项 -->
              <div class="space-y-0.5">
                <button
                  v-for="sec in currentGroupItems"
                  :key="sec.key"
                  @click="activeSection = sec.key"
                  class="w-full flex items-center gap-3 px-4 py-2.5 text-left transition-all group relative"
                  :class="activeSection === sec.key
                    ? 'bg-white shadow-sm border-l-4 border-blue-500 text-slate-900'
                    : 'hover:bg-white/60 text-slate-600 border-l-4 border-transparent'"
                >
                  <!-- 节点颜色条 -->
                  <div class="w-1 h-8 rounded-full shrink-0 transition-all"
                    :style="{ background: sec.color }"
                    :class="activeSection === sec.key ? 'opacity-100' : 'opacity-50 group-hover:opacity-80'"
                  ></div>

                  <!-- 节点信息 -->
                  <div class="flex-1 min-w-0">
                    <div class="flex items-center gap-2">
                      <span class="text-sm font-semibold truncate">
                        {{ sec.label }}
                      </span>
                      <!-- 必须标记 -->
                      <span v-if="sec.required" class="text-red-500 text-xs font-bold shrink-0">*</span>
                    </div>
                    <div class="text-[11px] mt-0.5 truncate" :class="activeSection === sec.key ? 'text-slate-500' : 'text-slate-400'">
                      {{ sec.desc }}
                    </div>
                  </div>

                  <!-- 可选节点 toggle 状态指示已移除 -->
                </button>
              </div>
            </div>
          </template>
        </nav>

      <!-- 右侧内容面板 -->
      <div class="flex-1 overflow-y-auto">
        <div v-if="initialLoading" class="flex items-center justify-center h-full text-gray-400 text-sm">加载中...</div>

        <template v-else>

          <!-- ① 意图识别 -->
          <div v-if="activeSection === 'intent'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#f59e0b" title="① 意图识别" desc="LLM 判断用户问题是「知识库问答 / 闲聊 / 超范围」，未配置时降级使用应答模型" :required="true" />
            <div class="mt-5 space-y-4">
              <div class="flex items-center gap-2 text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
                <svg class="w-4 h-4 text-amber-500 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>
                <span>必须配置，是所有检索路径的入口。建议选轻量快速模型（如 DeepSeek-V3、Qwen-Turbo），与应答模型分流降低成本和延迟</span>
              </div>
              <LLMSceneSelector
                v-model:llm-config-id="config.fast_llm_config.intent.llm_config_id"
                v-model:params="intentLlmParametersEditor"
                v-model:prompt-template-id="config.fast_llm_config.intent.prompt_template_id"
                :show-prompt-template="true"
                :llm-list="availableLLMs"
                :template-list="availableTemplates"
                :loading-llm="loadingLLMs"
                :loading-templates="loadingTemplates"
                model-placeholder="不使用独立模型（降级沿用应答模型）"
                @parse-error="intentLlmParseError = $event"
              />

              <!-- 自适应路由 -->
              <ToggleCard color="#16a34a" :enabled="adaptiveRoutingEnabled"
                title="自适应路由（Adaptive RAG）"
                desc="开启后精简为黄金三意图分类：通用知识题直接回答（No-Retrieval），日常问候及超纲问题快速拦截（Quick-Reply），其余自动检索本地库或降级搜索（RAG）"
                @toggle="adaptiveRoutingEnabled = $event">
                <div class="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 flex items-start gap-2 mt-1">
                  <svg class="w-4 h-4 shrink-0 mt-0.5 text-amber-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
                  </svg>
                  <span>1. rag：需要进行检索（包含知识库检索或降级至外部网络搜索）的提问；2. no_retrieval：常识/计算/编程等通用题，由大模型直接生成，跳过检索（最快路径）；3. quick_reply：闲聊问候与超出范围提问，直接秒回静态话术。</span>
                </div>
              </ToggleCard>
            </div>
          </div>

          <!-- ② 会话记忆 -->
          <div v-if="activeSection === 'memory'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#8b5cf6" title="② 会话记忆" desc="加载历史对话、去噪去重、语义相关性过滤，辅助查询重写和答案生成">
              <template #action>
                <label class="relative inline-flex items-center cursor-pointer">
                  <input v-model="config.memory_config.enabled" type="checkbox" class="sr-only peer">
                  <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-violet-300 rounded-full peer peer-checked:bg-violet-500"></div>
                  <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                </label>
              </template>
            </SectionHeader>
            <div class="mt-5 space-y-5" :class="{ 'opacity-40 pointer-events-none': !config.memory_config.enabled }">
              <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div class="flex flex-col gap-1.5">
                  <label class="text-xs font-medium text-gray-600">最终注入轮数 Top-N</label>
                  <div class="flex items-center gap-2">
                    <input v-model.number="config.memory_config.related_top_n" type="number" min="0" max="10"
                      class="w-20 px-2 py-1.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-violet-400 text-sm">
                    <span class="text-xs text-gray-400">轮</span>
                  </div>
                  <p class="text-[11px] text-gray-400">经相关性过滤后注入 Prompt 的最相关轮数</p>
                </div>
                <div class="flex flex-col gap-1.5">
                  <div class="flex items-center justify-between">
                    <label class="text-xs font-medium text-gray-600">答案注入相关性阈值</label>
                    <span class="text-xs font-bold text-violet-600">{{ config.memory_config.relevance_min_score?.toFixed(2) }}</span>
                  </div>
                  <input v-model.number="config.memory_config.relevance_min_score" type="range" min="0" max="1" step="0.05"
                    class="range-indigo h-2 rounded-lg appearance-none cursor-pointer"
                    :style="getRangeStyle(config.memory_config.relevance_min_score, 0, 1, '#8b5cf6')">
                  <p class="text-[11px] text-gray-400">低于此值的历史轮次不参与答案生成（推荐 0.45-0.60）</p>
                </div>
                <div class="flex flex-col gap-1.5">
                  <div class="flex items-center justify-between">
                    <label class="text-xs font-medium text-gray-600">相似去重阈值</label>
                    <span class="text-xs font-bold text-violet-600">{{ config.memory_config.dedup_threshold?.toFixed(2) }}</span>
                  </div>
                  <input v-model.number="config.memory_config.dedup_threshold" type="range" min="0.5" max="1" step="0.05"
                    class="range-indigo h-2 rounded-lg appearance-none cursor-pointer"
                    :style="getRangeStyle(config.memory_config.dedup_threshold, 0.5, 1.0, '#8b5cf6')">
                  <p class="text-[11px] text-gray-400">高于此值的重复历史只保留最新一条（推荐 0.85-0.95）</p>
                </div>
              </div>

              <!-- 会话标题生成 -->
              <ToggleCard color="#0d9488" :enabled="config.memory_config.summary_scene?.enabled ?? false"
                title="会话标题生成" desc="每轮对话后自动生成会话标题"
                @toggle="toggleSummaryScene($event)">
                <template #content>
                  <LLMSceneSelector
                    v-model:llm-config-id="config.memory_config.summary_scene!.llm_config_id"
                    v-model:params="summarySceneLlmParametersEditor"
                    v-model:prompt-template-id="config.memory_config.summary_scene!.prompt_template_id"
                    :show-prompt-template="true"
                    :llm-list="availableLLMs" :template-list="availableTemplates"
                    :loading-llm="loadingLLMs" :loading-templates="loadingTemplates"
                    model-placeholder="请选择标题生成模型"
                    @parse-error="summarySceneLlmParseError = $event"
                  >
                    <template #extra>
                      <div class="flex items-center gap-2">
                        <label class="text-xs text-gray-600 w-20 shrink-0">最大 Tokens</label>
                        <input v-model.number="config.memory_config.summary_scene!.summary_max_tokens" type="number" min="0"
                          class="w-24 px-2 py-1 border border-gray-300 rounded-lg text-sm">
                        <span class="text-xs text-gray-400">与模型 max_tokens 取更小值</span>
                      </div>
                      <div class="flex items-center gap-2">
                        <label class="text-xs text-gray-600 w-20 shrink-0">更新策略</label>
                        <select v-model="config.memory_config.summary_scene!.summary_update"
                          class="flex-1 px-2 py-1 border border-gray-300 rounded-lg text-sm">
                          <option value="on_overflow">超过窗口再更新</option>
                          <option value="every_turn">每轮更新</option>
                        </select>
                      </div>
                    </template>
                  </LLMSceneSelector>
                </template>
              </ToggleCard>
            </div>
          </div>

          <!-- ② 查询重写 -->
          <div v-if="activeSection === 'rewrite'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#14b8a6" title="② 查询重写" desc="LLM 改写用户问题，使其更清晰、独立，适合精准检索">
              <template #action>
                <label class="relative inline-flex items-center cursor-pointer">
                  <input type="checkbox" class="sr-only peer"
                    :checked="config.rewrite_scene?.enabled"
                    @change="toggleRewriteScene(($event.target as HTMLInputElement).checked)">
                  <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-teal-300 rounded-full peer peer-checked:bg-teal-500"></div>
                  <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                </label>
              </template>
            </SectionHeader>
            <div class="mt-5 space-y-4" :class="{ 'opacity-40 pointer-events-none': !config.rewrite_scene?.enabled }">
              <template v-if="config.rewrite_scene?.enabled">
                <!-- 重写 LLM 配置 -->
                <LLMSceneSelector
                  v-model:llm-config-id="config.rewrite_scene!.llm_config_id"
                  v-model:params="rewriteSceneLlmParametersEditor"
                  v-model:prompt-template-id="config.rewrite_scene!.prompt_template_id"
                  :show-prompt-template="true"
                  :llm-list="availableLLMs" :template-list="availableTemplates"
                  :loading-llm="loadingLLMs" :loading-templates="loadingTemplates"
                  model-placeholder="请选择重写模型"
                  @parse-error="rewriteSceneLlmParseError = $event"
                />

                <!-- 参考短期历史 -->
                <div class="flex items-center justify-between p-4 rounded-xl border transition-colors"
                  :class="config.memory_config.rewrite_context_enabled
                    ? 'border-teal-300 bg-teal-50/40'
                    : 'border-dashed border-gray-200 bg-gray-50/30'">
                  <div class="flex-1 pr-4">
                    <div class="flex items-center gap-2 mb-1">
                      <span class="text-sm font-semibold text-gray-700">参考短期历史（Session 记忆）</span>
                      <span v-if="config.memory_config.rewrite_context_enabled"
                        class="text-[10px] font-medium px-1.5 py-0.5 rounded bg-teal-100 text-teal-700">已启用</span>
                    </div>
                    <p class="text-xs text-gray-500 leading-5">
                      开启后，重写模型全量读取当前会话上下文，自主进行代词消解（如将"它"替换为前文实体）与补全。<br>
                      关闭则仅凭当前单句进行重写，适合问题本身表达完整的场景。
                    </p>
                  </div>
                  <label class="relative inline-flex items-center cursor-pointer shrink-0">
                    <input v-model="config.memory_config.rewrite_context_enabled" type="checkbox" class="sr-only peer">
                    <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-teal-300 rounded-full peer peer-checked:bg-teal-500"></div>
                    <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                  </label>
                </div>
              </template>
              <p v-else class="text-sm text-gray-400">开启后使用独立 LLM 对查询进行改写，可选择是否参考会话历史进行代词消解</p>
            </div>
          </div>

          <!-- ④ 查询扩展 -->
          <div v-if="activeSection === 'expansion'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#0891b2" title="③ 查询扩展" desc="生成多路语义变体并行召回，RRF 融合提升召回率；适合语义丰富或措辞多样的检索场景">
              <template #action>
                <label class="relative inline-flex items-center cursor-pointer">
                  <input type="checkbox" class="sr-only peer"
                    :checked="config.expansion_scene_enabled"
                    @change="toggleQueryExpansion(($event.target as HTMLInputElement).checked)">
                  <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-cyan-300 rounded-full peer peer-checked:bg-cyan-600"></div>
                  <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                </label>
              </template>
            </SectionHeader>
            <div class="mt-5" :class="{ 'opacity-40 pointer-events-none': !config.expansion_scene_enabled }">
              <template v-if="config.expansion_scene_enabled">
                <LLMSceneSelector
                  v-model:llm-config-id="config.expansion_scene!.llm_config_id"
                  v-model:params="expansionSceneLlmParametersEditor"
                  :llm-list="availableLLMs" :loading-llm="loadingLLMs"
                  model-placeholder="请选择扩展模型"
                  @parse-error="expansionSceneLlmParseError = $event"
                >
                  <template #extra>
                    <div class="flex items-center gap-3">
                      <label class="text-xs font-medium text-gray-700 shrink-0">变体数量</label>
                      <div class="flex gap-1">
                        <button v-for="n in [1, 2, 3, 4]" :key="n" type="button"
                          @click="config.retrieval_config.query_expansion_count = n"
                          class="w-7 h-7 rounded text-xs font-medium border transition-colors"
                          :class="config.retrieval_config.query_expansion_count === n
                            ? 'bg-cyan-600 text-white border-cyan-600'
                            : 'bg-white text-gray-500 border-gray-200 hover:border-cyan-300'">
                          {{ n }}
                        </button>
                      </div>
                      <span class="text-xs text-gray-400">生成 {{ config.retrieval_config.query_expansion_count ?? 2 }} 路变体并行检索后 RRF 融合</span>
                    </div>
                  </template>
                </LLMSceneSelector>
              </template>
              <p v-else class="text-sm text-gray-400">开启后生成多个语义变体，多路并行检索后 RRF 融合去重</p>
            </div>
          </div>

          <!-- ⑤ 知识检索 -->
          <div v-if="activeSection === 'retrieve'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#06b6d4" title="④ 知识检索" desc="多路并行向量检索、RRF 融合，可选 BM25 混合与 Rerank 精排" :required="true" />
            <div class="mt-5 space-y-5">
              <!-- 基础参数 -->
              <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 p-4 bg-cyan-50/40 rounded-xl border border-cyan-100">
                <div class="flex flex-col gap-1.5">
                  <label class="text-[11px] font-semibold text-cyan-700 uppercase flex items-center gap-1">
                    <span class="text-red-500">*</span> 候选数 N
                  </label>
                  <input v-model.number="config.retrieval_config.retrieve_n" type="number" min="10" max="1000"
                    class="w-full px-2 py-1.5 border border-cyan-200 rounded-lg focus:ring-1 focus:ring-cyan-400 text-sm">
                  <p class="text-[10px] text-gray-400">RRF 融合候选池大小</p>
                </div>
                <div class="flex flex-col gap-1.5">
                  <label class="text-[11px] font-semibold text-cyan-700 uppercase flex items-center gap-1">
                    <span class="text-red-500">*</span> 最终召回 K
                  </label>
                  <input v-model.number="config.retrieval_config.top_k" type="number" min="1" :max="config.retrieval_config.retrieve_n || 100"
                    class="w-full px-2 py-1.5 border border-cyan-200 rounded-lg focus:ring-1 focus:ring-cyan-400 text-sm">
                  <p class="text-[10px] text-gray-400">最终返回条数（K ≤ N）</p>
                </div>
                <div class="flex flex-col gap-1.5 col-span-2">
                  <div class="flex items-center justify-between">
                    <label class="text-[11px] font-semibold text-cyan-700 uppercase">相似度阈值</label>
                    <span class="text-xs font-bold text-cyan-600">{{ (config.retrieval_config.similarity_threshold ?? 0).toFixed(2) }}</span>
                  </div>
                  <input v-model.number="config.retrieval_config.similarity_threshold" type="range" min="0" max="1" step="0.01"
                    class="range-cyan h-2 rounded-lg appearance-none cursor-pointer"
                    :style="getRangeStyle(config.retrieval_config.similarity_threshold, 0, 1, '#06b6d4')">
                  <p class="text-[10px] text-gray-400">向量相似度低于此值不返回（0 = 不过滤）</p>
                </div>
              </div>

              <!-- BM25 -->
              <ToggleCard color="#6366f1" :enabled="config.retrieval_config.enable_hybrid_search ?? false"
                title="BM25 混合检索" desc="稀疏与稠密向量并行召回，服务端 RRF 融合（需向量库支持）"
                @toggle="config.retrieval_config.enable_hybrid_search = $event">
                <template #content>
                  <div class="flex flex-wrap items-center gap-3 mt-2">
                    <label class="text-xs font-medium text-gray-700 shrink-0">降级策略</label>
                    <select v-model="config.retrieval_config.hybrid_fallback_strategy"
                      class="px-2 py-1 text-xs border border-gray-300 rounded-lg">
                      <option value="dense_only">静默降级为纯向量检索（推荐）</option>
                      <option value="reject">不支持时直接报错</option>
                    </select>
                  </div>
                </template>
              </ToggleCard>

              <!-- Rerank -->
              <ToggleCard color="#10b981" :enabled="enableRerank"
                title="Rerank 精排" desc="Cross-Encoder 重排序，过滤无关内容并提升结果相关性"
                @toggle="enableRerank = $event">
                <template #content>
                  <div class="flex flex-wrap items-center gap-3 mt-2">
                    <label class="text-xs font-medium text-gray-700 shrink-0">
                      <span class="text-red-500">*</span> 精排模型
                    </label>
                    <select v-model.number="config.retrieval_config.rerank_model_id"
                      class="w-52 px-2 py-1 text-xs border border-gray-300 rounded-lg"
                      :disabled="loadingRerankModels">
                      <option :value="undefined">{{ loadingRerankModels ? '加载中...' : '请选择模型' }}</option>
                      <option v-for="model in availableRerankModels" :key="model.id" :value="model.id">{{ rerankModelLabel(model) }}</option>
                    </select>
                    <label class="text-xs font-medium text-gray-700 ml-2 shrink-0">返回条数</label>
                    <input v-model.number="config.retrieval_config.rerank_top_n" type="number" min="1" :max="config.retrieval_config.top_k || 5"
                      class="w-16 px-2 py-1 text-xs border border-gray-300 rounded-lg">
                    <label class="text-xs font-semibold text-green-600 ml-2 shrink-0">阈值</label>
                    <input v-model.number="config.retrieval_config.rerank_threshold" type="range" min="0" max="1" step="0.01"
                      class="w-24 h-1.5 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-green-600"
                      :style="getRangeStyle(config.retrieval_config.rerank_threshold, 0, 1, '#10b981')">
                    <span class="text-xs font-bold text-green-600 w-8">{{ (config.retrieval_config.rerank_threshold ?? 0).toFixed(2) }}</span>
                  </div>
                </template>
              </ToggleCard>
            </div>
          </div>

          <!-- ⑥ 父块注入 -->
          <div v-if="activeSection === 'parent'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#0ea5e9" title="⑤ 父块注入" desc="Small-to-Big：父子切块集合专用，子块精准召回后注入周边父块上下文窗口">
              <template #action>
                <label class="relative inline-flex items-center cursor-pointer">
                  <input v-model="config.retrieval_config.enable_parent_context" type="checkbox" class="sr-only peer">
                  <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-sky-300 rounded-full peer peer-checked:bg-sky-500"></div>
                  <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                </label>
              </template>
            </SectionHeader>
            <div class="mt-5 space-y-3" :class="{ 'opacity-40 pointer-events-none': !config.retrieval_config.enable_parent_context }">
              <div class="flex items-center justify-between p-3 bg-gray-50 rounded-lg border border-gray-200">
                <div>
                  <span class="text-sm font-medium text-gray-700">注入父块窗口内容</span>
                  <p class="text-xs text-gray-400 mt-0.5">关闭则直接使用子块，适合精准事实类问题</p>
                </div>
                <label class="relative inline-flex items-center cursor-pointer shrink-0">
                  <input v-model="config.retrieval_config.inject_parent_content" type="checkbox" class="sr-only peer">
                  <div class="w-9 h-5 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-sky-300 rounded-full peer peer-checked:bg-sky-500"></div>
                  <div class="absolute top-[2px] left-[2px] bg-white border border-gray-300 rounded-full h-4 w-4 transition-all peer-checked:translate-x-4 peer-checked:border-transparent shadow-sm"></div>
                </label>
              </div>
              <div v-if="config.retrieval_config.inject_parent_content" class="flex flex-wrap items-center gap-3 pl-1">
                <label class="text-xs font-medium text-gray-700 shrink-0">窗口大小 (tokens)</label>
                <input v-model.number="config.retrieval_config.parent_window_tokens" type="number" min="100" max="2000" step="100"
                  class="w-24 px-2 py-1 text-xs border border-gray-300 rounded-lg">
                <span class="text-[10px] text-gray-400">以子块命中位置为中心截取，前 1/3 后 2/3，典型值 400-800</span>
              </div>
            </div>
          </div>

          <!-- ⑦ 文档分级 & CRAG -->
          <div v-if="activeSection === 'grading'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#f59e0b" title="⑥ 文档分级 & CRAG" desc="三档分流：相关→正常生成，部分相关→加免责前缀，全无关→触发 CRAG 纠错重检">
              <template #action>
                <label class="relative inline-flex items-center cursor-pointer">
                  <input type="checkbox" class="sr-only peer"
                    :checked="config.retrieval_config.grading_scene?.enabled ?? false"
                    @change="toggleGradingScene(($event.target as HTMLInputElement).checked)">
                  <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-amber-300 rounded-full peer peer-checked:bg-amber-500"></div>
                  <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                </label>
              </template>
            </SectionHeader>
            <div class="mt-5 space-y-4" :class="{ 'opacity-40 pointer-events-none': !config.retrieval_config.grading_scene?.enabled }">
              <template v-if="config.retrieval_config.grading_scene?.enabled">
                <div class="p-3 bg-white rounded-lg border border-amber-100">
                  <LLMSceneSelector
                    v-model:llm-config-id="config.retrieval_config.grading_scene!.llm_config_id"
                    v-model:params="gradingSceneLlmParametersEditor"
                    v-model:prompt-template-id="config.retrieval_config.grading_scene!.prompt_template_id"
                    :show-prompt-template="true"
                    :llm-list="availableLLMs" :template-list="availableTemplates"
                    :loading-llm="loadingLLMs" :loading-templates="loadingTemplates"
                    @parse-error="gradingSceneLlmParseError = $event"
                  />
                </div>
                <ToggleCard color="#ef4444" :enabled="cragEnabled"
                  title="CRAG 纠错循环" desc="全无关时换向改写后重新检索，而非直接兜底回复"
                  @toggle="cragEnabled = $event">
                  <template #content>
                    <div class="flex items-center gap-3 mt-2">
                      <label class="text-xs font-medium text-gray-700 shrink-0">最大纠错轮次</label>
                      <div class="flex gap-1">
                        <button v-for="n in [1, 2, 3, 4, 5]" :key="n" type="button"
                          @click="(config.retrieval_config as any).crag_config.max_correction_rounds = n"
                          class="w-7 h-7 rounded text-xs font-medium border transition-colors"
                          :class="(config.retrieval_config as any).crag_config?.max_correction_rounds === n
                            ? 'bg-red-500 text-white border-red-500'
                            : 'bg-white text-gray-500 border-gray-200 hover:border-red-300'">
                          {{ n }}
                        </button>
                      </div>
                      <span class="text-xs text-gray-400">超出轮次后返回兜底回复</span>
                    </div>
                  </template>
                </ToggleCard>

                <!-- Web Search 降级 -->
                <ToggleCard color="#0ea5e9" :enabled="webSearchFallbackEnabled"
                  title="Web Search 降级"
                  desc="本地知识库检索失败后自动切换到外部 Web Search，填补空白"
                  @toggle="webSearchFallbackEnabled = $event">
                  <template #content>
                    <div class="flex flex-wrap items-center gap-3 mt-2">
                      <label class="text-xs font-medium text-gray-700 shrink-0">Web Search 配置</label>
                      <select
                        v-model.number="(config.retrieval_config as any).web_search_fallback.web_search_config_id"
                        class="w-52 px-2 py-1 text-xs border border-gray-300 rounded-lg"
                        :disabled="loadingWebSearchConfigs">
                        <option :value="null">{{ loadingWebSearchConfigs ? '加载中...' : '请选择 Web Search 配置' }}</option>
                        <option v-for="ws in availableWebSearchConfigs" :key="ws.id" :value="ws.id">
                          {{ ws.provider_display_name }} - {{ ws.config_name }}
                        </option>
                      </select>
                      <label class="text-xs font-medium text-gray-700 ml-2 shrink-0">最大结果数</label>
                      <input
                        v-model.number="(config.retrieval_config as any).web_search_fallback.max_results"
                        type="number" min="1" max="20"
                        class="w-16 px-2 py-1 text-xs border border-gray-300 rounded-lg">
                      <span class="text-xs text-gray-400">返回的 Web 搜索结果条数（1-20）</span>
                    </div>
                  </template>
                </ToggleCard>

                <!-- 冲突检测 -->
                <ToggleCard color="#d97706" :enabled="conflictCheckEnabled"
                  title="冲突检测"
                  desc="检测融合检索结果中的事实矛盾，并在生成时给 LLM 明确提示"
                  @toggle="conflictCheckEnabled = $event">
                  <template #content>
                    <div class="flex flex-wrap items-center gap-3 mt-2">
                      <label class="text-xs font-medium text-gray-700 shrink-0">检测 Top-K</label>
                      <div class="flex gap-1">
                        <button v-for="n in [2, 3, 5, 10, 15, 20, 30]" :key="n" type="button"
                          @click="(config.retrieval_config as any).conflict_check.top_k_to_check = n"
                          class="w-7 h-7 rounded text-xs font-medium border transition-colors"
                          :class="(config.retrieval_config as any).conflict_check?.top_k_to_check === n
                            ? 'bg-amber-500 text-white border-amber-500'
                            : 'bg-white text-gray-500 border-gray-200 hover:border-amber-300'">
                          {{ n }}
                        </button>
                      </div>
                      <span class="text-xs text-gray-400">对前 K 条结果执行冲突检测（2-30）</span>
                    </div>
                    <div class="mt-3">
                      <LLMSceneSelector
                        v-model:llm-config-id="(config.retrieval_config as any).conflict_check.llm_config_id"
                        v-model:params="conflictLlmParametersEditor"
                        :llm-list="availableLLMs"
                        :loading-llm="loadingLLMs"
                        model-placeholder="不使用独立模型（降级沿用应答模型）"
                        @parse-error="conflictLlmParseError = $event"
                      />
                    </div>
                  </template>
                </ToggleCard>
              </template>
              <p v-else class="text-sm text-gray-400">开启后对召回结果打相关性三档分，支持 CRAG 纠错循环</p>
            </div>
          </div>

          <!-- ⑦ 上下文压缩 -->
          <div v-if="activeSection === 'compress'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#7c3aed" title="⑦ 上下文压缩" desc="喂给 LLM 前过滤 chunk 无关段落，减少 token 消耗；已有 Rerank + 大上下文模型时通常不需要">
              <template #action>
                <label class="relative inline-flex items-center cursor-pointer">
                  <input type="checkbox" class="sr-only peer"
                    :checked="config.retrieval_config.compression_scene?.enabled ?? false"
                    @change="toggleCompressionScene(($event.target as HTMLInputElement).checked)">
                  <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-violet-300 rounded-full peer peer-checked:bg-violet-500"></div>
                  <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                </label>
              </template>
            </SectionHeader>
            <div class="mt-5 space-y-4" :class="{ 'opacity-40 pointer-events-none': !config.retrieval_config.compression_scene?.enabled }">
              <template v-if="config.retrieval_config.compression_scene?.enabled">
                <div class="flex items-center gap-3">
                  <label class="text-xs font-medium text-gray-700 shrink-0">压缩模式</label>
                  <div class="flex gap-1">
                    <button type="button" @click="config.retrieval_config.compression_scene!.mode = 'embedding'"
                      class="px-3 py-1 text-xs rounded-md border transition-colors"
                      :class="config.retrieval_config.compression_scene!.mode !== 'llm' ? 'bg-violet-500 text-white border-violet-500' : 'bg-white text-gray-500 border-gray-200 hover:border-violet-300'">
                      Embedding
                    </button>
                    <button type="button" @click="config.retrieval_config.compression_scene!.mode = 'llm'"
                      class="px-3 py-1 text-xs rounded-md border transition-colors"
                      :class="config.retrieval_config.compression_scene!.mode === 'llm' ? 'bg-violet-500 text-white border-violet-500' : 'bg-white text-gray-500 border-gray-200 hover:border-violet-300'">
                      LLM
                    </button>
                  </div>
                  <span class="text-xs text-gray-400">
                    <template v-if="config.retrieval_config.compression_scene!.mode !== 'llm'">余弦相似度段落过滤，零额外配置，低延迟</template>
                    <template v-else>LLM 精准抽取，高质量，有内容失真风险</template>
                  </span>
                </div>
                <div v-if="config.retrieval_config.compression_scene!.mode !== 'llm'" class="grid grid-cols-1 md:grid-cols-2 gap-4 p-4 bg-violet-50/40 rounded-lg border border-violet-100">
                  <div class="flex items-center gap-3">
                    <label class="text-xs font-medium text-gray-700 shrink-0">相似度阈值</label>
                    <input v-model.number="config.retrieval_config.compression_scene!.similarity_threshold"
                      type="range" min="0" max="1" step="0.01"
                      class="w-24 h-1.5 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-violet-600"
                      :style="getRangeStyle(config.retrieval_config.compression_scene!.similarity_threshold, 0, 1, '#7c3aed')">
                    <span class="text-xs font-bold text-violet-600 w-8">{{ (config.retrieval_config.compression_scene!.similarity_threshold ?? 0.3).toFixed(2) }}</span>
                  </div>
                  <div class="flex items-center gap-3">
                    <label class="text-xs font-medium text-gray-700 shrink-0">最少保留段落数</label>
                    <input v-model.number="config.retrieval_config.compression_scene!.min_segments"
                      type="number" min="1" max="10"
                      class="w-16 px-2 py-1 text-xs border border-gray-300 rounded-lg">
                  </div>
                </div>
                <div v-if="config.retrieval_config.compression_scene!.mode === 'llm'" class="p-3 bg-violet-50/40 rounded-lg border border-violet-100">
                  <LLMSceneSelector
                    v-model:llm-config-id="config.retrieval_config.compression_scene!.llm_config_id"
                    v-model:params="compressionSceneLlmParametersEditor"
                    v-model:prompt-template-id="config.retrieval_config.compression_scene!.prompt_template_id"
                    :show-prompt-template="true"
                    :llm-list="availableLLMs" :template-list="availableTemplates"
                    :loading-llm="loadingLLMs" :loading-templates="loadingTemplates"
                    @parse-error="compressionSceneLlmParseError = $event"
                  />
                  <div class="mt-3 flex items-center gap-3">
                    <label class="text-xs font-medium text-gray-700 shrink-0">每 chunk 最大 Token</label>
                    <input v-model.number="config.retrieval_config.compression_scene!.max_extracted_tokens"
                      type="number" min="50" max="2000" step="50"
                      class="w-20 px-2 py-1 text-xs border border-gray-300 rounded-lg">
                  </div>
                </div>
              </template>
              <p v-else class="text-sm text-gray-400">开启后在送入 LLM 前过滤无关段落，Embedding 模式无需额外配置</p>
            </div>
          </div>

          <!-- ⑧ 长上下文重排 -->
          <div v-if="activeSection === 'reorder'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#0d9488" title="⑧ 长上下文重排" desc="将检索结果按 V 形分布重新排列，最相关 chunk 置于上下文首尾，最不相关置于中部，缓解 LLM 对长上下文中部信息的遗忘效应（Lost-in-the-Middle）" />
            <div class="mt-5">
              <ToggleCard color="#0d9488" :enabled="contextReorderEnabled"
                title="长上下文重排（Lost-in-the-Middle）"
                desc="将最相关 chunk 置于上下文首尾、最不相关置于中部（V 形分布），缓解 LLM 对中部信息的遗忘；零额外 LLM 成本，默认开启"
                @toggle="contextReorderEnabled = $event">
                <template #content>
                  <div class="flex flex-wrap items-center gap-3 mt-2">
                    <label class="text-xs font-medium text-gray-700 shrink-0">触发最小 chunk 数</label>
                    <div class="flex gap-1">
                      <button v-for="n in [3, 4, 5, 6, 8]" :key="n" type="button"
                        @click="(config.retrieval_config as any).context_reorder.min_chunks = n"
                        class="w-7 h-7 rounded text-xs font-medium border transition-colors"
                        :class="(config.retrieval_config as any).context_reorder?.min_chunks === n
                          ? 'bg-teal-500 text-white border-teal-500'
                          : 'bg-white text-gray-500 border-gray-200 hover:border-teal-300'">
                        {{ n }}
                      </button>
                    </div>
                    <span class="text-xs text-gray-400">入选 chunk 数达到该值时触发重排</span>
                  </div>
                </template>
              </ToggleCard>
            </div>
          </div>

          <!-- ⑨ 历史注入 -->
          <div v-if="activeSection === 'inject'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#8b5cf6" title="⑨ 历史注入" desc="将经过相关性过滤的历史对话注入 Prompt，作为应答 LLM 的额外背景上下文（应答 LLM 入参）">
              <template #action>
                <label class="relative inline-flex items-center cursor-pointer">
                  <input v-model="config.memory_config.inject_enabled" type="checkbox" class="sr-only peer">
                  <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-violet-300 rounded-full peer peer-checked:bg-violet-500"></div>
                  <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                </label>
              </template>
            </SectionHeader>
            <div class="mt-5 space-y-4" :class="{ 'opacity-40 pointer-events-none': !config.memory_config.inject_enabled }">
              <template v-if="config.memory_config.inject_enabled">
                <div class="grid grid-cols-1 md:grid-cols-3 gap-5 p-4 bg-violet-50/30 rounded-xl border border-violet-100">
                  <!-- Top-N -->
                  <div class="flex flex-col gap-1.5">
                    <label class="text-xs font-semibold text-violet-700 uppercase">最终注入轮数 Top-N</label>
                    <div class="flex items-center gap-2">
                      <input v-model.number="config.memory_config.related_top_n" type="number" min="0" max="10"
                        class="w-20 px-2 py-1.5 border border-violet-200 rounded-lg focus:ring-2 focus:ring-violet-400 text-sm">
                      <span class="text-xs text-gray-400">轮</span>
                    </div>
                    <p class="text-[11px] text-gray-400">经过相关性过滤后，取最相关的 N 轮注入 Prompt；控制喂给大模型的历史数量上限，节省 Token</p>
                  </div>
                  <!-- 相关性阈值 -->
                  <div class="flex flex-col gap-1.5">
                    <div class="flex items-center justify-between">
                      <label class="text-xs font-semibold text-violet-700 uppercase">注入相关性阈值</label>
                      <span class="text-xs font-bold text-violet-600">{{ config.memory_config.relevance_min_score?.toFixed(2) }}</span>
                    </div>
                    <input v-model.number="config.memory_config.relevance_min_score" type="range" min="0" max="1" step="0.05"
                      class="range-indigo h-2 rounded-lg appearance-none cursor-pointer"
                      :style="getRangeStyle(config.memory_config.relevance_min_score, 0, 1, '#8b5cf6')">
                    <p class="text-[11px] text-gray-400">低于此阈值的偏题历史将被丢弃，不参与答案生成（推荐 0.45-0.60）</p>
                  </div>
                  <!-- 去重阈值 -->
                  <div class="flex flex-col gap-1.5">
                    <div class="flex items-center justify-between">
                      <label class="text-xs font-semibold text-violet-700 uppercase">相似去重阈值</label>
                      <span class="text-xs font-bold text-violet-600">{{ config.memory_config.dedup_threshold?.toFixed(2) }}</span>
                    </div>
                    <input v-model.number="config.memory_config.dedup_threshold" type="range" min="0.5" max="1" step="0.05"
                      class="range-indigo h-2 rounded-lg appearance-none cursor-pointer"
                      :style="getRangeStyle(config.memory_config.dedup_threshold, 0.5, 1.0, '#8b5cf6')">
                    <p class="text-[11px] text-gray-400">过滤重复询问的相似问题，浓缩上下文；高于此值的重复历史只保留最新一条（推荐 0.85-0.95）</p>
                  </div>
                </div>
              </template>
              <p v-else class="text-sm text-gray-400">开启后历史对话经相关性过滤后注入生成 Prompt，帮助大模型在多轮对话中保持上下文连贯性</p>
            </div>
          </div>

          <!-- ⑪ 生成自检 -->
          <div v-if="activeSection === 'self-check'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#16a34a" title="⑪ 生成自检" desc="生成答案后用 LLM 评估其与检索内容的一致性（Self-RAG）；判定为「不支撑」时非流式路径触发加固重生成，仍不支撑则追加免责声明（流式仅追加提示）" />
            <div class="mt-5">
              <ToggleCard color="#16a34a" :enabled="selfCheckEnabled"
                title="Self-RAG 生成自检"
                desc="生成答案后用 LLM 评估其与检索内容的一致性；判定为「不支撑」时非流式路径触发加固重生成，仍不支撑则追加免责声明（流式仅追加提示）"
                @toggle="selfCheckEnabled = $event">
                <template #content>
                  <div class="flex flex-wrap items-center gap-3 mt-2">
                    <label class="text-xs font-medium text-gray-700 shrink-0">最大重生成次数</label>
                    <div class="flex gap-1">
                      <button v-for="n in [0, 1, 2]" :key="n" type="button"
                        @click="(config.retrieval_config as any).self_check.max_retries = n"
                        class="w-7 h-7 rounded text-xs font-medium border transition-colors"
                        :class="(config.retrieval_config as any).self_check?.max_retries === n
                          ? 'bg-green-600 text-white border-green-600'
                          : 'bg-white text-gray-500 border-gray-200 hover:border-green-300'">
                        {{ n }}
                      </button>
                    </div>
                    <span class="text-xs text-gray-400">unsupported 时加固重生成上限（0 表示仅追加免责声明，仅非流式生效）</span>
                  </div>
                  <div class="mt-3">
                    <LLMSceneSelector
                      v-model:llm-config-id="(config.retrieval_config as any).self_check.llm_config_id"
                      v-model:params="selfCheckLlmParametersEditor"
                      :llm-list="availableLLMs"
                      :loading-llm="loadingLLMs"
                      model-placeholder="不使用独立模型（降级沿用应答模型）"
                      @parse-error="selfCheckLlmParseError = $event"
                    />
                  </div>
                </template>
              </ToggleCard>
            </div>
          </div>

          <!-- ⑩ 应答 LLM -->
          <div v-if="activeSection === 'answer'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#f97316" title="⑩ 应答 LLM" desc="检索完成后生成最终回答的 LLM，支持多 Preset 以便对话时切换模型" :required="true">
              <template #action>
                <button type="button" @click="addPreset"
                  class="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-medium bg-orange-50 text-orange-700 hover:bg-orange-100 border border-orange-200 transition-colors">
                  <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M12 4v16m8-8H4"/></svg>
                  添加模型
                </button>
              </template>
            </SectionHeader>
            <div class="mt-5 space-y-4">
              <div v-if="presets.length === 0" class="p-4 bg-gray-50 rounded-lg border border-dashed border-gray-300 text-center text-sm text-gray-500">
                <span class="text-red-400">*</span> 点击「添加模型」配置至少一个应答 LLM
              </div>
              <div class="grid grid-cols-1 lg:grid-cols-2 gap-3">
                <div v-for="(preset, idx) in presets" :key="preset.id"
                  class="flex items-center gap-3 p-3 rounded-lg border border-gray-200 bg-white hover:border-orange-300 hover:shadow-sm transition-all"
                  :class="{ 'border-orange-200 bg-orange-50/30': preset.is_default }">
                  <div class="w-1.5 h-8 rounded-full shrink-0" :style="{ backgroundColor: presetAccentColor(idx) }"></div>
                  <div class="flex-1 min-w-0 cursor-pointer" @click="editPreset(idx)">
                    <div class="flex items-center gap-2 mb-0.5">
                      <span class="text-sm font-bold text-gray-800 truncate">
                        {{ preset.label || availableLLMs.find(l => l.id === preset.llm_config_id)?.model_name || availableLLMs.find(l => l.id === preset.llm_config_id)?.model_display_name || '未配置模型' }}
                      </span>
                      <span v-if="preset.is_default" class="px-1.5 py-0.5 rounded text-[10px] font-bold bg-orange-100 text-orange-700">默认</span>
                    </div>
                    <div class="text-[11px] text-gray-500 truncate">
                      {{ availableLLMs.find(l => l.id === preset.llm_config_id) ? llmLabel(availableLLMs.find(l => l.id === preset.llm_config_id)!) : '请选择模型...' }}
                    </div>
                  </div>
                  <div class="flex items-center gap-1 shrink-0">
                    <button type="button" @click="editPreset(idx)" class="p-1.5 rounded text-gray-400 hover:text-blue-600 hover:bg-blue-50 transition-colors" title="编辑配置">
                      <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"/></svg>
                    </button>
                    <button v-if="!preset.is_default" type="button" @click="setDefaultPreset(idx)" class="p-1.5 rounded text-gray-400 hover:text-orange-600 hover:bg-orange-50 transition-colors" title="设为默认">
                      <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/></svg>
                    </button>
                    <button v-if="presets.length > 1" type="button" @click="removePreset(idx)" class="p-1.5 rounded text-gray-400 hover:text-red-500 hover:bg-red-50 transition-colors" title="删除模型">
                      <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-4v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/></svg>
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- ⑫ 会话后处理 -->
          <div v-if="activeSection === 'postproc'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#0d9488" title="⑫ 会话后处理" desc="对话结束后异步触发，用于在界面侧边栏显示标题，或生成供未来跨会话参考的长期记忆摘要" />
            <div class="mt-5 space-y-4">
              <div class="flex items-start gap-2 px-3 py-2.5 bg-teal-50 border border-teal-200 rounded-lg text-xs text-teal-700">
                <svg class="w-4 h-4 shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>
                <span>此处配置为<strong>后置异步动作</strong>，发生在 QA 流程结束后，不影响当前轮次的检索和生成速度。</span>
              </div>

              <!-- 会话标题生成 -->
              <ToggleCard color="#0d9488" :enabled="config.memory_config.summary_scene?.enabled ?? false"
                title="会话标题 / 摘要生成" desc="每轮对话结束后由 LLM 生成标题，可用于侧边栏展示或构建长期记忆摘要"
                @toggle="toggleSummaryScene($event)">
                <template #content>
                  <div class="mt-3">
                    <LLMSceneSelector
                      v-model:llm-config-id="config.memory_config.summary_scene!.llm_config_id"
                      v-model:params="summarySceneLlmParametersEditor"
                      v-model:prompt-template-id="config.memory_config.summary_scene!.prompt_template_id"
                      :show-prompt-template="true"
                      :llm-list="availableLLMs" :template-list="availableTemplates"
                      :loading-llm="loadingLLMs" :loading-templates="loadingTemplates"
                      model-placeholder="请选择标题/摘要生成模型"
                      @parse-error="summarySceneLlmParseError = $event"
                    >
                      <template #extra>
                        <div class="flex items-center gap-2">
                          <label class="text-xs text-gray-600 w-20 shrink-0">最大 Tokens</label>
                          <input v-model.number="config.memory_config.summary_scene!.summary_max_tokens" type="number" min="0"
                            class="w-24 px-2 py-1 border border-gray-300 rounded-lg text-sm">
                          <span class="text-xs text-gray-400">与模型 max_tokens 取更小值</span>
                        </div>
                        <div class="flex items-center gap-2">
                          <label class="text-xs text-gray-600 w-20 shrink-0">更新策略</label>
                          <select v-model="config.memory_config.summary_scene!.summary_update"
                            class="flex-1 px-2 py-1 border border-gray-300 rounded-lg text-sm">
                            <option value="on_overflow">超过窗口再更新</option>
                            <option value="every_turn">每轮更新</option>
                          </select>
                        </div>
                      </template>
                    </LLMSceneSelector>
                  </div>
                </template>
              </ToggleCard>
            </div>
          </div>

          <!-- ⑬ 长期记忆（跨会话） -->
          <div v-if="activeSection === 'longterm'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#db2777" title="⑬ 长期记忆（跨会话）" desc="基于 mem0 跨会话抽取并检索用户记忆，可维护常驻用户画像，让模型在不同会话间记住用户的偏好与事实">
              <template #action>
                <label class="relative inline-flex items-center cursor-pointer">
                  <input v-model="config.memory_config.long_term.enabled" type="checkbox" class="sr-only peer">
                  <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-pink-300 rounded-full peer peer-checked:bg-pink-600"></div>
                  <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                </label>
              </template>
            </SectionHeader>
            <div class="mt-5 space-y-5" :class="{ 'opacity-40 pointer-events-none': !config.memory_config.long_term.enabled }">
              <div class="flex items-start gap-2 px-3 py-2.5 bg-pink-50 border border-pink-200 rounded-lg text-xs text-pink-700">
                <svg class="w-4 h-4 shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>
                <span>开启后，每轮对话结束会由 mem0 异步抽取/更新长期记忆，并在后续会话检索时注入相关记忆与用户画像。模型与向量库留空时自动沿用问答配置。</span>
              </div>

              <!-- 模型选择 -->
              <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div class="flex flex-col gap-1.5">
                  <label class="text-xs font-medium text-gray-600">抽取/更新 LLM</label>
                  <select v-model.number="config.memory_config.long_term.llm_config_id"
                    class="w-full px-2 py-1.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-pink-400 text-sm"
                    :disabled="loadingLLMs">
                    <option v-if="loadingLLMs" :value="undefined">加载中...</option>
                    <option v-for="llm in enabledLLMs" :key="llm.id" :value="llm.id">{{ llmLabel(llm) }}</option>
                  </select>
                  <p class="text-[11px] text-gray-400">mem0 抽取与更新记忆使用的模型</p>
                </div>
                <div class="flex flex-col gap-1.5">
                  <label class="text-xs font-medium text-gray-600">嵌入模型</label>
                  <select v-model.number="config.memory_config.long_term.embedding_config_id"
                    class="w-full px-2 py-1.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-pink-400 text-sm"
                    :disabled="loadingEmbeddings">
                    <option v-if="loadingEmbeddings" :value="undefined">加载中...</option>
                    <option v-for="m in enabledEmbeddings" :key="m.id" :value="m.id">{{ embeddingLabel(m) }}</option>
                  </select>
                  <p class="text-[11px] text-gray-400">记忆向量化使用的嵌入模型</p>
                </div>
                <div class="flex flex-col gap-1.5">
                  <label class="text-xs font-medium text-gray-600">向量数据库</label>
                  <div class="w-full px-3 py-1.5 bg-gray-50 border border-gray-200 rounded-lg text-sm text-gray-600 flex items-center gap-1.5">
                    <span class="inline-block w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse"></span>
                    <span class="font-medium text-gray-700">内置 PostgreSQL (pgvector)</span>
                  </div>
                  <p class="text-[11px] text-gray-400">系统自动托管长期记忆，无需手动配置外部向量数据库</p>
                </div>
              </div>

              <!-- 检索参数 -->
              <div class="grid grid-cols-1 md:grid-cols-2 gap-4 p-4 bg-pink-50/40 rounded-xl border border-pink-100">
                <div class="flex flex-col gap-1.5">
                  <label class="text-xs font-medium text-gray-600">记忆召回 Top-K</label>
                  <input v-model.number="config.memory_config.long_term.retrieval_top_k" type="number" min="0" max="50"
                    class="w-24 px-2 py-1.5 border border-pink-200 rounded-lg focus:ring-2 focus:ring-pink-400 text-sm">
                  <p class="text-[11px] text-gray-400">每轮检索注入的长期记忆条数（0 = 不检索）</p>
                </div>
                <div class="flex flex-col gap-1.5">
                  <div class="flex items-center justify-between">
                    <label class="text-xs font-medium text-gray-600">记忆相关性阈值</label>
                    <span class="text-xs font-bold text-pink-600">{{ (config.memory_config.long_term.retrieval_threshold ?? 0).toFixed(2) }}</span>
                  </div>
                  <input v-model.number="config.memory_config.long_term.retrieval_threshold" type="range" min="0" max="1" step="0.05"
                    class="h-2 rounded-lg appearance-none cursor-pointer accent-pink-600"
                    :style="getRangeStyle(config.memory_config.long_term.retrieval_threshold, 0, 1, '#db2777')">
                  <p class="text-[11px] text-gray-400">低于此相似度的记忆不注入</p>
                </div>
              </div>

              <!-- 集合隔离 -->
              <label class="flex items-center gap-2.5 p-3 rounded-lg border border-gray-200 bg-white cursor-pointer">
                <input v-model="config.memory_config.long_term.collection_isolation" type="checkbox"
                  class="w-4 h-4 rounded border-gray-300 text-pink-600 focus:ring-pink-500">
                <span>
                  <span class="text-sm font-medium text-gray-700">按知识库隔离记忆</span>
                  <span class="block text-[11px] text-gray-400 mt-0.5">开启后不同知识库的长期记忆互不可见</span>
                </span>
              </label>

              <!-- 用户画像 -->
              <div class="rounded-xl border p-3 transition-colors"
                :class="config.memory_config.long_term.profile_enabled ? 'border-gray-300 bg-white shadow-sm' : 'border-dashed border-gray-200 bg-gray-50/30'">
                <label class="flex items-center justify-between cursor-pointer">
                  <span class="flex items-center gap-3">
                    <span class="w-6 h-6 rounded-full shrink-0" :style="{ background: config.memory_config.long_term.profile_enabled ? '#db2777' : '#d1d5db' }"></span>
                    <span>
                      <span class="block text-sm font-semibold text-gray-700">维护用户画像常驻上下文</span>
                      <span class="block text-xs text-gray-400 mt-0.5">将用户偏好与稳定事实汇总为画像，每轮常驻注入</span>
                    </span>
                  </span>
                  <span class="relative inline-flex items-center shrink-0">
                    <input v-model="config.memory_config.long_term.profile_enabled" type="checkbox" class="sr-only peer">
                    <span class="w-9 h-5 bg-gray-200 rounded-full peer peer-checked:bg-pink-600 block"></span>
                    <span class="absolute top-[2px] left-[2px] bg-white border border-gray-300 rounded-full h-4 w-4 transition-all peer-checked:translate-x-4 peer-checked:border-transparent shadow-sm"></span>
                  </span>
                </label>
                <div v-if="config.memory_config.long_term.profile_enabled" class="mt-3 pt-3 border-t border-gray-100/80 grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div class="flex items-center gap-3">
                    <label class="text-xs font-medium text-gray-700 shrink-0">画像最大条目数</label>
                    <input v-model.number="config.memory_config.long_term.profile_max_items" type="number" min="1" max="200"
                      class="w-20 px-2 py-1 text-xs border border-gray-300 rounded-lg">
                  </div>
                  <div class="flex items-center gap-3">
                    <label class="text-xs font-medium text-gray-700 shrink-0">画像最大字符数</label>
                    <input v-model.number="config.memory_config.long_term.profile_max_chars" type="number" min="100" max="4000" step="100"
                      class="w-24 px-2 py-1 text-xs border border-gray-300 rounded-lg">
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- 提示词优化 -->
          <div v-if="activeSection === 'prompt-opt'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#8b5cf6" title="提示词优化" desc="提示词管理中的「一键优化」功能配置" :required="true" />
            <div class="mt-5 space-y-4">
              <div class="flex items-start gap-2 px-3 py-2.5 bg-violet-50 border border-violet-200 rounded-lg text-xs text-violet-700">
                <svg class="w-4 h-4 shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>
                <span>提示词管理中<strong>「一键优化」</strong>功能调用此模型。建议选高质量创作型模型，未配置时降级使用应答模型。</span>
              </div>
              <LLMSceneSelector
                v-model:llm-config-id="config.fast_llm_config.prompt_optimize.llm_config_id"
                v-model:params="promptOptimizeLlmParametersEditor"
                v-model:prompt-template-id="config.fast_llm_config.prompt_optimize.prompt_template_id"
                :show-prompt-template="true"
                :llm-list="availableLLMs" :template-list="availableTemplates"
                :loading-llm="loadingLLMs" :loading-templates="loadingTemplates"
                model-placeholder="不使用独立模型（降级沿用应答模型）"
                @parse-error="promptOptimizeLlmParseError = $event"
              />
            </div>
          </div>

        </template>
        </div>
      </div>
    </div>

    <!-- Preset 编辑抽屉 -->
    <Drawer
      :open="isPresetDrawerOpen"
      :title="currentEditingPresetIdx !== null ? `编辑应答模型: ${presets[currentEditingPresetIdx]?.label || '未命名'}` : '模型配置'"
      @close="isPresetDrawerOpen = false"
    >
      <div v-if="currentEditingPresetIdx !== null && presets[currentEditingPresetIdx]" class="space-y-6">
        <div class="space-y-3">
          <div class="flex flex-col gap-1.5">
            <label class="text-sm font-medium text-gray-700">配置别名</label>
            <input v-model="presets[currentEditingPresetIdx].label" type="text" placeholder="例如: 生产模型 / 测试模型"
              class="w-full px-2 py-1.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-orange-500 text-sm">
          </div>
          <LLMSceneSelector
            :llm-config-id="presets[currentEditingPresetIdx].llm_config_id"
            @update:llm-config-id="presets[currentEditingPresetIdx].llm_config_id = $event"
            :params="getPresetParamsForEditor(presets[currentEditingPresetIdx])"
            @update:params="setPresetParams(presets[currentEditingPresetIdx], $event)"
            :prompt-template-id="presets[currentEditingPresetIdx].prompt_template_id"
            @update:prompt-template-id="presets[currentEditingPresetIdx].prompt_template_id = $event"
            :show-prompt-template="true"
            :llm-list="availableLLMs" :template-list="availableTemplates"
            :loading-llm="loadingLLMs" :loading-templates="loadingTemplates"
            @change="onPresetLLMChange(currentEditingPresetIdx)"
            @parse-error="presetParseErrors[presets[currentEditingPresetIdx].id] = $event"
          />
        </div>
        <div class="rounded-lg border border-orange-200 bg-orange-50 p-4">
          <p class="mb-1 text-xs font-semibold uppercase tracking-wider text-orange-700">提示</p>
          <p class="text-xs leading-5 text-orange-700">配置将实时同步，您可以直接关闭抽屉。默认模型将在对话开始时优先选用。</p>
        </div>
      </div>
      <template #footer>
        <button @click="isPresetDrawerOpen = false" class="px-4 py-2 bg-orange-600 text-white rounded-lg text-sm font-semibold hover:bg-orange-700 transition-colors">完成</button>
      </template>
    </Drawer>
  </div>
</template>

<script setup lang="ts">
import { getLLMConfigs, type LLMConfig } from '@/services/configuration/llmConfigApi'
import { getEmbeddingModels, type EmbeddingModel } from '@/services/configuration/embeddingModelApi'
import { getVectorDatabases, type VectorDatabase } from '@/services/configuration/vectorDatabaseApi'
import { getPromptTemplates, type PromptTemplate } from '@/services/configuration/promptTemplateApi'
import { getQAConfigDefaults, updateQAConfigDefaults } from '@/services/configuration/qaConfigApi'
import PageHead from '@/components/ui/PageHead.vue'
import Drawer from '@/components/ui/Drawer.vue'
import LLMSceneSelector from '@/components/llm/LLMSceneSelector.vue'
import { getProviderExample } from '@/constants/providerExamples'
import { useToast } from '@/composables/useToast'
import { computed, defineComponent, h, onMounted, ref, watch, type Ref } from 'vue'

const { success: toastSuccess, error: toastError } = useToast()

// ── 内联子组件 ────────────────────────────────────────────────────────────────

const SectionHeader = defineComponent({
  props: {
    color: String,
    title: String,
    desc: String,
    required: Boolean,
  },
  setup(props, { slots }) {
    return () => h('div', { class: 'flex items-start justify-between gap-3' }, [
      h('div', { class: 'flex items-start gap-3' }, [
        h('div', { class: 'w-1 h-10 rounded-full shrink-0 mt-0.5', style: { background: props.color } }),
        h('div', [
          h('div', { class: 'flex items-center gap-2' }, [
            h('h3', { class: 'text-base font-bold text-gray-800' }, props.title),
            props.required ? h('span', {
              class: 'text-[10px] font-semibold px-2 py-0.5 rounded-full bg-red-50 text-red-600 border border-red-200'
            }, ['* 必须']) : null,
          ]),
          h('p', { class: 'text-xs text-gray-500 mt-0.5' }, props.desc),
        ]),
      ]),
      slots.action ? h('div', { class: 'shrink-0 mt-1' }, slots.action()) : null,
    ])
  }
})

const ToggleCard = defineComponent({
  props: {
    color: String,
    enabled: Boolean,
    title: String,
    desc: String,
  },
  emits: ['toggle'],
  setup(props, { slots, emit }) {
    return () => h('div', {
      class: ['rounded-xl border p-3 transition-colors',
        props.enabled ? 'border-gray-300 bg-white shadow-sm' : 'border-dashed border-gray-200 bg-gray-50/30'
      ].join(' ')
    }, [
      h('div', { class: 'flex items-center justify-between' }, [
        h('div', { class: 'flex items-center gap-3' }, [
          h('div', {
            class: 'w-6 h-6 rounded-full shrink-0 transition-opacity',
            style: { background: props.enabled ? props.color : '#d1d5db' }
          }),
          h('div', [
            h('h4', { class: 'text-sm font-semibold text-gray-700' }, props.title),
            h('p', { class: 'text-xs text-gray-400 mt-0.5' }, props.desc),
          ]),
        ]),
        h('label', { class: 'relative inline-flex items-center cursor-pointer shrink-0' }, [
          h('input', {
            type: 'checkbox',
            class: 'sr-only peer',
            checked: props.enabled,
            onChange: (e: Event) => emit('toggle', (e.target as HTMLInputElement).checked),
          }),
          h('div', { class: 'w-9 h-5 bg-gray-200 peer-focus:outline-none rounded-full peer peer-checked:bg-[' + props.color + ']', style: props.enabled ? { background: props.color } : {} }),
          h('div', { class: 'absolute top-[2px] left-[2px] bg-white border border-gray-300 rounded-full h-4 w-4 transition-all peer-checked:translate-x-4 peer-checked:border-transparent shadow-sm' }),
        ]),
      ]),
      props.enabled && slots.content ? h('div', { class: 'mt-2 pt-2 border-t border-gray-100/80' }, slots.content()) : null,
    ])
  }
})

// ── 导航 sections 定义 ─────────────────────────────────────────────────────────
const sections = [
  { key: 'intent',     label: '① 意图识别',    color: '#f59e0b', desc: 'classify_intent',                   required: true  }, // [0]
  { key: 'rewrite',    label: '② 查询重写',    color: '#14b8a6', desc: 'rewrite_query',                     required: false }, // [1]
  { key: 'expansion',  label: '③ 查询扩展',    color: '#0891b2', desc: 'expand_query',                      required: false }, // [2]
  { key: 'retrieve',   label: '④ 知识检索',    color: '#06b6d4', desc: 'retrieve',                          required: true  }, // [3]
  { key: 'parent',     label: '⑤ 父块注入',    color: '#0ea5e9', desc: 'inject_parent',                     required: false }, // [4]
  { key: 'grading',    label: '⑥ 文档分级',    color: '#f59e0b', desc: 'grade_documents + CRAG',            required: false }, // [5]
  { key: 'compress',   label: '⑦ 上下文压缩',  color: '#7c3aed', desc: 'compress_context',                  required: false }, // [6]
  { key: 'reorder',    label: '⑧ 长上下文重排', color: '#0d9488', desc: 'context_reorder（V 形重排）',      required: false }, // [7]
  { key: 'inject',     label: '⑨ 历史注入',    color: '#8b5cf6', desc: 'complete（历史对话注入 Prompt）',  required: false }, // [8]
  { key: 'answer',     label: '⑩ 应答 LLM',   color: '#f97316', desc: 'complete → LLM 回答生成',           required: true  }, // [9]
  { key: 'self-check', label: '⑪ 生成自检',    color: '#16a34a', desc: 'Self-RAG 答案与检索一致性验证',    required: false }, // [10]
  { key: 'postproc',   label: '⑫ 会话后处理',  color: '#0d9488', desc: '异步：标题 / 摘要生成',            required: false }, // [11]
  { key: 'longterm',   label: '⑬ 长期记忆',    color: '#db2777', desc: 'mem0 跨会话记忆 / 用户画像',       required: false }, // [12]
  { key: 'prompt-opt', label: '提示词优化',    color: '#64748b', desc: '「一键优化」调用的模型，非管线节点', required: true  }, // [13]
]

// ── 导航分组定义 ─────────────────────────────────────────────────────────────
const navigationGroups = [
  {
    key: 'pre-query',
    label: '前置处理',
    desc: '意图识别、查询重写、查询扩展',
    items: [sections[0], sections[1], sections[2]] // ①②③
  },
  {
    key: 'retrieval',
    label: '检索核心',
    desc: '向量检索、混合检索、Rerank、冲突检测',
    items: [sections[3]] // ④
  },
  {
    key: 'context',
    label: '上下文处理',
    desc: '父块注入、文档分级、压缩重排、历史注入',
    items: [sections[4], sections[5], sections[6], sections[7], sections[8]] // ⑤⑥⑦⑧⑨
  },
  {
    key: 'answer',
    label: '应答生成',
    desc: 'LLM 应答模型配置、Self-RAG 生成自检',
    items: [sections[9], sections[10]] // ⑩⑪
  },
  {
    key: 'post-process',
    label: '后置处理',
    desc: '会话标题生成、摘要构建、长期记忆',
    items: [sections[11], sections[12]] // ⑫⑬
  },
  {
    key: 'tool',
    label: '工具配置',
    desc: '提示词优化等独立工具',
    items: [sections[13]] // prompt-opt
  }
]

const activeGroup = ref('pre-query')
const activeSection = ref('intent')

// 当前分组内的项目
const currentGroupItems = computed(() => {
  const group = navigationGroups.find(g => g.key === activeGroup.value)
  return group ? group.items : []
})

// 获取分组颜色
const getGroupColor = (key: string): string => {
  const colors: Record<string, string> = {
    'pre-query':    '#f59e0b', // 琥珀色
    'retrieval':    '#06b6d4', // 青色
    'context':      '#8b5cf6', // 紫色
    'answer':       '#f97316', // 橙色
    'post-process': '#0d9488', // 蓝绿色
    'tool':         '#64748b', // 灰色
  }
  return colors[key] || '#6b7280'
}

// 监听分组切换，自动选中该分组第一个项目
watch(activeGroup, (newGroup) => {
  const group = navigationGroups.find(g => g.key === newGroup)
  if (group && group.items.length > 0) {
    activeSection.value = group.items[0].key
  }
})

// 监听section切换，自动切换到对应分组
watch(activeSection, (newSection) => {
  const group = navigationGroups.find(g => g.items.some(s => s.key === newSection))
  if (group) {
    activeGroup.value = group.key
  }
})

const getSectionEnabled = (key: string): boolean => {
  switch (key) {
    case 'rewrite':    return !!(config.value.rewrite_scene?.enabled || config.value.memory_config?.rewrite_context_enabled)
    case 'expansion':  return config.value.expansion_scene_enabled ?? false
    case 'parent':     return config.value.retrieval_config?.enable_parent_context ?? false
    case 'grading':    return config.value.retrieval_config?.grading_scene?.enabled ?? false
    case 'compress':   return config.value.retrieval_config?.compression_scene?.enabled ?? false
    case 'reorder':    return (config.value.retrieval_config as any)?.context_reorder?.enabled ?? true
    case 'inject':     return config.value.memory_config?.inject_enabled ?? false
    case 'self-check': return (config.value.retrieval_config as any)?.self_check?.enabled ?? false
    case 'postproc':   return config.value.memory_config?.summary_scene?.enabled ?? false
    case 'longterm':   return config.value.memory_config?.long_term?.enabled ?? false
    default: return false
  }
}

// ── 配置数据 ────────────────────────────────────────────────────────────────
const MEMORY_DEFAULTS = {
  rewrite_context_enabled: false,
  inject_enabled: false,
  related_top_n: 3,
  relevance_min_score: 0.5,
  dedup_threshold: 0.9,
  // 以下保留用于后端向后兼容
  scan_limit_turns: 3,
  denoise_enabled: true,
  coreference_detection_enabled: true,
  rewrite_context_min_score: 0.3,
}

const LONG_TERM_DEFAULTS = {
  enabled: false,
  llm_config_id: undefined as number | undefined,
  embedding_config_id: undefined as number | undefined,
  vector_db_provider: undefined as string | undefined,
  vector_db_name: undefined as string | undefined,
  retrieval_top_k: 5,
  retrieval_threshold: 0.3,
  collection_isolation: false,
  profile_enabled: true,
  profile_max_items: 20,
  profile_max_chars: 800,
}

const RETRIEVAL_DEFAULTS = {
  retrieve_n: 100,
  top_k: 10,
  similarity_threshold: 0.35,
  enable_rerank: false,
  rerank_model_id: undefined as number | undefined,
  rerank_top_n: 5,
  rerank_threshold: 0.5,
  enable_hybrid_search: false,
  hybrid_fallback_strategy: 'dense_only',
  query_expansion_enabled: false,
  query_expansion_count: 2,
  enable_parent_context: false,
  inject_parent_content: true,
  parent_window_tokens: 600,
  parent_max_tokens: 8000,
}

const createEmptyConfig = () => ({
  answer_llm_config: {
    prompt_template_mode: undefined as string | undefined,
    prompt_template_id: undefined as number | undefined,
    presets: [] as any[],
    llm_config_id: undefined as number | undefined,
    llm_parameters: {} as Record<string, any>,
  },
  fast_llm_config: {
    intent:          { llm_config_id: undefined as number | undefined, llm_parameters: {} as Record<string, any>, prompt_template_id: undefined as number | undefined },
    prompt_optimize: { llm_config_id: undefined as number | undefined, llm_parameters: {} as Record<string, any>, prompt_template_id: undefined as number | undefined },
  },
  // 顶层独立字段（已从 retrieval_config 提取）
  rewrite_scene: { enabled: false, llm_config_id: undefined as number | undefined, llm_parameters: {} as Record<string, any>, prompt_template_id: undefined as number | undefined, prompt_template_mode: 'system' } as any,
  expansion_scene: undefined as any,
  expansion_scene_enabled: false,
  retrieval_config: {
    ...RETRIEVAL_DEFAULTS,
    grading_scene: undefined as any,
    compression_scene: undefined as any,
    // 3.3 长上下文重排默认开启（对象需常驻，因 ToggleCard 内容默认展开）
    context_reorder: { enabled: true, min_chunks: 3 } as any,
    // 3.1 Self-RAG 生成自检默认关闭（对象常驻便于编辑）
    self_check: { enabled: false, llm_config_id: null, prompt_template_id: null, max_retries: 1 } as any,
  },
  memory_config: { ...MEMORY_DEFAULTS, summary_scene: undefined as any, long_term: { ...LONG_TERM_DEFAULTS } }
})

const config = ref<any>(createEmptyConfig())
const enableRerank = ref(false)

// 辅助面板展开状态
const auxExpanded = ref<Record<string, boolean>>({})

// 可用数据
const availableTemplates = ref<PromptTemplate[]>([])
const availableLLMs = ref<LLMConfig[]>([])
const availableRerankModels = ref<any[]>([])
const availableEmbeddings = ref<EmbeddingModel[]>([])
const availableVectorDbs = ref<VectorDatabase[]>([])
const availableWebSearchConfigs = ref<any[]>([])

const enabledLLMs = computed(() => availableLLMs.value.filter(l => l.is_enabled))
const enabledEmbeddings = computed(() => availableEmbeddings.value.filter(m => m.is_enabled))
const enabledVectorDbs = computed(() => availableVectorDbs.value.filter(db => db.enable))

// 自动选中第一个启用项（当值为空或指向已禁用配置时）
watch([enabledLLMs, () => config.value.memory_config?.long_term], ([llms, lt]) => {
  if (lt && llms && llms.length > 0) {
    const isSelectedValid = llms.some(l => l.id === lt.llm_config_id)
    if (!isSelectedValid) {
      lt.llm_config_id = llms[0].id
    }
  }
}, { immediate: true, deep: true })

watch([enabledEmbeddings, () => config.value.memory_config?.long_term], ([embs, lt]) => {
  if (lt && embs && embs.length > 0) {
    const isSelectedValid = embs.some(m => m.id === lt.embedding_config_id)
    if (!isSelectedValid) {
      lt.embedding_config_id = embs[0].id
    }
  }
}, { immediate: true, deep: true })


// 加载状态
const initialLoading = ref(true)
const loadingTemplates = ref(false)
const loadingLLMs = ref(false)
const loadingRerankModels = ref(false)
const loadingEmbeddings = ref(false)
const loadingVectorDbs = ref(false)
const loadingWebSearchConfigs = ref(false)
const loading = ref(false)
const error = ref('')
const originalConfig = ref<any>({})
const isLoadingConfig = ref(false)

// Preset 管理
const presets = computed<any[]>(() => config.value.answer_llm_config.presets || [])
const isPresetDrawerOpen = ref(false)
const currentEditingPresetIdx = ref<number | null>(null)

const llmLabel = (llm: LLMConfig) => {
  const provider = llm.provider_display_name || llm.provider || '未知厂商'
  const model = llm.model_display_name || llm.model_name || '未知模型'
  return llm.is_enabled ? `${provider} - ${model}` : `${provider} - ${model} [已禁用]`
}

const rerankModelLabel = (model: any) => {
  const provider = model.provider_display_name || model.provider
  const modelName = model.model_display_name || model.model_name || `模型 ${model.id}`
  return provider ? `${provider} - ${modelName}` : modelName
}

const embeddingLabel = (m: EmbeddingModel) => {
  const provider = m.provider_display_name || m.provider || '未知厂商'
  const dims = Array.isArray(m.dimensions) ? m.dimensions.join('/') : ''
  const base = `${provider} · ${m.model_name}（${dims}维）`
  return m.is_enabled ? base : `${base}（已禁用）`
}

const vectorDbLabel = (db: VectorDatabase) => {
  const provider = db.provider_display_name || db.provider
  const base = `${provider} · ${db.vector_db_name}`
  return db.enable ? base : `${base}（已禁用）`
}


const addPreset = () => {
  if (!config.value.answer_llm_config.presets) config.value.answer_llm_config.presets = []
  const p: any = {
    id: `preset-${Date.now()}`,
    llm_config_id: undefined,
    llm_parameters: {},
    prompt_template_id: undefined,
    thinking: { supported: false },
    is_default: config.value.answer_llm_config.presets.length === 0,
  }
  if (config.value.answer_llm_config.presets.length > 0) {
    p.label = `模型 ${config.value.answer_llm_config.presets.length + 1}`
  }
  config.value.answer_llm_config.presets.push(p)
  editPreset(config.value.answer_llm_config.presets.length - 1)
}

const editPreset = (idx: number) => {
  currentEditingPresetIdx.value = idx
  isPresetDrawerOpen.value = true
}

const removePreset = (idx: number) => {
  const ps = config.value.answer_llm_config.presets as any[]
  const wasDefault = ps[idx]?.is_default
  ps.splice(idx, 1)
  if (wasDefault && ps.length > 0) ps[0].is_default = true
  if (currentEditingPresetIdx.value === idx) {
    isPresetDrawerOpen.value = false
    currentEditingPresetIdx.value = null
  } else if (currentEditingPresetIdx.value !== null && currentEditingPresetIdx.value > idx) {
    currentEditingPresetIdx.value--
  }
}

const setDefaultPreset = (idx: number) => {
  const ps = config.value.answer_llm_config.presets as any[]
  ps.forEach((p, i) => { p.is_default = i === idx })
}

const onPresetLLMChange = (idx: number) => {
  const ps = config.value.answer_llm_config.presets as any[]
  const preset = ps[idx]
  if (!preset) return
  const llm = availableLLMs.value.find(l => l.id === preset.llm_config_id)
  if (!preset.thinking) preset.thinking = { supported: false }
  preset.thinking.supported = llm?.supports_reasoning ?? false
  if (!llm) return
  const example = getProviderExample(llm.provider)
  const extraTpl = llm.supports_reasoning ? example.thinking_provider_extra_example : example.provider_extra_example
  preset.llm_parameters = {
    default_parameters: { ...example.default_parameters_example },
    provider_extra: { ...extraTpl },
  }
}

const PRESET_ACCENT_COLORS = ['#f97316', '#3b82f6', '#a855f7', '#14b8a6', '#ec4899', '#f59e0b', '#06b6d4']
const presetAccentColor = (idx: number) => PRESET_ACCENT_COLORS[idx % PRESET_ACCENT_COLORS.length]
const presetParseErrors = ref<Record<string, boolean>>({})

const getPresetParamsForEditor = (preset: any) => {
  const p = preset.llm_parameters || {}
  return {
    default_parameters: { ...(p.default_parameters || {}) },
    provider_extra: { ...(p.provider_extra || {}) },
    extra_headers: p.extra_headers ?? null,
  }
}

const setPresetParams = (preset: any, v: any) => {
  const next: Record<string, any> = {}
  if (v.default_parameters && Object.keys(v.default_parameters).length > 0) next.default_parameters = v.default_parameters
  if (v.provider_extra && Object.keys(v.provider_extra).length > 0) next.provider_extra = v.provider_extra
  if (v.extra_headers && Object.keys(v.extra_headers).length > 0) next.extra_headers = v.extra_headers
  preset.llm_parameters = next
}

// ── LLM 参数编辑器 ────────────────────────────────────────────────────────────
const llmParameters = ref<Record<string, any>>({})
const intentLlmParameters = ref<Record<string, any>>({})
const promptOptimizeLlmParameters = ref<Record<string, any>>({})
const summarySceneLlmParameters = ref<Record<string, any>>({})
const rewriteSceneLlmParameters = ref<Record<string, any>>({})
const expansionSceneLlmParameters = ref<Record<string, any>>({})
const gradingSceneLlmParameters = ref<Record<string, any>>({})
const compressionSceneLlmParameters = ref<Record<string, any>>({})
const conflictLlmParameters = ref<Record<string, any>>({})
const selfCheckLlmParameters = ref<Record<string, any>>({})

const STD_PARAM_KEYS = new Set(['temperature', 'top_p', 'max_tokens', 'max_completion_tokens', 'stop', 'presence_penalty', 'frequency_penalty', 'seed', 'reasoning_effort', 'response_format'])

function normalizeLlmParametersShape(raw: Record<string, any>): Record<string, any> {
  if (!raw || typeof raw !== 'object') return { default_parameters: {}, provider_extra: {} }
  if ('default_parameters' in raw || 'provider_extra' in raw) {
    const hdrs = raw.extra_headers && Object.keys(raw.extra_headers).length > 0 ? raw.extra_headers : null
    return { default_parameters: { ...(raw.default_parameters || {}) }, provider_extra: { ...(raw.provider_extra || {}) }, extra_headers: hdrs }
  }
  const defaults: Record<string, any> = {}
  const extra: Record<string, any> = {}
  let headers: Record<string, string> | null = null
  for (const [k, v] of Object.entries(raw)) {
    if (v === null || v === undefined || v === '') continue
    if (['stream', 'result_format', 'base_url', 'api_key', 'timeout'].includes(k)) continue
    if (k === 'extra_headers') { headers = v; continue }
    if (STD_PARAM_KEYS.has(k)) defaults[k] = v
    else extra[k] = v
  }
  return { default_parameters: defaults, provider_extra: extra, extra_headers: headers }
}

function llmParametersEditorBinding(refState: Ref<Record<string, any>>) {
  return computed({
    get: () => ({ default_parameters: { ...(refState.value.default_parameters || {}) }, provider_extra: { ...(refState.value.provider_extra || {}) }, extra_headers: refState.value.extra_headers ?? null }),
    set: (v) => {
      const next: Record<string, any> = {}
      if (v.default_parameters && Object.keys(v.default_parameters).length > 0) next.default_parameters = v.default_parameters
      if (v.provider_extra && Object.keys(v.provider_extra).length > 0) next.provider_extra = v.provider_extra
      if (v.extra_headers && Object.keys(v.extra_headers).length > 0) next.extra_headers = v.extra_headers
      refState.value = next
    },
  })
}

const intentLlmParametersEditor = llmParametersEditorBinding(intentLlmParameters)
const promptOptimizeLlmParametersEditor = llmParametersEditorBinding(promptOptimizeLlmParameters)
const summarySceneLlmParametersEditor = llmParametersEditorBinding(summarySceneLlmParameters)
const rewriteSceneLlmParametersEditor = llmParametersEditorBinding(rewriteSceneLlmParameters)
const expansionSceneLlmParametersEditor = llmParametersEditorBinding(expansionSceneLlmParameters)
const gradingSceneLlmParametersEditor = llmParametersEditorBinding(gradingSceneLlmParameters)
const compressionSceneLlmParametersEditor = llmParametersEditorBinding(compressionSceneLlmParameters)
const conflictLlmParametersEditor = llmParametersEditorBinding(conflictLlmParameters)
const selfCheckLlmParametersEditor = llmParametersEditorBinding(selfCheckLlmParameters)

// 解析错误
const answerLlmParseError = ref(false)
const intentLlmParseError = ref(false)
const summarySceneLlmParseError = ref(false)
const rewriteSceneLlmParseError = ref(false)
const expansionSceneLlmParseError = ref(false)
const gradingSceneLlmParseError = ref(false)
const compressionSceneLlmParseError = ref(false)
const promptOptimizeLlmParseError = ref(false)
const conflictLlmParseError = ref(false)
const selfCheckLlmParseError = ref(false)
const anyLlmParseError = computed(() =>
  answerLlmParseError.value || intentLlmParseError.value || summarySceneLlmParseError.value ||
  rewriteSceneLlmParseError.value || expansionSceneLlmParseError.value || gradingSceneLlmParseError.value ||
  compressionSceneLlmParseError.value || promptOptimizeLlmParseError.value || conflictLlmParseError.value ||
  selfCheckLlmParseError.value ||
  Object.values(presetParseErrors.value).some(Boolean)
)

// ── Toggle 处理 ────────────────────────────────────────────────────────────
const toggleSummaryScene = (enabled: boolean) => {
  if (!config.value.memory_config.summary_scene) {
    config.value.memory_config.summary_scene = { enabled: false, llm_config_id: undefined, llm_parameters: {}, prompt_template_id: undefined, summary_max_tokens: 512, summary_update: 'on_overflow' }
  }
  config.value.memory_config.summary_scene.enabled = enabled
}

const toggleRewriteScene = (enabled: boolean) => {
  if (!config.value.rewrite_scene) {
    config.value.rewrite_scene = { enabled: false, llm_config_id: undefined, llm_parameters: {}, prompt_template_id: undefined, prompt_template_mode: 'system' }
  }
  config.value.rewrite_scene.enabled = enabled
}

const toggleQueryExpansion = (enabled: boolean) => {
  config.value.expansion_scene_enabled = enabled
  config.value.retrieval_config.query_expansion_enabled = enabled
  if (!enabled) {
    config.value.expansion_scene = undefined
    expansionSceneLlmParameters.value = {}
  } else if (!config.value.expansion_scene) {
    config.value.expansion_scene = { llm_config_id: undefined, llm_parameters: {} }
  }
}

const toggleGradingScene = (enabled: boolean) => {
  if (!config.value.retrieval_config.grading_scene) {
    config.value.retrieval_config.grading_scene = { enabled: false, llm_config_id: undefined, llm_parameters: {}, prompt_template_id: undefined, prompt_template_mode: 'system' }
  }
  config.value.retrieval_config.grading_scene.enabled = enabled
  if (!enabled) gradingSceneLlmParameters.value = {}
}

const toggleCompressionScene = (enabled: boolean) => {
  const r = config.value.retrieval_config as any
  if (!r.compression_scene) {
    r.compression_scene = { enabled: false, mode: 'embedding', similarity_threshold: 0.3, min_segments: 1, llm_config_id: undefined, llm_parameters: {}, prompt_template_id: undefined, max_extracted_tokens: 300 }
  }
  r.compression_scene.enabled = enabled
  if (!enabled) compressionSceneLlmParameters.value = {}
}

const cragEnabled = computed({
  get: () => (config.value.retrieval_config as any).crag_config?.enabled ?? false,
  set: (val: boolean) => {
    const r = config.value.retrieval_config as any
    if (!r.crag_config) r.crag_config = { enabled: val, max_correction_rounds: 2 }
    else r.crag_config.enabled = val
  }
})

const adaptiveRoutingEnabled = computed({
  get: () => (config.value.retrieval_config as any).adaptive_routing?.enabled ?? false,
  set: (val: boolean) => {
    const r = config.value.retrieval_config as any
    r.adaptive_routing = { enabled: val }
  }
})

const webSearchFallbackEnabled = computed({
  get: () => (config.value.retrieval_config as any).web_search_fallback?.enabled ?? false,
  set: (val: boolean) => {
    const r = config.value.retrieval_config as any
    if (!r.web_search_fallback) r.web_search_fallback = { enabled: val, web_search_config_id: null, max_results: 5 }
    else r.web_search_fallback.enabled = val
  }
})

const conflictCheckEnabled = computed({
  get: () => (config.value.retrieval_config as any).conflict_check?.enabled ?? false,
  set: (val: boolean) => {
    const r = config.value.retrieval_config as any
    if (!r.conflict_check) r.conflict_check = { enabled: val, top_k_to_check: 5, llm_config_id: null }
    else r.conflict_check.enabled = val
  }
})

// 3.3 长上下文重排（Lost-in-the-Middle）—— 默认开启
const contextReorderEnabled = computed({
  get: () => (config.value.retrieval_config as any).context_reorder?.enabled ?? true,
  set: (val: boolean) => {
    const r = config.value.retrieval_config as any
    if (!r.context_reorder) r.context_reorder = { enabled: val, min_chunks: 3 }
    else r.context_reorder.enabled = val
  }
})

// 3.1 Self-RAG 生成自检
const selfCheckEnabled = computed({
  get: () => (config.value.retrieval_config as any).self_check?.enabled ?? false,
  set: (val: boolean) => {
    const r = config.value.retrieval_config as any
    if (!r.self_check) r.self_check = { enabled: val, llm_config_id: null, llm_parameters: {}, prompt_template_id: null, max_retries: 1 }
    else r.self_check.enabled = val
  }
})

// ── Payload 构建 ────────────────────────────────────────────────────────────
const buildRewriteScenePayload = () => {
  const scene = config.value.rewrite_scene
  if (!scene) return null
  return { ...scene, llm_parameters: { ...rewriteSceneLlmParameters.value } }
}

const buildExpansionScenePayload = () => {
  const scene = config.value.expansion_scene
  if (!scene) return null
  return { ...scene, llm_parameters: { ...expansionSceneLlmParameters.value } }
}

const buildSummaryScenePayload = () => {
  const scene = config.value.memory_config.summary_scene
  if (!scene) return undefined
  return { ...scene, enabled: !!scene.enabled, llm_parameters: { ...summarySceneLlmParameters.value } }
}

const buildGradingScenePayload = () => {
  const scene = config.value.retrieval_config.grading_scene
  if (!scene) return undefined
  return { ...scene, enabled: !!scene.enabled, llm_parameters: { ...gradingSceneLlmParameters.value } }
}

const buildCompressionScenePayload = () => {
  const scene = (config.value.retrieval_config as any).compression_scene
  if (!scene) return undefined
  const payload: Record<string, any> = {
    enabled: !!scene.enabled,
    mode: scene.mode ?? 'embedding',
    similarity_threshold: scene.similarity_threshold ?? 0.3,
    min_segments: scene.min_segments ?? 1,
    max_extracted_tokens: scene.max_extracted_tokens ?? 300,
  }
  if (scene.mode === 'llm') {
    payload.llm_config_id = scene.llm_config_id
    payload.llm_parameters = { ...compressionSceneLlmParameters.value }
    payload.prompt_template_id = scene.prompt_template_id
  }
  return payload
}

const buildCRAGPayload = (): Record<string, any> | null => {
  const crag = (config.value.retrieval_config as any).crag_config
  if (!crag) return null
  return { enabled: crag.enabled ?? false, max_correction_rounds: crag.max_correction_rounds ?? 2 }
}

const buildWebSearchFallbackPayload = (): Record<string, any> | null => {
  const wsf = (config.value.retrieval_config as any).web_search_fallback
  if (!wsf) return null
  return {
    enabled: wsf.enabled ?? false,
    web_search_config_id: wsf.web_search_config_id ?? null,
    max_results: wsf.max_results ?? 5,
  }
}

const buildConflictCheckPayload = (): Record<string, any> | null => {
  const cc = (config.value.retrieval_config as any).conflict_check
  if (!cc) return null
  return {
    enabled: cc.enabled ?? false,
    top_k_to_check: cc.top_k_to_check ?? 5,
    llm_config_id: cc.llm_config_id ?? null,
    llm_parameters: { ...conflictLlmParameters.value },
  }
}

const buildContextReorderPayload = (): Record<string, any> | null => {
  const cr = (config.value.retrieval_config as any).context_reorder
  if (!cr) return null
  return { enabled: cr.enabled ?? true, min_chunks: cr.min_chunks ?? 3 }
}

const buildSelfCheckPayload = (): Record<string, any> | null => {
  const sc = (config.value.retrieval_config as any).self_check
  if (!sc) return null
  return {
    enabled: sc.enabled ?? false,
    llm_config_id: sc.llm_config_id ?? null,
    llm_parameters: { ...selfCheckLlmParameters.value },
    prompt_template_id: sc.prompt_template_id ?? null,
    max_retries: sc.max_retries ?? 1,
  }
}

const buildRetrievalConfigPayload = () => ({
  ...config.value.retrieval_config,
  enable_rerank: Boolean(config.value.retrieval_config.enable_rerank && config.value.retrieval_config.rerank_model_id),
  grading_scene: buildGradingScenePayload(),
  crag_config: buildCRAGPayload(),
  compression_scene: buildCompressionScenePayload(),
  adaptive_routing: adaptiveRoutingEnabled.value ? { enabled: true } : null,
  web_search_fallback: buildWebSearchFallbackPayload(),
  conflict_check: buildConflictCheckPayload(),
  context_reorder: buildContextReorderPayload(),
  self_check: buildSelfCheckPayload(),
  // 不再在 retrieval_config 中写入 rewrite_scene / expansion_scene（已迁移至顶层字段）
})

const buildAnswerLLMConfigPayload = () => {
  const ps = config.value.answer_llm_config.presets as any[]
  if (ps && ps.length > 0) return { prompt_template_mode: 'system', presets: ps.map(p => ({ ...p })) }
  return { ...config.value.answer_llm_config, llm_parameters: { ...llmParameters.value } }
}

const buildFastLLMConfigPayload = () => ({
  intent: { ...config.value.fast_llm_config.intent, llm_parameters: { ...intentLlmParameters.value } },
  prompt_optimize: { ...config.value.fast_llm_config.prompt_optimize, llm_parameters: { ...promptOptimizeLlmParameters.value } },
})

const buildCurrentSnapshot = () => ({
  ...config.value,
  answer_llm_config: buildAnswerLLMConfigPayload(),
  fast_llm_config: buildFastLLMConfigPayload(),
  rewrite_scene: buildRewriteScenePayload(),
  expansion_scene: buildExpansionScenePayload(),
  retrieval_config: buildRetrievalConfigPayload(),
  memory_config: { ...config.value.memory_config, summary_scene: buildSummaryScenePayload() }
})

const hasChanges = computed(() => JSON.stringify(buildCurrentSnapshot()) !== JSON.stringify(originalConfig.value || {}))

const getRangeStyle = (value: unknown, min: unknown, max: unknown, color = '#3b82f6') => {
  const parsedMin = Number(min ?? 0)
  const parsedMax = Number(max ?? 1)
  const parsedValue = Number(value ?? parsedMin)
  const safeRange = parsedMax - parsedMin || 1
  const pct = ((Math.min(Math.max(parsedValue, parsedMin), parsedMax) - parsedMin) / safeRange) * 100
  return { '--progress': `${pct}%`, '--progress-color': color }
}

// ── 数据加载 ────────────────────────────────────────────────────────────────
const loadTemplates = async () => {
  loadingTemplates.value = true
  try {
    const res = await getPromptTemplates(1, 100, { is_enabled: true, sort_by: 'template_type', sort_order: 'asc' })
    if (res.success && res.data) availableTemplates.value = res.data.items
  } finally { loadingTemplates.value = false }
}

const loadLLMs = async () => {
  loadingLLMs.value = true
  try {
    const res = await getLLMConfigs(1, 100)
    if (res.success && res.data) {
      const items = res.data.items
      availableLLMs.value = [...items.filter(l => l.is_enabled), ...items.filter(l => !l.is_enabled)]
    }
  } finally { loadingLLMs.value = false }
}

const loadRerankModels = async () => {
  loadingRerankModels.value = true
  try {
    const { getRerankModels } = await import('@/services/configuration/rerankModelApi')
    const res = await getRerankModels(1, 100)
    if (res.success && res.data) availableRerankModels.value = res.data.items.filter((m: any) => m.is_enabled)
  } finally { loadingRerankModels.value = false }
}

const loadEmbeddings = async () => {
  loadingEmbeddings.value = true
  try {
    const res = await getEmbeddingModels(1, 100)
    if (res.success && res.data) {
      const items = res.data.items
      availableEmbeddings.value = [...items.filter(m => m.is_enabled), ...items.filter(m => !m.is_enabled)]
    }
  } finally { loadingEmbeddings.value = false }
}

const loadVectorDbs = async () => {
  loadingVectorDbs.value = true
  try {
    const res = await getVectorDatabases(1, 100)
    if (res.success && res.data) {
      const items = res.data.items
      availableVectorDbs.value = [...items.filter((db: any) => db.enable), ...items.filter((db: any) => !db.enable)]
    }
  } finally { loadingVectorDbs.value = false }
}

const loadWebSearchConfigs = async () => {
  loadingWebSearchConfigs.value = true
  try {
    const { fetchWebSearchConfigs } = await import('@/services/configuration/qaConfigApi')
    availableWebSearchConfigs.value = await fetchWebSearchConfigs()
  } catch { /* ignore */ } finally { loadingWebSearchConfigs.value = false }
}

const loadCurrentConfig = async () => {
  isLoadingConfig.value = true
  initialLoading.value = true
  try {
    const res = await getQAConfigDefaults()
    if (res.success && res.data) {
      const data = res.data
      const answer = data.answer_llm_config || {}
      const fastLlmRaw = data.fast_llm_config || {}
      const intent = fastLlmRaw.intent || (data as any).intent_llm_config || {}
      const retrieval = data.retrieval_config || {}
      const memory = data.memory_config || {}
      // 优先用顶层独立字段，fallback 到 retrieval_config 中的嵌入值
      const rwScene = data.rewrite_scene ?? retrieval.rewrite_scene ?? null
      const expScene = data.expansion_scene ?? retrieval.expansion_scene ?? null

      let loadedPresets: any[] = []
      if (Array.isArray(answer.presets) && answer.presets.length > 0) {
        loadedPresets = answer.presets.map((p: any) => {
          const llm = availableLLMs.value.find((l: any) => l.id === p.llm_config_id)
          return {
            id: p.id,
            llm_config_id: p.llm_config_id,
            llm_parameters: normalizeLlmParametersShape(p.llm_parameters || {}),
            prompt_template_id: p.prompt_template_id ?? answer.prompt_template_id ?? undefined,
            thinking: { supported: llm ? (llm.supports_reasoning ?? false) : (p.thinking?.supported ?? false) },
            is_default: p.is_default ?? false,
            model_display_name: p.model_display_name,
          }
        })
      } else if (answer.llm_config_id) {
        const llm = availableLLMs.value.find((l: any) => l.id === answer.llm_config_id)
        loadedPresets = [{ id: 'preset-default', llm_config_id: answer.llm_config_id, llm_parameters: normalizeLlmParametersShape(answer.llm_parameters || {}), prompt_template_id: answer.prompt_template_id ?? undefined, thinking: { supported: llm?.supports_reasoning ?? false }, is_default: true }]
      }

      const expEnabled = !!(expScene && expScene.llm_config_id)

      config.value = {
        answer_llm_config: {
          llm_config_id: answer.llm_config_id,
          llm_parameters: { ...(answer.llm_parameters || {}) },
          prompt_template_mode: answer.prompt_template_mode,
          prompt_template_id: answer.prompt_template_id,
          presets: loadedPresets,
        },
        fast_llm_config: {
          intent: { llm_config_id: intent.llm_config_id, llm_parameters: { ...(intent.llm_parameters || {}) }, prompt_template_id: intent.prompt_template_id },
          prompt_optimize: { llm_config_id: undefined, llm_parameters: {}, prompt_template_id: undefined },
        },
        // 顶层独立字段
        rewrite_scene: rwScene ?? { enabled: false, llm_config_id: undefined, llm_parameters: {}, prompt_template_id: undefined, prompt_template_mode: 'system' },
        expansion_scene: expScene ?? undefined,
        expansion_scene_enabled: expEnabled,
        retrieval_config: {
          retrieve_n: retrieval.retrieve_n ?? RETRIEVAL_DEFAULTS.retrieve_n,
          top_k: retrieval.top_k ?? RETRIEVAL_DEFAULTS.top_k,
          similarity_threshold: retrieval.similarity_threshold ?? RETRIEVAL_DEFAULTS.similarity_threshold,
          enable_rerank: retrieval.enable_rerank ?? RETRIEVAL_DEFAULTS.enable_rerank,
          rerank_model_id: retrieval.rerank_model_id ?? undefined,
          rerank_top_n: retrieval.rerank_top_n ?? RETRIEVAL_DEFAULTS.rerank_top_n,
          rerank_threshold: retrieval.rerank_threshold ?? RETRIEVAL_DEFAULTS.rerank_threshold,
          enable_hybrid_search: retrieval.enable_hybrid_search ?? retrieval.enable_bm25 ?? RETRIEVAL_DEFAULTS.enable_hybrid_search,
          hybrid_fallback_strategy: retrieval.hybrid_fallback_strategy ?? RETRIEVAL_DEFAULTS.hybrid_fallback_strategy,
          query_expansion_enabled: expEnabled,
          query_expansion_count: retrieval.query_expansion_count ?? RETRIEVAL_DEFAULTS.query_expansion_count,
          enable_parent_context: retrieval.enable_parent_context ?? RETRIEVAL_DEFAULTS.enable_parent_context,
          inject_parent_content: retrieval.inject_parent_content ?? RETRIEVAL_DEFAULTS.inject_parent_content,
          parent_window_tokens: retrieval.parent_window_tokens ?? RETRIEVAL_DEFAULTS.parent_window_tokens,
          parent_max_tokens: retrieval.parent_max_tokens ?? RETRIEVAL_DEFAULTS.parent_max_tokens,
          grading_scene: retrieval.grading_scene ?? undefined,
          compression_scene: retrieval.compression_scene ?? undefined,
        },
        memory_config: (() => {
          // 迁移：旧 enabled=true 对应 rewrite_context_enabled=true AND inject_enabled=true
          const legacyEnabled = memory.enabled ?? false
          const rewriteCtxEnabled = memory.rewrite_context_enabled ?? legacyEnabled
          const injectEnabled = memory.inject_enabled ?? legacyEnabled
          return {
            rewrite_context_enabled: rewriteCtxEnabled,
            inject_enabled: injectEnabled,
            related_top_n: memory.related_top_n ?? MEMORY_DEFAULTS.related_top_n,
            relevance_min_score: memory.relevance_min_score ?? MEMORY_DEFAULTS.relevance_min_score,
            dedup_threshold: memory.dedup_threshold ?? MEMORY_DEFAULTS.dedup_threshold,
            scan_limit_turns: memory.scan_limit_turns ?? MEMORY_DEFAULTS.scan_limit_turns,
            denoise_enabled: memory.denoise_enabled ?? MEMORY_DEFAULTS.denoise_enabled,
            coreference_detection_enabled: memory.coreference_detection_enabled ?? MEMORY_DEFAULTS.coreference_detection_enabled,
            rewrite_context_min_score: memory.rewrite_context_min_score ?? MEMORY_DEFAULTS.rewrite_context_min_score,
            summary_scene: memory.summary_scene ?? undefined,
            long_term: { ...LONG_TERM_DEFAULTS, ...(memory.long_term ?? {}) },
          }
        })()
      }

      enableRerank.value = config.value.retrieval_config.enable_rerank ?? false
      llmParameters.value = normalizeLlmParametersShape(answer.llm_parameters || {})
      intentLlmParameters.value = normalizeLlmParametersShape(intent.llm_parameters || {})

      if (fastLlmRaw.prompt_optimize) {
        config.value.fast_llm_config.prompt_optimize = { llm_config_id: fastLlmRaw.prompt_optimize.llm_config_id, llm_parameters: fastLlmRaw.prompt_optimize.llm_parameters || {}, prompt_template_id: fastLlmRaw.prompt_optimize.prompt_template_id }
        promptOptimizeLlmParameters.value = normalizeLlmParametersShape(fastLlmRaw.prompt_optimize.llm_parameters || {})
      }

      const summaryScene = memory.summary_scene
      summarySceneLlmParameters.value = (summaryScene?.enabled && summaryScene.llm_parameters) ? normalizeLlmParametersShape(summaryScene.llm_parameters) : {}
      rewriteSceneLlmParameters.value = (rwScene?.enabled && rwScene.llm_parameters) ? normalizeLlmParametersShape(rwScene.llm_parameters) : {}
      expansionSceneLlmParameters.value = (expScene?.llm_config_id && expScene.llm_parameters) ? normalizeLlmParametersShape(expScene.llm_parameters) : {}

      const gradingScene = retrieval.grading_scene
      gradingSceneLlmParameters.value = (gradingScene?.enabled && gradingScene.llm_parameters) ? normalizeLlmParametersShape(gradingScene.llm_parameters) : {}

      const compressionScene = retrieval.compression_scene
      if (compressionScene?.enabled) {
        ;(config.value.retrieval_config as any).compression_scene = { ...compressionScene }
        compressionSceneLlmParameters.value = (compressionScene.mode === 'llm' && compressionScene.llm_parameters) ? normalizeLlmParametersShape(compressionScene.llm_parameters) : {}
      } else {
        compressionSceneLlmParameters.value = {}
      }

      const cragData = retrieval.crag_config
      ;(config.value.retrieval_config as any).crag_config = cragData
        ? { enabled: cragData.enabled ?? false, max_correction_rounds: cragData.max_correction_rounds ?? 2 }
        : undefined

      const adaptiveData = retrieval.adaptive_routing
      ;(config.value.retrieval_config as any).adaptive_routing = adaptiveData
        ? { enabled: adaptiveData.enabled ?? false }
        : undefined

      const webSearchFallbackData = retrieval.web_search_fallback
      ;(config.value.retrieval_config as any).web_search_fallback = webSearchFallbackData
        ? { enabled: webSearchFallbackData.enabled ?? false, web_search_config_id: webSearchFallbackData.web_search_config_id ?? null, max_results: webSearchFallbackData.max_results ?? 5 }
        : undefined

      const conflictCheckData = retrieval.conflict_check
      ;(config.value.retrieval_config as any).conflict_check = conflictCheckData
        ? { enabled: conflictCheckData.enabled ?? false, top_k_to_check: conflictCheckData.top_k_to_check ?? 5, llm_config_id: conflictCheckData.llm_config_id ?? null }
        : undefined
      conflictLlmParameters.value = (conflictCheckData?.enabled && conflictCheckData.llm_parameters) ? normalizeLlmParametersShape(conflictCheckData.llm_parameters) : {}

      // 3.3 长上下文重排（默认开启；旧配置缺省时也视为开启）
      const reorderData = retrieval.context_reorder
      ;(config.value.retrieval_config as any).context_reorder = reorderData
        ? { enabled: reorderData.enabled ?? true, min_chunks: reorderData.min_chunks ?? 3 }
        : { enabled: true, min_chunks: 3 }

      // 3.1 Self-RAG 生成自检
      const selfCheckData = retrieval.self_check
      ;(config.value.retrieval_config as any).self_check = {
        enabled: selfCheckData?.enabled ?? false,
        llm_config_id: selfCheckData?.llm_config_id ?? null,
        prompt_template_id: selfCheckData?.prompt_template_id ?? null,
        max_retries: selfCheckData?.max_retries ?? 1,
      }
      selfCheckLlmParameters.value = (selfCheckData?.enabled && selfCheckData.llm_parameters) ? normalizeLlmParametersShape(selfCheckData.llm_parameters) : {}

      originalConfig.value = JSON.parse(JSON.stringify(buildCurrentSnapshot()))
    } else {
      config.value = createEmptyConfig()
      enableRerank.value = false
      llmParameters.value = {}
      intentLlmParameters.value = {}
      summarySceneLlmParameters.value = {}
      rewriteSceneLlmParameters.value = {}
      expansionSceneLlmParameters.value = {}
      gradingSceneLlmParameters.value = {}
      compressionSceneLlmParameters.value = {}
      conflictLlmParameters.value = {}
      originalConfig.value = JSON.parse(JSON.stringify(buildCurrentSnapshot()))
    }
  } catch (err) {
    console.error('加载配置失败:', err)
    error.value = '加载配置失败，请稍后重试'
  } finally {
    initialLoading.value = false
    setTimeout(() => { isLoadingConfig.value = false }, 100)
  }
}

// ── 保存配置 ────────────────────────────────────────────────────────────────
const handleSave = async () => {
  loading.value = true
  error.value = ''

  const errors: string[] = []

  if (!config.value.fast_llm_config.intent.llm_config_id) {
    errors.push('意图识别：必须选择意图识别 LLM')
  }

  const ps = config.value.answer_llm_config.presets as any[]
  if (!ps || ps.length === 0) errors.push('应答 LLM：至少需要配置一个 Preset')
  else {
    if (ps.some((p: any) => !p.llm_config_id)) errors.push('应答 LLM：所有 Preset 均需选择模型')
    if (ps.some((p: any) => !p.prompt_template_id)) errors.push('应答 LLM：所有 Preset 均需选择提示词模板')
  }

  const rc = config.value.retrieval_config
  if (rc.top_k > rc.retrieve_n) errors.push('知识检索：召回数量 K 不得超过候选数 N')
  if (rc.enable_rerank && !rc.rerank_model_id) errors.push('知识检索：开启 Rerank 时需选择精排模型')
  if (rc.enable_rerank && rc.rerank_top_n > rc.top_k) errors.push('知识检索：Rerank 返回数不得超过 K')

  if (config.value.rewrite_scene?.enabled && !config.value.rewrite_scene?.llm_config_id) {
    errors.push('查询重写：已启用但未选择重写模型')
  }
  if (config.value.expansion_scene_enabled && !config.value.expansion_scene?.llm_config_id) {
    errors.push('查询扩展：已启用但未选择扩展模型')
  }
  if (rc.grading_scene?.enabled && !rc.grading_scene?.llm_config_id) {
    errors.push('文档分级：已启用但未选择分级模型')
  }
  const cs = (rc as any).compression_scene
  if (cs?.enabled && cs.mode === 'llm' && !cs.llm_config_id) {
    errors.push('上下文压缩（LLM 模式）：需选择压缩模型')
  }
  const summaryScene = config.value.memory_config.summary_scene
  if (summaryScene?.enabled && !summaryScene?.llm_config_id) {
    errors.push('会话标题生成：已启用但未选择模型')
  }

  if (errors.length > 0) {
    error.value = errors.join('；')
    loading.value = false
    return
  }

  try {
    const payload: any = {
      answer_llm_config: buildAnswerLLMConfigPayload(),
      fast_llm_config: buildFastLLMConfigPayload(),
      retrieval_config: buildRetrievalConfigPayload(),
      memory_config: { ...config.value.memory_config, summary_scene: buildSummaryScenePayload() },
      rewrite_scene: buildRewriteScenePayload(),
      expansion_scene: buildExpansionScenePayload(),
    }

    const res = await updateQAConfigDefaults(payload)
    if (res.success) {
      toastSuccess('配置保存成功')
      await loadCurrentConfig()
    } else {
      toastError(res.message || '保存失败')
    }
  } catch (err: any) {
    toastError(err.response?.data?.detail || err.response?.data?.message || '保存失败，请稍后重试')
  } finally {
    loading.value = false
  }
}

const confirmRefresh = async () => {
  loading.value = true
  error.value = ''
  try { await loadCurrentConfig() } catch { /* ignore */ } finally { loading.value = false }
}

// ── Watchers ────────────────────────────────────────────────────────────────
watch(() => config.value.answer_llm_config.llm_config_id, (n, o) => { if (n !== o && !isLoadingConfig.value) llmParameters.value = {} })
watch(() => config.value.memory_config.summary_scene?.llm_config_id, (n, o) => { if (n !== o && !isLoadingConfig.value) summarySceneLlmParameters.value = {} })
watch(() => config.value.rewrite_scene?.llm_config_id, (n, o) => { if (n !== o && !isLoadingConfig.value) rewriteSceneLlmParameters.value = {} })
watch(() => enableRerank.value, (v) => {
  config.value.retrieval_config.enable_rerank = v
  if (!v) config.value.retrieval_config.rerank_model_id = undefined
})
watch(() => config.value.memory_config.inject_enabled, (enabled) => {
  if (enabled) {
    const mc = config.value.memory_config
    if (mc.related_top_n == null) mc.related_top_n = MEMORY_DEFAULTS.related_top_n
    if (mc.relevance_min_score == null) mc.relevance_min_score = MEMORY_DEFAULTS.relevance_min_score
    if (mc.dedup_threshold == null) mc.dedup_threshold = MEMORY_DEFAULTS.dedup_threshold
  }
})

onMounted(async () => {
  await loadLLMs()
  await Promise.all([loadTemplates(), loadRerankModels(), loadEmbeddings(), loadVectorDbs(), loadCurrentConfig(), loadWebSearchConfigs()])
})
</script>

<style scoped>
input[type="range"] { -webkit-appearance: none; appearance: none; background: transparent; }
input[type="range"]::-webkit-slider-thumb {
  -webkit-appearance: none; appearance: none;
  width: 16px; height: 16px; background: #fff;
  border: 2px solid #2563eb; border-radius: 50%;
  cursor: pointer; box-shadow: 0 1px 3px rgba(0,0,0,.1); margin-top: -6px;
}
input[type="range"]::-moz-range-thumb {
  width: 16px; height: 16px; background: #fff;
  border: 2px solid #2563eb; border-radius: 50%;
  cursor: pointer; box-shadow: 0 1px 3px rgba(0,0,0,.1);
}
input[type="range"]::-webkit-slider-runnable-track {
  background: linear-gradient(to right, var(--progress-color,#3b82f6) 0%, var(--progress-color,#3b82f6) var(--progress,0%), #e5e7eb var(--progress,0%));
  border-radius: 4px; height: 4px;
}
input[type="range"]::-moz-range-track {
  background: linear-gradient(to right, var(--progress-color,#3b82f6) 0%, var(--progress-color,#3b82f6) var(--progress,0%), #e5e7eb var(--progress,0%));
  border-radius: 4px; height: 4px;
}
input[type="range"].range-indigo::-webkit-slider-thumb { border-color: #6366f1; }
input[type="range"].range-cyan::-webkit-slider-thumb { border-color: #06b6d4; }
input[type="range"].range-indigo::-moz-range-thumb { border-color: #6366f1; }
input[type="range"].range-cyan::-moz-range-thumb { border-color: #06b6d4; }
input[type="range"]:disabled { opacity: .5; cursor: not-allowed; }

/* 箭头Tab样式 */
.step-tab-item {
  position: relative;
  padding: 12px 20px;
  height: 60px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  flex: 1;
  max-width: 180px;
  min-width: 150px;
  clip-path: polygon(
    0% 0%,
    calc(100% - 12px) 0%,
    100% 50%,
    calc(100% - 12px) 100%,
    0% 100%,
    calc(0% + 12px) 50%
  );
  transition: all 0.3s ease;
  font-size: 13px;
}

.step-tab-text {
  position: relative;
  z-index: 2;
  font-weight: 700;
  font-size: 14px;
  line-height: 1.2;
  text-align: center;
  width: 100%;
}

.step-tab-desc {
  position: relative;
  z-index: 2;
  font-size: 10px;
  opacity: 0.9;
  line-height: 1.1;
  width: 100%;
  text-align: center;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  padding: 0 4px;
}

/* 激活状态 */
.step-tab-active {
  background: var(--tab-color);
  color: white;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
}

/* 未激活状态 */
.step-tab-inactive {
  background: linear-gradient(135deg, #f8fafc 0%, #e2e8f0 100%);
  color: #64748b;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.08);
}

.step-tab-inactive:hover {
  background: linear-gradient(135deg, #e2e8f0 0%, #cbd5e1 100%);
  color: #334155;
  box-shadow: 0 3px 8px rgba(0, 0, 0, 0.12);
}
</style>

<template>
  <div class="flex flex-col h-full overflow-hidden">
    <PageHead title="问答编排" subtitle="按 RAG Graph 节点执行顺序配置。知识空间只锁定新会话；其余节点保存后立即生效。" />

    <!-- 顶部操作栏 -->
    <div class="flex items-center justify-end gap-3 px-6 py-3 border-b border-gray-200 bg-white shrink-0">
      <div v-if="error" class="flex-1 min-w-0 px-3 py-1.5 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">
        {{ error }}
      </div>
      <button
        @click="confirmRefresh"
        :disabled="loading || initialLoading"
        class="btn"
      >
        刷新
      </button>
      <button
        @click="handleSave"
        :disabled="loading || !hasChanges || anyLlmParseError"
        :title="anyLlmParseError ? '存在参数 JSON 格式错误，请先修正' : ''"
        class="btn btn-primary"
      >
        {{ loading ? '保存中...' : '保存配置' }}
      </button>
    </div>

    <!-- 主体：知识空间 + 顶部Tab + 左侧导航 + 右侧面板 -->
    <div class="flex flex-1 flex-col overflow-hidden">

      <!-- 知识空间：会话级绑定，不是 Graph 节点 -->
      <div
        id="kb-binding"
        class="shrink-0 border-b px-6 py-3 transition-shadow"
        :class="kbBarHighlight
          ? 'bg-teal-50 border-teal-300 kb-space-highlight'
          : knowledgeBaseReady
            ? 'bg-white border-gray-200'
            : 'bg-amber-50/40 border-amber-200'"
      >
        <div class="flex items-center gap-3 flex-wrap">
          <div class="flex items-center gap-1.5 shrink-0">
            <span class="text-sm font-semibold text-gray-800">知识空间</span>
            <span class="text-red-500 text-xs font-bold">*</span>
            <span class="text-[11px] font-medium px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200">仅新会话</span>
            <span
              class="text-[11px]"
              :class="initialLoading ? 'text-slate-400' : knowledgeBaseReady ? 'text-teal-700' : 'text-amber-700'"
            >
              {{ initialLoading ? '加载中' : knowledgeBaseReady ? '已绑定' : '未就绪' }}
            </span>
          </div>
          <div class="flex items-center gap-x-4 gap-y-2 flex-1 min-w-0 flex-wrap">
            <label class="flex items-center gap-1.5 min-w-0">
              <span class="text-xs text-gray-500 shrink-0">向量库</span>
              <select
                class="min-w-[10rem] max-w-[16rem] px-2 py-1 border border-teal-200 rounded-lg focus:ring-1 focus:ring-teal-400 text-sm bg-white"
                :value="kbSelectKey"
                :disabled="loadingVectorDbs || initialLoading"
                @change="handleKbVectorDbChange(($event.target as HTMLSelectElement).value)"
              >
                <option value="">{{ loadingVectorDbs ? '加载中...' : '请选择向量库' }}</option>
                <option v-for="db in enabledVectorDbs" :key="db.id" :value="`${db.provider}::${db.vector_db_name}`">
                  {{ vectorDbLabel(db) }}
                </option>
              </select>
            </label>
            <label class="flex items-center gap-1.5 min-w-0">
              <span class="text-xs text-gray-500 shrink-0">集合</span>
              <select
                v-model="config.knowledge_base.collection_name"
                class="min-w-[10rem] max-w-[18rem] px-2 py-1 border border-teal-200 rounded-lg focus:ring-1 focus:ring-teal-400 text-sm bg-white"
                :disabled="!config.knowledge_base.provider || loadingKbCollections || initialLoading"
                @change="handleKbCollectionChange"
              >
                <option value="">{{ loadingKbCollections ? '加载中...' : (config.knowledge_base.provider ? '请选择集合' : '请先选择向量库') }}</option>
                <option v-for="col in kbCollections" :key="col.name" :value="col.name">
                  {{ col.name }}{{ col.dimension ? `（${col.dimension}D）` : '' }}
                </option>
              </select>
            </label>
            <label class="flex items-center gap-1.5 min-w-0">
              <span class="text-xs text-gray-500 shrink-0">嵌入模型</span>
              <select
                v-model.number="config.knowledge_base.embedding_config_id"
                class="min-w-[12rem] max-w-[20rem] px-2 py-1 border border-teal-200 rounded-lg focus:ring-1 focus:ring-teal-400 text-sm bg-white"
                :disabled="!config.knowledge_base.dimension || loadingEmbeddings || initialLoading"
              >
                <option :value="undefined">{{ loadingEmbeddings ? '加载中...' : '请选择嵌入模型' }}</option>
                <option v-for="m in kbCompatibleEmbeddings" :key="m.id" :value="m.id">{{ embeddingLabel(m) }}</option>
              </select>
            </label>
            <div class="flex items-center gap-1.5 shrink-0">
              <span class="text-xs text-gray-500">维度</span>
              <span class="px-2 py-1 bg-slate-50 border border-teal-200 rounded-lg text-sm text-gray-700 min-w-[4.5rem] text-center">
                {{ config.knowledge_base.dimension ? `${config.knowledge_base.dimension}D` : '—' }}
              </span>
            </div>
          </div>
        </div>
      </div>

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
                      <span
                        v-else
                        class="text-[10px] px-1.5 py-0.5 rounded shrink-0 font-medium"
                        :class="getSectionEnabled(sec.key) ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-400'"
                      >{{ getSectionEnabled(sec.key) ? '已开' : '未开' }}</span>
                    </div>
                    <div class="text-xs mt-0.5 truncate" :class="activeSection === sec.key ? 'text-slate-500' : 'text-slate-400'">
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
            <SectionHeader color="#f59e0b" title="① 意图识别" effect="live" desc="所有检索路径的入口。判断问题是知识库问答 / 闲聊 / 超范围；建议选轻量快速模型（如 DeepSeek-V3、Qwen-Turbo），与应答模型分流以降成本和延迟。" :required="true" />
            <div class="mt-5 space-y-4">
              <LLMSceneSelector
                v-model:llm-config-id="config.fast_llm_config.intent.llm_config_id"
                v-model:params="intentLlmParametersEditor"
                v-model:prompt-template-id="config.fast_llm_config.intent.prompt_template_id"
                :show-prompt-template="true"
                :llm-list="availableLLMs"
                :template-list="availableTemplates"
                :loading-llm="loadingLLMs"
                :loading-templates="loadingTemplates"
                model-placeholder="请选择意图识别模型"
                @parse-error="intentLlmParseError = $event"
              />

              <!-- 自适应路由 -->
              <ToggleCard color="#16a34a" :enabled="adaptiveRoutingEnabled"
                title="自适应路由（Adaptive RAG）"
                desc="开启后：闲聊走快速回复；与库无关的计算/编程/翻译可直接生成；其余（含可能落在已绑定知识库中的问题）一律检索。分类会参考当前绑定的集合名。"
                @toggle="adaptiveRoutingEnabled = $event">
                <div class="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 flex items-start gap-2 mt-1">
                  <svg class="w-4 h-4 shrink-0 mt-0.5 text-amber-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
                  </svg>
                  <span>1. rag：可能由已绑定知识库回答的提问（拿不准也走检索，含小说情节/上传资料等）；2. no_retrieval：仅限与库无关的纯计算、编程、翻译；3. quick_reply：闲聊问候与明显超纲。</span>
                </div>
              </ToggleCard>
            </div>
          </div>

          <!-- ② 规划检索 -->
          <div v-if="activeSection === 'rewrite'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#14b8a6" title="② 规划检索" effect="live" desc="根据对话生成离开聊天也能检索的查询，再交给向量库。建议使用与应答同级的模型并收小思考预算；保存后始终启用。" :required="true" />
            <div class="mt-5 space-y-4">
              <LLMSceneSelector
                v-model:llm-config-id="config.rewrite_scene!.llm_config_id"
                v-model:params="rewriteSceneLlmParametersEditor"
                v-model:prompt-template-id="config.rewrite_scene!.prompt_template_id"
                :show-prompt-template="true"
                :llm-list="availableLLMs" :template-list="availableTemplates"
                :loading-llm="loadingLLMs" :loading-templates="loadingTemplates"
                model-placeholder="请选择规划模型"
                @parse-error="rewriteSceneLlmParseError = $event"
              />

              <!-- 参考短期历史 -->
              <div class="flex items-center justify-between p-4 rounded-xl border transition-colors"
                :class="[
                  !config.memory_config.stm_enabled
                    ? 'opacity-40 pointer-events-none border-dashed border-gray-200 bg-gray-50/30'
                    : (config.memory_config.rewrite_context_enabled
                      ? 'border-teal-300 bg-teal-50/40'
                      : 'border-dashed border-gray-200 bg-gray-50/30')
                ]">
                <div class="flex-1 pr-4">
                  <div class="flex items-center gap-2 mb-1">
                    <span class="text-sm font-semibold text-gray-700">参考短期历史（Session 记忆）</span>
                    <span v-if="config.memory_config.rewrite_context_enabled"
                      class="text-xs font-medium px-1.5 py-0.5 rounded bg-teal-100 text-teal-700">已启用</span>
                  </div>
                  <p class="text-xs text-gray-500 leading-5">
                    需先开启⑤短期记忆。开启后规划模型读取最近几轮对话，生成自包含检索句。<br>
                    助手旧结论不会作为检索关键词。关闭则只根据当前单句规划，多轮追问容易丢事件。
                  </p>
                  <button
                    type="button"
                    class="mt-2 text-xs font-medium text-violet-600 hover:text-violet-800"
                    @click="activeSection = 'inject'"
                  >去⑤配置短期记忆（最近 k 轮 / token 预算）</button>
                </div>
                <label class="relative inline-flex items-center cursor-pointer shrink-0">
                  <input v-model="config.memory_config.rewrite_context_enabled" type="checkbox" class="sr-only peer"
                    :disabled="!config.memory_config.stm_enabled">
                  <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-teal-300 rounded-full peer peer-checked:bg-teal-500"></div>
                  <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                </label>
              </div>
            </div>
          </div>

          <!-- ③ 知识检索 -->
          <div v-if="activeSection === 'retrieve'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#06b6d4" title="③ 知识检索" effect="live" desc="稠密与稀疏各跑全库一路、RRF 融合，可选混合检索与 Rerank 精排。保存后立即对所有进行中的会话生效，不会被会话快照锁住。" :required="true" />
            <div class="mt-5 space-y-5">
              <div class="rounded-xl border border-emerald-200 bg-emerald-50/60 px-3 py-2 text-sm text-emerald-800">
                保存后立即生效：召回窗口 N、最终 Top-K、相似度阈值、混合检索、Rerank 开关与阈值。正在进行的对话下一问就会用新策略，无需新开会话。
              </div>
              <!-- 基础参数 -->
              <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 p-4 bg-cyan-50/40 rounded-xl border border-cyan-100">
                <div class="flex flex-col gap-1.5">
                  <label class="text-xs font-semibold text-cyan-700 uppercase flex items-center gap-1">
                    <span class="text-red-500">*</span> 召回窗口 N
                  </label>
                  <input v-model.number="config.retrieval_config.retrieve_n" type="number" min="10" max="1000"
                    class="w-full px-2 py-1.5 border border-cyan-200 rounded-lg focus:ring-1 focus:ring-cyan-400 text-sm">
                  <p class="text-xs text-gray-400">稠密/稀疏/RRF 候选池大小；保存后立即生效</p>
                </div>
                <div class="flex flex-col gap-1.5">
                  <label class="text-xs font-semibold text-cyan-700 uppercase flex items-center gap-1">
                    <span class="text-red-500">*</span> 最终 Top-K
                  </label>
                  <input v-model.number="config.retrieval_config.top_k" type="number" min="1" :max="config.retrieval_config.retrieve_n || 100"
                    class="w-full px-2 py-1.5 border border-cyan-200 rounded-lg focus:ring-1 focus:ring-cyan-400 text-sm">
                  <p class="text-xs text-gray-400">进模型条数；开启精排时精排也截取为 K（K ≤ N）</p>
                </div>
                <div class="flex flex-col gap-1.5 col-span-2">
                  <div class="flex items-center justify-between">
                    <label class="text-xs font-semibold text-cyan-700 uppercase">相似度阈值</label>
                    <span class="text-xs font-bold text-cyan-600">{{ (config.retrieval_config.similarity_threshold ?? 0).toFixed(2) }}</span>
                  </div>
                  <input v-model.number="config.retrieval_config.similarity_threshold" type="range" min="0" max="1" step="0.01"
                    class="range-cyan h-2 rounded-lg appearance-none cursor-pointer"
                    :style="getRangeStyle(config.retrieval_config.similarity_threshold, 0, 1, '#06b6d4')">
                  <p class="text-xs text-gray-400">仅纯稠密路生效（0 = 不过滤）；混合检索不对融合分套此阈值</p>
                </div>
              </div>

              <!-- 双路混合 -->
              <ToggleCard color="#6366f1" :enabled="config.retrieval_config.enable_hybrid_search ?? false"
                title="双路混合检索" desc="稠密与稀疏各跑全库一路，RRF 融合后再精排到 Top-K（需向量库 hybrid_support=native）"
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
                  <div class="flex flex-wrap items-center gap-3 mt-3 pt-3 border-t border-gray-100">
                    <label class="text-xs font-medium text-gray-700 shrink-0">稀疏配额</label>
                    <input v-model.number="config.retrieval_config.sparse_quota_terms" type="number" min="0" max="10"
                      class="w-16 px-2 py-1 text-xs border border-gray-300 rounded-lg" title="挑词数，0=关闭">
                    <span class="text-xs text-gray-400">个信息锚点 ×</span>
                    <input v-model.number="config.retrieval_config.sparse_quota_top_k" type="number" min="1" max="20"
                      class="w-16 px-2 py-1 text-xs border border-gray-300 rounded-lg" title="每个词保底拼入条数"
                      :disabled="!config.retrieval_config.sparse_quota_terms">
                    <span class="text-xs text-gray-400">条保底</span>
                  </div>
                </template>
              </ToggleCard>

              <!-- 图检索（G0 实验） -->
              <ToggleCard color="#059669" :enabled="config.retrieval_config.enable_graph_retrieve ?? false"
                title="图检索（实验）" desc="实体链接 + 受限 hop；图块经 must-recall 保送，默认关闭，不影响向量基线"
                @toggle="config.retrieval_config.enable_graph_retrieve = $event">
                <template #content>
                  <div class="flex flex-wrap items-center gap-3 mt-2">
                    <label class="text-xs font-medium text-gray-700 shrink-0">最大跳数</label>
                    <input v-model.number="config.retrieval_config.graph_max_hops" type="number" min="1" max="2"
                      class="w-16 px-2 py-1 text-xs border border-gray-300 rounded-lg">
                    <label class="text-xs font-medium text-gray-700 shrink-0">块数上限</label>
                    <input v-model.number="config.retrieval_config.graph_result_limit" type="number" min="1" max="100"
                      class="w-16 px-2 py-1 text-xs border border-gray-300 rounded-lg">
                    <label class="text-xs font-medium text-gray-700 shrink-0">存储</label>
                    <select v-model="config.retrieval_config.graph_store"
                      class="px-2 py-1 text-xs border border-gray-300 rounded-lg">
                      <option value="memory">memory</option>
                      <option value="neo4j">neo4j</option>
                    </select>
                  </div>
                </template>
              </ToggleCard>

              <!-- Rerank -->
              <ToggleCard color="#10b981" :enabled="enableRerank"
                title="Rerank 精排" desc="Cross-Encoder 重排序，截取条数与最终 Top-K 相同。保存后立即对所有会话生效。"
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
                    <span class="text-xs text-gray-500 ml-2">截取 = 最终 Top-K（{{ config.retrieval_config.top_k }}）</span>
                    <label class="text-xs font-semibold text-green-600 ml-2 shrink-0">阈值</label>
                    <input v-model.number="config.retrieval_config.rerank_threshold" type="range" min="0" max="1" step="0.01"
                      class="w-24 h-1.5 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-green-600"
                      :style="getRangeStyle(config.retrieval_config.rerank_threshold, 0, 1, '#10b981')">
                    <span class="text-xs font-bold text-green-600 w-8">{{ (config.retrieval_config.rerank_threshold ?? 0).toFixed(2) }}</span>
                    <p v-if="config.retrieval_config.enable_hybrid_search" class="w-full text-xs text-gray-400 mt-1">混合检索开启时精排只取 Top-K，忽略分数阈值；关闭混合后阈值立即生效</p>
                    <p v-else class="w-full text-xs text-gray-400 mt-1">精排阈值与向量相似度是不同量纲，互不约束</p>
                  </div>
                </template>
              </ToggleCard>
            </div>
          </div>

          <!-- ④ 父块注入 -->
          <div v-if="activeSection === 'parent'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#0ea5e9" title="④ 父块注入" effect="live" desc="Small-to-Big：父子切块集合专用，子块召回后可注入窗口或父块全文">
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
                  <span class="text-sm font-medium text-gray-700">注入父块内容</span>
                  <p class="text-xs text-gray-400 mt-0.5">关闭则直接使用子块，适合精准事实类问题</p>
                </div>
                <label class="relative inline-flex items-center cursor-pointer shrink-0">
                  <input v-model="config.retrieval_config.inject_parent_content" type="checkbox" class="sr-only peer">
                  <div class="w-9 h-5 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-sky-300 rounded-full peer peer-checked:bg-sky-500"></div>
                  <div class="absolute top-[2px] left-[2px] bg-white border border-gray-300 rounded-full h-4 w-4 transition-all peer-checked:translate-x-4 peer-checked:border-transparent shadow-sm"></div>
                </label>
              </div>
              <div v-if="config.retrieval_config.inject_parent_content" class="space-y-3 pl-1">
                <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <button
                    type="button"
                    class="text-left p-3 rounded-lg border transition-colors"
                    :class="config.retrieval_config.parent_inject_mode === 'window'
                      ? 'border-sky-400 bg-sky-50'
                      : 'border-gray-200 bg-white hover:border-sky-200'"
                    @click="config.retrieval_config.parent_inject_mode = 'window'"
                  >
                    <p class="text-sm font-medium text-gray-800">截取窗口注入</p>
                    <p class="text-xs text-gray-400 mt-0.5">以命中子块为中心向前后扩展，省 token</p>
                  </button>
                  <button
                    type="button"
                    class="text-left p-3 rounded-lg border transition-colors"
                    :class="config.retrieval_config.parent_inject_mode === 'full'
                      ? 'border-sky-400 bg-sky-50'
                      : 'border-gray-200 bg-white hover:border-sky-200'"
                    @click="config.retrieval_config.parent_inject_mode = 'full'"
                  >
                    <p class="text-sm font-medium text-gray-800">父块全文注入</p>
                    <p class="text-xs text-gray-400 mt-0.5">整章进入生成上下文，适合小说/长叙事</p>
                  </button>
                </div>
                <div v-if="config.retrieval_config.parent_inject_mode === 'window'" class="flex flex-wrap items-center gap-3">
                  <label class="text-xs font-medium text-gray-700 shrink-0">窗口大小 (tokens)</label>
                  <input v-model.number="config.retrieval_config.parent_window_tokens" type="number" min="100" max="4000" step="100"
                    class="w-24 px-2 py-1 text-xs border border-gray-300 rounded-lg">
                  <span class="text-xs text-gray-400">以子块命中位置为中心，前 1/3 后 2/3，典型值 400-800</span>
                </div>
                <div v-else class="flex flex-wrap items-center gap-3">
                  <label class="text-xs font-medium text-gray-700 shrink-0">父块上限 (tokens)</label>
                  <input v-model.number="config.retrieval_config.parent_max_tokens" type="number" min="512" max="32000" step="256"
                    class="w-24 px-2 py-1 text-xs border border-gray-300 rounded-lg">
                  <span class="text-xs text-gray-400">超出则从章首截断；一章 3000-5000 字用 8000 即可</span>
                </div>
              </div>
            </div>
          </div>

          <!-- ⑤ 短期记忆 -->
          <div v-if="activeSection === 'inject'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#8b5cf6" title="⑤ 短期记忆" effect="live" desc="把最近 k 轮原文放进生成 messages[]，溢出部分压进会话摘要。固定 token 预算，不做相关性 Top-N。">
              <template #action>
                <label class="relative inline-flex items-center cursor-pointer">
                  <input v-model="config.memory_config.stm_enabled" type="checkbox" class="sr-only peer">
                  <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-violet-300 rounded-full peer peer-checked:bg-violet-500"></div>
                  <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                </label>
              </template>
            </SectionHeader>
            <div class="mt-5 space-y-4" :class="{ 'opacity-40 pointer-events-none': !config.memory_config.stm_enabled }">
              <template v-if="config.memory_config.stm_enabled">
                <div class="grid grid-cols-1 md:grid-cols-2 gap-5 p-4 bg-violet-50/30 rounded-xl border border-violet-100">
                  <div class="flex flex-col gap-1.5">
                    <label class="text-xs font-semibold text-violet-700 uppercase">最近保留轮数</label>
                    <div class="flex items-center gap-2">
                      <input v-model.number="config.memory_config.stm_tail_turns" type="number" min="0" max="8"
                        class="w-20 px-2 py-1.5 border border-violet-200 rounded-lg focus:ring-2 focus:ring-violet-400 text-sm">
                      <span class="text-xs text-gray-400">轮</span>
                    </div>
                    <p class="text-xs text-gray-400">按时间序保留最近 k 轮原文；超出部分由⑦摘要压缩。0 表示不留尾巴。</p>
                  </div>
                  <div class="flex flex-col gap-1.5">
                    <label class="text-xs font-semibold text-violet-700 uppercase">记忆 token 预算</label>
                    <div class="flex items-center gap-2">
                      <input v-model.number="config.memory_config.memory_token_budget" type="number" min="500" max="8000" step="100"
                        class="w-28 px-2 py-1.5 border border-violet-200 rounded-lg focus:ring-2 focus:ring-violet-400 text-sm">
                      <span class="text-xs text-gray-400">tokens</span>
                    </div>
                    <p class="text-xs text-gray-400">摘要 + 尾巴 + 画像 + 长期事实的合计上限，超预算先丢长期事实再裁旧助手回复。</p>
                  </div>
                </div>
              </template>
              <p v-else class="text-sm text-gray-400">开启后，生成模型能看到最近几轮对话原文，多轮追问才能接上上下文。长期记忆⑧可单独开启。</p>
            </div>
          </div>

          <!-- ⑥ 应答 LLM -->
          <div v-if="activeSection === 'answer'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#f97316" title="⑥ 应答 LLM" effect="live" desc="检索完成后生成最终回答的 LLM，支持多 Preset 以便对话时切换模型" :required="true">
              <template #action>
                <button type="button" @click="addPreset"
                  class="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-medium bg-orange-50 text-orange-700 hover:bg-orange-100 border border-orange-200 transition-colors">
                  <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M12 4v16m8-8H4"/></svg>
                  添加模型
                </button>
              </template>
            </SectionHeader>
            <div class="mt-5 space-y-4">
              <div v-if="visiblePresets.length === 0" class="p-4 bg-gray-50 rounded-lg border border-dashed border-gray-300 text-center text-sm text-gray-500">
                <span class="text-red-400">*</span> 点击「添加模型」配置至少一个应答 LLM
              </div>
              <div class="grid grid-cols-1 lg:grid-cols-2 gap-3">
                <div v-for="(preset, idx) in visiblePresets" :key="preset.id"
                  class="flex items-center gap-3 p-3 rounded-lg border border-gray-200 bg-white hover:border-orange-300 hover:shadow-sm transition-all"
                  :class="{ 'border-orange-200 bg-orange-50/30': preset.is_default }">
                  <div class="w-1.5 h-8 rounded-full shrink-0" :style="{ backgroundColor: presetAccentColor(idx) }"></div>
                  <div class="flex-1 min-w-0 cursor-pointer" @click="editPresetById(preset.id)">
                    <div class="flex items-center gap-2 mb-0.5">
                      <span class="text-sm font-bold text-gray-800 truncate">
                        {{ preset.label || availableLLMs.find(l => l.id === preset.llm_config_id)?.model_display_name || availableLLMs.find(l => l.id === preset.llm_config_id)?.model_name || '未配置模型' }}
                      </span>
                      <span v-if="preset.is_default" class="px-1.5 py-0.5 rounded text-xs font-bold bg-orange-100 text-orange-700">默认</span>
                    </div>
                    <div class="text-xs text-gray-500 truncate">
                      {{ availableLLMs.find(l => l.id === preset.llm_config_id) ? llmLabel(availableLLMs.find(l => l.id === preset.llm_config_id)!) : '请选择模型...' }}
                    </div>
                  </div>
                  <div class="flex items-center gap-1 shrink-0">
                    <button type="button" @click="editPresetById(preset.id)" class="p-1.5 rounded text-gray-400 hover:text-blue-600 hover:bg-blue-50 transition-colors" title="编辑配置">
                      <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"/></svg>
                    </button>
                    <button v-if="!preset.is_default" type="button" @click="setDefaultPresetById(preset.id)" class="p-1.5 rounded text-gray-400 hover:text-orange-600 hover:bg-orange-50 transition-colors" title="设为默认">
                      <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/></svg>
                    </button>
                    <button v-if="visiblePresets.length > 1" type="button" @click="removePresetById(preset.id)" class="p-1.5 rounded text-gray-400 hover:text-red-500 hover:bg-red-50 transition-colors" title="删除模型">
                      <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-4v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/></svg>
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- ⑫ 会话后处理 -->
          <div v-if="activeSection === 'postproc'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#0d9488" title="⑦ 会话后处理" effect="live" desc="把超过尾巴的旧轮次压进短期记忆槽。用于侧边栏标题，或生成供后续轮次参考的摘要。" />
            <div class="mt-5 space-y-4">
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

          <!-- ⑧ 长期记忆（跨会话） -->
          <div v-if="activeSection === 'longterm'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#db2777" title="⑧ 长期记忆（跨会话）" effect="live" desc="基于 mem0 跨会话抽取并检索用户记忆。默认累计 N 轮后异步写入，且只抽用户原话；后续会话注入相关记忆与画像。模型与向量库留空时沿用问答配置。">
              <template #action>
                <label class="relative inline-flex items-center cursor-pointer">
                  <input v-model="config.memory_config.long_term.enabled" type="checkbox" class="sr-only peer">
                  <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-pink-300 rounded-full peer peer-checked:bg-pink-600"></div>
                  <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                </label>
              </template>
            </SectionHeader>
            <div class="mt-5 space-y-5" :class="{ 'opacity-40 pointer-events-none': !config.memory_config.long_term.enabled }">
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
                  <p class="text-xs text-gray-400">mem0 抽取与更新记忆使用的模型</p>
                </div>
                <div class="flex flex-col gap-1.5">
                  <label class="text-xs font-medium text-gray-600">嵌入模型</label>
                  <select v-model.number="config.memory_config.long_term.embedding_config_id"
                    class="w-full px-2 py-1.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-pink-400 text-sm"
                    :disabled="loadingEmbeddings">
                    <option v-if="loadingEmbeddings" :value="undefined">加载中...</option>
                    <option v-for="m in enabledEmbeddings" :key="m.id" :value="m.id">{{ embeddingLabel(m) }}</option>
                  </select>
                  <p class="text-xs text-gray-400">记忆向量化使用的嵌入模型</p>
                </div>
                <div class="flex flex-col gap-1.5">
                  <label class="text-xs font-medium text-gray-600">向量数据库</label>
                  <div class="w-full px-3 py-1.5 bg-gray-50 border border-gray-200 rounded-lg text-sm text-gray-600 flex items-center gap-1.5">
                    <span class="inline-block w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse"></span>
                    <span class="font-medium text-gray-700">内置 PostgreSQL (pgvector)</span>
                  </div>
                  <p class="text-xs text-gray-400">系统自动托管长期记忆，无需手动配置外部向量数据库</p>
                </div>
              </div>

              <!-- 检索参数 -->
              <div class="grid grid-cols-1 md:grid-cols-3 gap-4 p-4 bg-pink-50/40 rounded-xl border border-pink-100">
                <div class="flex flex-col gap-1.5">
                  <label class="text-xs font-medium text-gray-600">写入频率（每 N 轮）</label>
                  <input v-model.number="config.memory_config.long_term.flush_every_n_turns" type="number" min="1" max="50"
                    class="w-24 px-2 py-1.5 border border-pink-200 rounded-lg focus:ring-2 focus:ring-pink-400 text-sm">
                  <p class="text-xs text-gray-400">累计多少轮对话后才调用 mem0 抽取（默认 5）</p>
                </div>
                <div class="flex flex-col gap-1.5">
                  <label class="text-xs font-medium text-gray-600">记忆召回 Top-K</label>
                  <input v-model.number="config.memory_config.long_term.retrieval_top_k" type="number" min="0" max="50"
                    class="w-24 px-2 py-1.5 border border-pink-200 rounded-lg focus:ring-2 focus:ring-pink-400 text-sm">
                  <p class="text-xs text-gray-400">每轮检索注入的长期记忆条数（0 = 不检索）</p>
                </div>
                <div class="flex flex-col gap-1.5">
                  <div class="flex items-center justify-between">
                    <label class="text-xs font-medium text-gray-600">记忆相关性阈值</label>
                    <span class="text-xs font-bold text-pink-600">{{ (config.memory_config.long_term.retrieval_threshold ?? 0).toFixed(2) }}</span>
                  </div>
                  <input v-model.number="config.memory_config.long_term.retrieval_threshold" type="range" min="0" max="1" step="0.05"
                    class="h-2 rounded-lg appearance-none cursor-pointer accent-pink-600"
                    :style="getRangeStyle(config.memory_config.long_term.retrieval_threshold, 0, 1, '#db2777')">
                  <p class="text-xs text-gray-400">低于此相似度的记忆不注入</p>
                </div>
              </div>

              <!-- 集合隔离 -->
              <label class="flex items-center gap-2.5 p-3 rounded-lg border border-gray-200 bg-white cursor-pointer">
                <input v-model="config.memory_config.long_term.collection_isolation" type="checkbox"
                  class="w-4 h-4 rounded border-gray-300 text-pink-600 focus:ring-pink-500">
                <span>
                  <span class="text-sm font-medium text-gray-700">按知识库隔离记忆</span>
                  <span class="block text-xs text-gray-400 mt-0.5">开启后不同知识库的长期记忆互不可见</span>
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
            <SectionHeader color="#8b5cf6" title="提示词优化" effect="live" desc="提示词模版页「一键优化」调用的模型。建议选高质量创作型模型；未配置时降级使用应答模型。" :required="true" />
            <div class="mt-5 space-y-4">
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
            :llm-list="enabledLLMs" :template-list="availableTemplates"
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
        <button @click="isPresetDrawerOpen = false" class="btn btn-primary">完成</button>
      </template>
    </Drawer>
  </div>
</template>

<script setup lang="ts">
import { getLLMConfigs, type LLMConfig } from '@/services/ai-config/llmConfigApi'
import { getEmbeddingModels, type EmbeddingModel } from '@/services/ai-config/embeddingModelApi'
import { getVectorDatabases, type VectorDatabase } from '@/services/ai-config/vectorDatabaseApi'
import { getPromptTemplates, type PromptTemplate } from '@/services/ai-config/promptTemplateApi'
import { getQAConfigDefaults, updateQAConfigDefaults } from '@/services/qa-config/chatConfigApi'
import { listCollections, type CollectionInfo } from '@/services/pipeline/collectionApi'
import PageHead from '@/components/ui/PageHead.vue'
import Drawer from '@/components/ui/Drawer.vue'
import Switch from '@/components/ui/Switch.vue'
import LLMSceneSelector from '@/components/llm/LLMSceneSelector.vue'
import { getProviderExample } from '@/constants/providerExamples'
import { useToast } from '@/composables/useToast'
import { computed, defineComponent, h, nextTick, onMounted, ref, watch, type Ref } from 'vue'
import { useRoute } from 'vue-router'
import { createLogger } from '@/utils/logger'

const logger = createLogger('ChatConfig')

const { success: toastSuccess, error: toastError } = useToast()

// ── 内联子组件 ────────────────────────────────────────────────────────────────

const SectionHeader = defineComponent({
  props: {
    color: String,
    title: String,
    desc: String,
    required: Boolean,
    effect: {
      type: String,
      default: 'live',
    },
  },
  setup(props, { slots }) {
    const isSession = () => props.effect === 'session'
    return () => h('div', { class: 'flex items-start justify-between gap-3' }, [
      h('div', { class: 'flex items-start gap-3' }, [
        h('div', { class: 'w-1 self-stretch min-h-10 rounded-full shrink-0 mt-0.5', style: { background: props.color } }),
        h('div', { class: 'min-w-0' }, [
          h('div', { class: 'flex items-center gap-2 flex-wrap' }, [
            h('h3', { class: 'text-base font-bold text-gray-800' }, props.title),
            props.required ? h('span', {
              class: 'text-xs font-semibold px-2 py-0.5 rounded-full bg-red-50 text-red-600 border border-red-200'
            }, ['* 必须']) : null,
            h('span', {
              class: isSession()
                ? 'text-[11px] font-medium px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200'
                : 'text-[11px] font-medium px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200'
            }, [isSession() ? '仅新会话生效' : '保存后立即生效']),
          ]),
          h('p', { class: 'text-xs text-gray-500 mt-0.5 leading-5' }, props.desc),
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
        h(Switch, {
          modelValue: props.enabled,
          'onUpdate:modelValue': (v: boolean) => emit('toggle', v),
        }),
      ]),
      props.enabled && (slots.content || slots.default)
        ? h('div', { class: 'mt-2 pt-2 border-t border-gray-100/80' }, (slots.content || slots.default)!())
        : null,
    ])
  }
})

// ── 导航 sections 定义 ─────────────────────────────────────────────────────────
const sections = [
  { key: 'intent',     label: '① 意图识别',    color: '#f59e0b', desc: 'classify_intent',                   required: true  },
  { key: 'rewrite',    label: '② 规划检索',    color: '#14b8a6', desc: 'rewrite_query',                     required: true  },
  { key: 'retrieve',   label: '③ 知识检索',    color: '#06b6d4', desc: 'N/K/Rerank，保存后立即生效',                          required: true  },
  { key: 'parent',     label: '④ 父块注入',    color: '#0ea5e9', desc: 'inject_parent',                     required: false },
  { key: 'inject',     label: '⑤ 短期记忆',    color: '#8b5cf6', desc: 'complete（最近 k 轮 STM）',  required: false },
  { key: 'answer',     label: '⑥ 应答 LLM',   color: '#f97316', desc: 'complete → LLM 回答生成',           required: true  },
  { key: 'postproc',   label: '⑦ 会话后处理',  color: '#0d9488', desc: '溢出旧轮次压进摘要槽',            required: false },
  { key: 'longterm',   label: '⑧ 长期记忆',    color: '#db2777', desc: 'mem0 跨会话记忆 / 用户画像',       required: false },
  { key: 'prompt-opt', label: '提示词优化',    color: '#64748b', desc: '「一键优化」调用的模型，非管线节点', required: true  },
]

const sectionByKey = (key: string) => sections.find(s => s.key === key)!

// ── 导航分组定义 ─────────────────────────────────────────────────────────────
const navigationGroups = [
  {
    key: 'pre-query',
    label: '前置处理',
    desc: '意图识别、规划检索',
    items: [sectionByKey('intent'), sectionByKey('rewrite')],
  },
  {
    key: 'retrieval',
    label: '检索核心',
    desc: '稠密/稀疏双路、RRF、Rerank',
    items: [sectionByKey('retrieve')],
  },
  {
    key: 'context',
    label: '上下文处理',
    desc: '短期记忆、父块注入',
    items: [sectionByKey('inject'), sectionByKey('parent')],
  },
  {
    key: 'answer',
    label: '应答生成',
    desc: 'LLM 应答模型配置',
    items: [sectionByKey('answer')],
  },
  {
    key: 'post-process',
    label: '后置处理',
    desc: '摘要溢出、长期记忆',
    items: [sectionByKey('longterm'), sectionByKey('postproc')],
  },
  {
    key: 'tool',
    label: '工具配置',
    desc: '提示词优化等独立工具',
    items: [sectionByKey('prompt-opt')],
  },
]

const activeGroup = ref('pre-query')
const activeSection = ref('intent')
const kbBarHighlight = ref(false)
let kbHighlightTimer: ReturnType<typeof setTimeout> | null = null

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
  if (!group || group.items.length === 0) return
  if (group.items.some(s => s.key === activeSection.value)) return
  activeSection.value = group.items[0].key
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
    case 'parent':     return config.value.retrieval_config?.enable_parent_context ?? false
    case 'inject':     return config.value.memory_config?.stm_enabled ?? config.value.memory_config?.inject_enabled ?? false
    case 'postproc':   return config.value.memory_config?.summary_scene?.enabled ?? false
    case 'longterm':   return config.value.memory_config?.long_term?.enabled ?? false
    default: return false
  }
}

// ── 配置数据 ────────────────────────────────────────────────────────────────
const MEMORY_DEFAULTS = {
  stm_enabled: false,
  stm_tail_turns: 3,
  memory_token_budget: 2000,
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
  flush_every_n_turns: 5,
}

const RETRIEVAL_DEFAULTS = {
  retrieve_n: 100,
  top_k: 10,
  similarity_threshold: 0.35,
  enable_rerank: false,
  rerank_model_id: undefined as number | undefined,
  rerank_top_n: 10, // 兼容字段，与 top_k 对齐
  rerank_threshold: 0.5,
  enable_hybrid_search: false,
  hybrid_fallback_strategy: 'dense_only',
  enable_graph_retrieve: false,
  graph_max_hops: 2,
  graph_result_limit: 20,
  graph_store: 'memory' as 'memory' | 'neo4j',
  sparse_quota_terms: 2,
  sparse_quota_top_k: 3,
  enable_parent_context: false,
  inject_parent_content: true,
  parent_inject_mode: 'window' as 'window' | 'full',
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
  rewrite_scene: { enabled: true, llm_config_id: undefined as number | undefined, llm_parameters: {} as Record<string, any>, prompt_template_id: undefined as number | undefined, prompt_template_mode: 'system' } as any,
  retrieval_config: {
    ...RETRIEVAL_DEFAULTS,
  },
  memory_config: { ...MEMORY_DEFAULTS, summary_scene: undefined as any, long_term: { ...LONG_TERM_DEFAULTS } },
  knowledge_base: {
    provider: '',
    vector_db_name: '',
    collection_name: '',
    embedding_config_id: undefined as number | undefined,
    dimension: undefined as number | undefined,
  },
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
const visiblePresets = computed(() => presets.value.filter(p => p.llm_is_enabled !== false))
const isPresetDrawerOpen = ref(false)
const currentEditingPresetIdx = ref<number | null>(null)

const presetIndexById = (id: string) => presets.value.findIndex(p => p.id === id)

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
  const base = `${provider} · ${m.model_name}`
  return m.is_enabled ? base : `${base}（已禁用）`
}

const vectorDbLabel = (db: VectorDatabase) => {
  const provider = db.provider_display_name || db.provider
  const base = `${provider} · ${db.vector_db_name}`
  return db.enable ? base : `${base}（已禁用）`
}

const route = useRoute()
const kbCollections = ref<CollectionInfo[]>([])
const loadingKbCollections = ref(false)

const emptyKnowledgeBase = () => ({
  provider: '',
  vector_db_name: '',
  collection_name: '',
  embedding_config_id: undefined as number | undefined,
  dimension: undefined as number | undefined,
})

const knowledgeBaseReady = computed(() => {
  const kb = config.value.knowledge_base || {}
  return !!(kb.provider && kb.vector_db_name && kb.collection_name && kb.embedding_config_id && kb.dimension)
})

const kbSelectKey = computed(() => {
  const kb = config.value.knowledge_base || {}
  if (!kb.provider || !kb.vector_db_name) return ''
  return `${kb.provider}::${kb.vector_db_name}`
})

const kbCompatibleEmbeddings = computed(() => {
  const dimension = config.value.knowledge_base?.dimension
  const enabled = enabledEmbeddings.value
  if (!dimension) return enabled
  const matched = enabled.filter(m => Array.isArray(m.dimensions) && m.dimensions.includes(dimension))
  return matched.length > 0 ? matched : enabled
})

const handleKbVectorDbChange = (value: string) => {
  if (!config.value.knowledge_base) config.value.knowledge_base = emptyKnowledgeBase()
  if (!value) {
    config.value.knowledge_base = emptyKnowledgeBase()
    kbCollections.value = []
    return
  }
  const [provider, vectorDbName] = value.split('::')
  config.value.knowledge_base.provider = provider
  config.value.knowledge_base.vector_db_name = vectorDbName
  config.value.knowledge_base.collection_name = ''
  config.value.knowledge_base.embedding_config_id = undefined
  config.value.knowledge_base.dimension = undefined
  void loadKbCollections()
}

const handleKbCollectionChange = () => {
  const kb = config.value.knowledge_base
  if (!kb) return
  const col = kbCollections.value.find(item => item.name === kb.collection_name)
  kb.dimension = col?.dimension
  const current = enabledEmbeddings.value.find(m => m.id === kb.embedding_config_id)
  if (kb.dimension && current && !(current.dimensions || []).includes(kb.dimension)) {
    kb.embedding_config_id = undefined
  }
}

const loadKbCollections = async () => {
  const kb = config.value.knowledge_base
  if (!kb?.provider || !kb?.vector_db_name) {
    kbCollections.value = []
    return
  }
  loadingKbCollections.value = true
  try {
    const res = await listCollections(kb.provider, kb.vector_db_name, 1, 100)
    kbCollections.value = res.success && res.data ? (res.data.items || []) : []
  } catch {
    kbCollections.value = []
  } finally {
    loadingKbCollections.value = false
  }
}

const focusKnowledgeSpace = () => {
  kbBarHighlight.value = true
  if (kbHighlightTimer) clearTimeout(kbHighlightTimer)
  kbHighlightTimer = setTimeout(() => {
    kbBarHighlight.value = false
    kbHighlightTimer = null
  }, 2400)
  void nextTick(() => {
    document.getElementById('kb-binding')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  })
}

const applyRouteSection = () => {
  const section = typeof route.query.section === 'string' ? route.query.section : ''
  if (!section) return
  if (section === 'kb') {
    focusKnowledgeSpace()
    return
  }
  if (sections.some(item => item.key === section)) {
    activeSection.value = section
  }
}

const buildKnowledgeBasePayload = () => {
  const kb = config.value.knowledge_base || {}
  const complete = !!(kb.provider && kb.vector_db_name && kb.collection_name && kb.embedding_config_id && kb.dimension)
  const empty = !kb.provider && !kb.vector_db_name && !kb.collection_name && !kb.embedding_config_id && !kb.dimension
  if (empty) return null
  if (!complete) return undefined
  return {
    provider: kb.provider,
    vector_db_name: kb.vector_db_name,
    collection_name: kb.collection_name,
    embedding_config_id: kb.embedding_config_id,
    dimension: kb.dimension,
  }
}


const addPreset = () => {
  if (!config.value.answer_llm_config.presets) config.value.answer_llm_config.presets = []
  const existing = config.value.answer_llm_config.presets as any[]
  const p: any = {
    id: `preset-${Date.now()}`,
    llm_config_id: undefined,
    llm_parameters: {},
    prompt_template_id: undefined,
    thinking: { supported: false },
    is_default: existing.filter(item => item.llm_is_enabled !== false).length === 0,
  }
  if (existing.length > 0) {
    p.label = `模型 ${existing.length + 1}`
  }
  existing.push(p)
  editPresetById(p.id)
}

const editPresetById = (id: string) => {
  const idx = presetIndexById(id)
  if (idx < 0) return
  currentEditingPresetIdx.value = idx
  isPresetDrawerOpen.value = true
}

const removePresetById = (id: string) => {
  const ps = config.value.answer_llm_config.presets as any[]
  const idx = presetIndexById(id)
  if (idx < 0) return
  const wasDefault = ps[idx]?.is_default
  ps.splice(idx, 1)
  if (wasDefault && ps.length > 0) {
    const next = ps.find(item => item.llm_is_enabled !== false) ?? ps[0]
    ps.forEach(item => { item.is_default = item.id === next.id })
  }
  if (currentEditingPresetIdx.value === idx) {
    isPresetDrawerOpen.value = false
    currentEditingPresetIdx.value = null
  } else if (currentEditingPresetIdx.value !== null && currentEditingPresetIdx.value > idx) {
    currentEditingPresetIdx.value--
  }
}

const setDefaultPresetById = (id: string) => {
  const ps = config.value.answer_llm_config.presets as any[]
  ps.forEach(item => { item.is_default = item.id === id })
}

const onPresetLLMChange = (idx: number) => {
  const ps = config.value.answer_llm_config.presets as any[]
  const preset = ps[idx]
  if (!preset) return
  const llm = availableLLMs.value.find(l => l.id === preset.llm_config_id)
  if (!preset.thinking) preset.thinking = { supported: false }
  preset.thinking.supported = llm?.supports_reasoning ?? false
  preset.llm_is_enabled = llm?.is_enabled ?? true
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

// 解析错误
const answerLlmParseError = ref(false)
const intentLlmParseError = ref(false)
const summarySceneLlmParseError = ref(false)
const rewriteSceneLlmParseError = ref(false)
const promptOptimizeLlmParseError = ref(false)
const anyLlmParseError = computed(() =>
  answerLlmParseError.value || intentLlmParseError.value || summarySceneLlmParseError.value ||
  rewriteSceneLlmParseError.value || promptOptimizeLlmParseError.value ||
  Object.values(presetParseErrors.value).some(Boolean)
)

// ── Toggle 处理 ────────────────────────────────────────────────────────────
const toggleSummaryScene = (enabled: boolean) => {
  if (!config.value.memory_config.summary_scene) {
    config.value.memory_config.summary_scene = { enabled: false, llm_config_id: undefined, llm_parameters: {}, prompt_template_id: undefined, summary_max_tokens: 512, summary_update: 'on_overflow' }
  }
  config.value.memory_config.summary_scene.enabled = enabled
}

const ensureRewriteScene = () => {
  if (!config.value.rewrite_scene) {
    config.value.rewrite_scene = { enabled: true, llm_config_id: undefined, llm_parameters: {}, prompt_template_id: undefined, prompt_template_mode: 'system' }
  }
  config.value.rewrite_scene.enabled = true
}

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

// ── Payload 构建 ────────────────────────────────────────────────────────────
const buildRewriteScenePayload = () => {
  ensureRewriteScene()
  const scene = config.value.rewrite_scene
  return { ...scene, enabled: true, llm_parameters: { ...rewriteSceneLlmParameters.value } }
}

const buildSummaryScenePayload = () => {
  const scene = config.value.memory_config.summary_scene
  if (!scene) return undefined
  return { ...scene, enabled: !!scene.enabled, llm_parameters: { ...summarySceneLlmParameters.value } }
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

const buildRetrievalConfigPayload = () => ({
  ...config.value.retrieval_config,
  enable_rerank: Boolean(config.value.retrieval_config.enable_rerank && config.value.retrieval_config.rerank_model_id),
  adaptive_routing: adaptiveRoutingEnabled.value ? { enabled: true } : null,
  web_search_fallback: buildWebSearchFallbackPayload(),
})

const buildAnswerLLMConfigPayload = () => {
  const ps = config.value.answer_llm_config.presets as any[]
  if (ps && ps.length > 0) {
    return {
      prompt_template_mode: 'system',
      presets: ps.map(({ llm_is_enabled: _llmIsEnabled, ...p }) => ({ ...p })),
    }
  }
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
    const { getRerankModels } = await import('@/services/ai-config/rerankModelApi')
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
    const { fetchWebSearchConfigs } = await import('@/services/ai-config/webSearchConfigApi')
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
            llm_is_enabled: p.llm_is_enabled,
          }
        })
      } else if (answer.llm_config_id) {
        const llm = availableLLMs.value.find((l: any) => l.id === answer.llm_config_id)
        loadedPresets = [{ id: 'preset-default', llm_config_id: answer.llm_config_id, llm_parameters: normalizeLlmParametersShape(answer.llm_parameters || {}), prompt_template_id: answer.prompt_template_id ?? undefined, thinking: { supported: llm?.supports_reasoning ?? false }, is_default: true }]
      }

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
        rewrite_scene: {
          enabled: true,
          llm_config_id: rwScene?.llm_config_id,
          llm_parameters: rwScene?.llm_parameters || {},
          prompt_template_id: rwScene?.prompt_template_id,
          prompt_template_mode: rwScene?.prompt_template_mode || 'system',
        },
        retrieval_config: {
          retrieve_n: retrieval.retrieve_n ?? RETRIEVAL_DEFAULTS.retrieve_n,
          top_k: retrieval.top_k ?? RETRIEVAL_DEFAULTS.top_k,
          similarity_threshold: retrieval.similarity_threshold ?? RETRIEVAL_DEFAULTS.similarity_threshold,
          enable_rerank: retrieval.enable_rerank ?? RETRIEVAL_DEFAULTS.enable_rerank,
          rerank_model_id: retrieval.rerank_model_id ?? undefined,
          rerank_top_n: retrieval.top_k ?? RETRIEVAL_DEFAULTS.top_k,
          rerank_threshold: retrieval.rerank_threshold ?? RETRIEVAL_DEFAULTS.rerank_threshold,
          enable_hybrid_search: retrieval.enable_hybrid_search ?? retrieval.enable_bm25 ?? RETRIEVAL_DEFAULTS.enable_hybrid_search,
          hybrid_fallback_strategy: retrieval.hybrid_fallback_strategy ?? RETRIEVAL_DEFAULTS.hybrid_fallback_strategy,
          sparse_quota_terms: retrieval.sparse_quota_terms ?? RETRIEVAL_DEFAULTS.sparse_quota_terms,
          sparse_quota_top_k: retrieval.sparse_quota_top_k ?? RETRIEVAL_DEFAULTS.sparse_quota_top_k,
          enable_parent_context: retrieval.enable_parent_context ?? RETRIEVAL_DEFAULTS.enable_parent_context,
          inject_parent_content: retrieval.inject_parent_content ?? RETRIEVAL_DEFAULTS.inject_parent_content,
          parent_inject_mode: retrieval.parent_inject_mode ?? RETRIEVAL_DEFAULTS.parent_inject_mode,
          parent_window_tokens: retrieval.parent_window_tokens ?? RETRIEVAL_DEFAULTS.parent_window_tokens,
          parent_max_tokens: retrieval.parent_max_tokens ?? RETRIEVAL_DEFAULTS.parent_max_tokens,
        },
        memory_config: (() => {
          // 迁移：旧 enabled=true 对应 rewrite_context_enabled=true AND inject_enabled=true
          const legacyEnabled = memory.enabled ?? false
          const rewriteCtxEnabled = memory.rewrite_context_enabled ?? legacyEnabled
          const injectEnabled = memory.inject_enabled ?? legacyEnabled
          const stmEnabled = memory.stm_enabled ?? injectEnabled
          const stmTail = memory.stm_tail_turns ?? memory.related_top_n ?? MEMORY_DEFAULTS.stm_tail_turns
          return {
            stm_enabled: stmEnabled,
            stm_tail_turns: stmTail,
            memory_token_budget: memory.memory_token_budget ?? MEMORY_DEFAULTS.memory_token_budget,
            rewrite_context_enabled: rewriteCtxEnabled,
            inject_enabled: stmEnabled,
            related_top_n: stmTail,
            relevance_min_score: memory.relevance_min_score ?? MEMORY_DEFAULTS.relevance_min_score,
            dedup_threshold: memory.dedup_threshold ?? MEMORY_DEFAULTS.dedup_threshold,
            scan_limit_turns: memory.scan_limit_turns ?? MEMORY_DEFAULTS.scan_limit_turns,
            denoise_enabled: memory.denoise_enabled ?? MEMORY_DEFAULTS.denoise_enabled,
            coreference_detection_enabled: memory.coreference_detection_enabled ?? MEMORY_DEFAULTS.coreference_detection_enabled,
            rewrite_context_min_score: memory.rewrite_context_min_score ?? MEMORY_DEFAULTS.rewrite_context_min_score,
            summary_scene: memory.summary_scene ?? undefined,
            long_term: { ...LONG_TERM_DEFAULTS, ...(memory.long_term ?? {}) },
          }
        })(),
        knowledge_base: data.knowledge_base
          ? {
              provider: data.knowledge_base.provider || '',
              vector_db_name: data.knowledge_base.vector_db_name || '',
              collection_name: data.knowledge_base.collection_name || '',
              embedding_config_id: data.knowledge_base.embedding_config_id,
              dimension: data.knowledge_base.dimension,
            }
          : emptyKnowledgeBase(),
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

      const adaptiveData = retrieval.adaptive_routing
      ;(config.value.retrieval_config as any).adaptive_routing = adaptiveData
        ? { enabled: adaptiveData.enabled ?? false }
        : undefined

      const webSearchFallbackData = retrieval.web_search_fallback
      ;(config.value.retrieval_config as any).web_search_fallback = webSearchFallbackData
        ? { enabled: webSearchFallbackData.enabled ?? false, web_search_config_id: webSearchFallbackData.web_search_config_id ?? null, max_results: webSearchFallbackData.max_results ?? 5 }
        : undefined

      originalConfig.value = JSON.parse(JSON.stringify(buildCurrentSnapshot()))
    } else {
      config.value = createEmptyConfig()
      enableRerank.value = false
      llmParameters.value = {}
      intentLlmParameters.value = {}
      summarySceneLlmParameters.value = {}
      rewriteSceneLlmParameters.value = {}
      originalConfig.value = JSON.parse(JSON.stringify(buildCurrentSnapshot()))
    }
  } catch (err) {
    logger.error('加载配置失败:', err)
    error.value = '加载配置失败，请稍后重试'
  } finally {
    initialLoading.value = false
    setTimeout(() => { isLoadingConfig.value = false }, 100)
  }
  void loadKbCollections()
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
  if (rc.top_k > rc.retrieve_n) errors.push('知识检索：最终 Top-K 不得超过召回窗口 N')
  if (rc.enable_rerank && !rc.rerank_model_id) errors.push('知识检索：开启 Rerank 时需选择精排模型')
  // 精排截取 = top_k，不再校验独立 rerank_top_n
  rc.rerank_top_n = rc.top_k

  if (!config.value.rewrite_scene?.llm_config_id) {
    errors.push('规划检索：必须选择规划模型')
  }
  if (!knowledgeBaseReady.value) {
    errors.push('默认知识库：必须绑定向量库、集合和嵌入模型')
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
    }
    const knowledgeBase = buildKnowledgeBasePayload()
    if (knowledgeBase !== undefined) {
      payload.knowledge_base = knowledgeBase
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
watch(() => config.value.memory_config.stm_enabled, (enabled) => {
  if (isLoadingConfig.value) return
  const mc = config.value.memory_config
  mc.inject_enabled = !!enabled
  if (enabled) {
    if (mc.stm_tail_turns == null) mc.stm_tail_turns = MEMORY_DEFAULTS.stm_tail_turns
    if (mc.memory_token_budget == null) mc.memory_token_budget = MEMORY_DEFAULTS.memory_token_budget
    mc.related_top_n = mc.stm_tail_turns
  } else {
    mc.rewrite_context_enabled = false
  }
})

onMounted(async () => {
  await loadLLMs()
  await Promise.all([loadTemplates(), loadRerankModels(), loadEmbeddings(), loadVectorDbs(), loadCurrentConfig(), loadWebSearchConfigs()])
  applyRouteSection()
})

watch(() => route.query.section, () => applyRouteSection())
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
  font-size: var(--text-sm);
}

.step-tab-text {
  position: relative;
  z-index: 2;
  font-weight: 700;
  font-size: var(--text-md);
  line-height: 1.2;
  text-align: center;
  width: 100%;
}

.step-tab-desc {
  position: relative;
  z-index: 2;
  font-size: var(--text-xs);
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

.kb-space-highlight {
  box-shadow: inset 0 0 0 2px #0f766e;
}
</style>

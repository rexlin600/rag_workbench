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
            <!-- 同租户多集合问答：附加集合并行召回 + RRF 融合 + 引用透传来源 -->
            <details class="relative shrink-0" v-if="config.knowledge_base.collection_name">
              <summary class="cursor-pointer list-none px-2.5 py-1 border rounded-lg text-sm bg-white transition-colors"
                :class="(config.knowledge_base.collection_names || []).length
                  ? 'border-teal-500 text-teal-700 bg-teal-50'
                  : 'border-teal-200 text-gray-600 hover:border-teal-400'">
                附加集合{{ (config.knowledge_base.collection_names || []).length ? `（${(config.knowledge_base.collection_names || []).length}）` : '' }}
              </summary>
              <div class="absolute z-30 mt-1 right-0 w-72 max-h-60 overflow-auto bg-white border border-gray-200 rounded-lg shadow-xl p-2.5 space-y-1">
                <p class="text-xs text-gray-400 px-1 pb-1 border-b border-gray-100">
                  并行召回所选集合并与主集合 RRF 融合（仅列同维度集合，图索引集合不参与）
                </p>
                <label v-for="col in extraCollectionOptions" :key="col.name"
                  class="flex items-center gap-2 px-1.5 py-1 rounded hover:bg-teal-50 cursor-pointer text-sm">
                  <input type="checkbox" :value="col.name"
                    :checked="(config.knowledge_base.collection_names || []).includes(col.name)"
                    @change="toggleExtraCollection(col.name, ($event.target as HTMLInputElement).checked)">
                  <span class="truncate" :title="col.name">{{ col.name }}{{ col.dimension ? `（${col.dimension}D）` : '' }}</span>
                </label>
                <p v-if="!extraCollectionOptions.length" class="text-xs text-gray-400 px-1 py-2">
                  同向量库下暂无其他同维度集合可选
                </p>
              </div>
            </details>
          </div>
        </div>
      </div>

      <!-- 顶部分组Tab栏 -->
      <div class="shrink-0 border-b border-gray-200 bg-white px-6 py-4">
        <div class="flex items-center flex-wrap gap-1">
          <button
            v-for="group in navigationGroups"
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
                :expected-template-type="12"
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
                <div class="mt-2 space-y-3">
                  <div class="flex items-center gap-3">
                    <label class="text-xs font-medium text-gray-700 shrink-0">直接生成模板</label>
                    <select v-model.number="directGenerationPromptTemplateId"
                      class="flex-1 px-2 py-1.5 text-sm border border-gray-300 rounded-lg">
                      <option :value="undefined">请选择 16-直接生成模板</option>
                      <option v-for="tpl in availableTemplates.filter(t => t.template_type === 16)" :key="tpl.id" :value="tpl.id">
                        {{ tpl.template_name }}
                      </option>
                    </select>
                  </div>
                <div class="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 flex items-start gap-2">
                  <svg class="w-4 h-4 shrink-0 mt-0.5 text-amber-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
                  </svg>
                  <span>1. rag：可能由已绑定知识库回答的提问（拿不准也走检索，含小说情节/上传资料等）；2. no_retrieval：仅限与库无关的纯计算、编程、翻译；3. quick_reply：闲聊问候与明显超纲。</span>
                </div>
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
                :expected-template-type="2"
                :llm-list="availableLLMs" :template-list="availableTemplates"
                :loading-llm="loadingLLMs" :loading-templates="loadingTemplates"
                model-placeholder="请选择规划模型"
                @parse-error="rewriteSceneLlmParseError = $event"
              >
                <template #extra>
                  <div class="flex items-center gap-2">
                    <label class="text-xs text-gray-600 w-28 shrink-0">规划查询最大字符</label>
                    <input v-model.number="config.rewrite_scene!.max_query_chars" type="number" min="1" max="10000"
                      :placeholder="String(QUERY_PLAN_MAX_CHARS_DEFAULT)"
                      class="w-28 px-2 py-1 border border-gray-300 rounded-lg text-sm">
                    <span class="text-xs text-gray-400">默认/建议 {{ QUERY_PLAN_MAX_CHARS_DEFAULT }}；超出立即失败</span>
                  </div>
                </template>
              </LLMSceneSelector>

              <!-- 短期记忆由调用方管理（无状态契约） -->
              <div class="p-4 rounded-xl border border-teal-200 bg-teal-50/40 text-xs text-teal-900 leading-5">
                <span class="font-semibold">短期记忆由调用方随请求提供</span>：业务系统在每次问答请求中携带
                <code class="px-1 rounded bg-teal-100">conversation_history</code>
                即可让规划检索参考最近几轮对话、生成自包含检索句；助手旧结论不会作为检索关键词。
                可用请求参数 <code class="px-1 rounded bg-teal-100">rewrite_use_history=false</code>
                关闭规划侧参考、<code class="px-1 rounded bg-teal-100">answer_use_history=false</code>
                关闭应答侧参考。本页不再保存会话记忆配置。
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

              <!-- 检索模式（一次定义、全量可见、按产物可用性门控） -->
              <ToggleCard color="#6366f1" :enabled="true"
                title="检索模式" desc="模式决定开哪些检索路径（向量 / 稠密+稀疏 / 图局部 / 图全局 / 综合）。未上线的模式可见但不可选。"
                @toggle="() => {}">
                <template #content>
                  <div class="flex flex-wrap items-center gap-2 mt-2">
                    <button v-for="option in retrievalModeOptions" :key="option.value" type="button"
                      :disabled="!option.enabled"
                      :title="option.enabled ? optionLabel(option) : `${optionLabel(option)}（开发中·${option.milestone}）`"
                      :class="['px-3 py-1.5 text-xs font-medium rounded-lg border transition-colors',
                        config.retrieval_config.retrieval_mode === option.value
                          ? 'bg-gray-900 text-white border-gray-900'
                          : option.enabled
                            ? 'bg-white text-gray-700 border-gray-300 hover:border-gray-400'
                            : 'bg-gray-50 text-gray-300 border-gray-200 cursor-not-allowed']"
                      @click="option.enabled && (config.retrieval_config.retrieval_mode = option.value)">
                      {{ option.label }}<span class="ml-1 font-mono opacity-60">{{ option.value }}</span><template v-if="!option.enabled">（开发中·{{ option.milestone }}）</template>
                    </button>
                  </div>
                  <p class="w-full text-xs text-gray-400 mt-2">
                    {{ modePathsHint }}；图路径图谱产物缺失时自动收缩回混合检索
                  </p>
                  <!-- 场景预设：一键填充检索分区（保存仍走「保存配置」） -->
                  <div class="w-full flex flex-wrap items-center gap-2 mt-2 pt-2 border-t border-dashed border-gray-200">
                    <label class="text-xs font-medium text-gray-700 shrink-0">场景预设</label>
                    <button v-for="preset in qaPresets" :key="preset.key" type="button"
                      :title="preset.description"
                      :class="['px-3 py-1.5 text-xs font-medium rounded-lg border transition-colors',
                        activePresetKey === preset.key
                          ? 'bg-indigo-600 text-white border-indigo-600'
                          : 'bg-white text-gray-700 border-gray-300 hover:border-indigo-400']"
                      @click="applyPreset(preset)">
                      {{ preset.label }}
                    </button>
                    <p class="w-full text-xs text-gray-400">
                      {{ activePresetKey ? (qaPresets.find(p => p.key === activePresetKey)?.description ?? '') : '按问题场景一键填充检索配置（仍需保存生效）；悬停查看各预设依据' }}
                    </p>
                  </div>
                  <div v-if="config.retrieval_config.retrieval_mode === 'hybrid' || config.retrieval_config.retrieval_mode === 'mix'"
                    class="flex flex-wrap items-center gap-3 mt-2">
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
                title="Rerank 精排" desc="Cross-Encoder 重排序；可独立设置精排后保留的候选数，再由最终 Top-K 控制进模型条数。保存后立即对所有会话生效。"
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
                    <label class="text-xs font-medium text-gray-700 ml-2 shrink-0">精排截取</label>
                    <input v-model.number="config.retrieval_config.rerank_top_n" type="number"
                      :min="config.retrieval_config.top_k || 1" :max="config.retrieval_config.retrieve_n || 200"
                      class="w-16 px-2 py-1 text-xs border border-gray-300 rounded-lg">
                    <span class="text-xs text-gray-500">条（{{ config.retrieval_config.top_k }} ≤ 截取 ≤ {{ config.retrieval_config.retrieve_n }}）</span>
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
            <div v-if="config.retrieval_config.enable_parent_context && (config.warnings?.length ?? 0) > 0"
                 class="mt-3 p-3 rounded-lg border border-amber-200 bg-amber-50">
              <p v-for="(w, i) in config.warnings" :key="i" class="text-xs leading-5 text-amber-700">⚠️ {{ w }}</p>
            </div>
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

          <!-- ⑤ 应答 LLM -->
          <div v-if="activeSection === 'answer'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#f97316" title="⑤ 应答 LLM" effect="live" desc="模型统一来自 AI 配置；此处只设置默认应答模型和公共应答提示词，问答时仍可切换其他可用模型。" :required="true" />
            <div class="mt-5 space-y-4">
              <div class="rounded-xl border border-orange-200 bg-orange-50/60 px-3 py-2 text-sm text-orange-800">
                新增、参数和启停请在「AI 配置 → 大语言模型」中管理。这里不会复制或新增模型配置。
              </div>
              <div class="p-4 rounded-xl border border-gray-200 bg-white">
                <label class="block text-xs font-semibold text-gray-700 mb-1.5"><span class="text-red-500">*</span> 公共应答提示词</label>
                <select v-model.number="config.answer_llm_config.prompt_template_id"
                  class="w-full px-2.5 py-2 text-sm border border-gray-300 rounded-lg">
                  <option :value="undefined">请选择 1-问答生成模板</option>
                  <option v-for="tpl in availableTemplates.filter(t => t.template_type === 1)" :key="tpl.id" :value="tpl.id">{{ tpl.template_name }}</option>
                </select>
              </div>
              <div v-if="enabledLLMs.length === 0" class="p-4 bg-gray-50 rounded-lg border border-dashed border-gray-300 text-center text-sm text-gray-500">
                AI 配置中没有已启用的大语言模型
              </div>
              <div class="grid grid-cols-1 lg:grid-cols-2 gap-3">
                <div v-for="(llm, idx) in enabledLLMs" :key="llm.id"
                  class="flex items-center gap-3 p-3 rounded-lg border border-gray-200 bg-white hover:border-orange-300 hover:shadow-sm transition-all"
                  :class="{ 'border-orange-300 bg-orange-50/40': config.answer_llm_config.llm_config_id === llm.id }">
                  <div class="w-1.5 h-8 rounded-full shrink-0" :style="{ backgroundColor: answerModelAccentColor(idx) }"></div>
                  <div class="flex-1 min-w-0">
                    <div class="flex items-center gap-2 mb-0.5">
                      <span class="text-sm font-bold text-gray-800 truncate">{{ llm.model_display_name || llm.model_name }}</span>
                      <span v-if="config.answer_llm_config.llm_config_id === llm.id" class="px-1.5 py-0.5 rounded text-xs font-bold bg-orange-100 text-orange-700">默认</span>
                    </div>
                    <div class="text-xs text-gray-500 truncate">{{ llmLabel(llm) }}</div>
                    <div v-if="answerInputLimitFor(llm).value" class="mt-1 text-[11px] text-orange-700">
                      生成上下文上限：{{ answerInputLimitFor(llm).value.toLocaleString() }} tokens
                    </div>
                    <div v-else class="mt-1 text-[11px] text-gray-500">未配置 max_input_tokens（运行时将直接使用 AI 配置）</div>
                  </div>
                  <button type="button"
                    class="relative w-11 h-6 rounded-full transition-colors shrink-0 disabled:cursor-not-allowed disabled:opacity-40"
                    :class="config.answer_llm_config.llm_config_id === llm.id ? 'bg-orange-500' : 'bg-gray-200'"
                    :title="config.answer_llm_config.llm_config_id === llm.id ? '当前默认应答模型' : '设为默认应答模型'"
                    @click="setDefaultAnswerLLM(llm.id)">
                    <span class="absolute top-0.5 h-5 w-5 rounded-full bg-white border border-gray-300 shadow-sm transition-all"
                      :class="config.answer_llm_config.llm_config_id === llm.id ? 'left-5' : 'left-0.5'"></span>
                  </button>
                </div>
              </div>
            </div>
          </div>


          <!-- 提示词优化 -->
          <div v-if="activeSection === 'prompt-opt'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#8b5cf6" title="提示词优化" effect="live" desc="提示词模版页「一键优化」仅使用此处紧邻配置的模型、参数和 14-提示词优化模板；缺失时快速失败。" :required="true" />
            <div class="mt-5 space-y-4">
              <LLMSceneSelector
                v-model:llm-config-id="config.fast_llm_config.prompt_optimize.llm_config_id"
                v-model:params="promptOptimizeLlmParametersEditor"
                v-model:prompt-template-id="config.fast_llm_config.prompt_optimize.prompt_template_id"
                :show-prompt-template="true"
                :expected-template-type="14"
                :llm-list="availableLLMs" :template-list="availableTemplates"
                :loading-llm="loadingLLMs" :loading-templates="loadingTemplates"
                model-placeholder="请选择提示词优化模型"
                @parse-error="promptOptimizeLlmParseError = $event"
              />
            </div>
          </div>

          <!-- 评测 LLM -->
          <div v-if="activeSection === 'eval-llm'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#ef4444" title="评测 LLM" effect="live" desc="评测任务的 RAGAS 评分裁判（Judge）。发起评测时只读引用此处配置，修改保存后对后续新评测生效。" :required="true" />
            <div class="mt-5 space-y-4">
              <LLMSceneSelector
                v-model:llm-config-id="config.fast_llm_config.eval.llm_config_id"
                v-model:prompt-template-id="config.fast_llm_config.eval.prompt_template_id"
                v-model:params="evalLlmParametersEditor"
                :show-prompt-template="true"
                :expected-template-type="20"
                template-placeholder="请选择 RAGAS 评测提示词模板"
                :llm-list="availableLLMs" :template-list="availableTemplates"
                :loading-llm="loadingLLMs" :loading-templates="loadingTemplates"
                model-placeholder="请选择评测 LLM"
                @parse-error="evalLlmParseError = $event"
              />
              <div class="px-4 py-3 bg-blue-50 border border-blue-100 rounded-xl text-xs text-blue-700 leading-relaxed">
                此处参数是评测评分链的唯一参数入口：未填写的项沿用模型默认参数，显式填写的项原样覆盖模型默认参数，
                并随每次评测任务快照存档。仅可选择「已启用」的模型。
              </div>
            </div>
          </div>

          <!-- 抽取 LLM -->
          <div v-if="activeSection === 'graph-extract'" class="p-6 max-w-5xl mx-auto">
            <SectionHeader color="#10b981" title="抽取 LLM" effect="live" desc="图谱构建窗口抽取的模型、参数与提示词。建议选择便宜、快速的模型，配合并发抽取与限流退避以最快速度完成构建；保存后对后续新建图任务生效。" :required="true" />
            <div class="mt-5 space-y-4">
              <LLMSceneSelector
                v-model:llm-config-id="config.fast_llm_config.graph_extract.llm_config_id"
                v-model:prompt-template-id="config.fast_llm_config.graph_extract.prompt_template_id"
                v-model:params="graphExtractLlmParametersEditor"
                :show-prompt-template="true"
                :expected-template-type="19"
                template-placeholder="请选择图谱抽取提示词模板"
                :llm-list="availableLLMs" :template-list="availableTemplates"
                :loading-llm="loadingLLMs" :loading-templates="loadingTemplates"
                model-placeholder="请选择图谱抽取 LLM（建议便宜快速模型）"
                @parse-error="graphExtractLlmParseError = $event"
              />
              <div class="px-4 py-3 bg-emerald-50 border border-emerald-100 rounded-xl text-xs text-emerald-700 leading-relaxed">
                图谱抽取以「窗口」为单位并发调用（默认并发 4），命中限流（429）时按 2/4/8/16/30 秒指数退避自动重试，
                结果按「模型 + 提示词」哈希缓存，重跑自动跳过已抽窗口。此处参数是抽取调用的唯一参数入口，
                未填写的项沿用模型默认参数，显式填写的项原样覆盖；仅可选择「已启用」的模型。
              </div>
            </div>
          </div>

        </template>
        </div>
      </div>
    </div>

  </div>
</template>

<script setup lang="ts">
import { getLLMConfigs, type LLMConfig } from '@/services/ai-config/llmConfigApi'
import { getEmbeddingModels, type EmbeddingModel } from '@/services/ai-config/embeddingModelApi'
import { getVectorDatabases, type VectorDatabase } from '@/services/ai-config/vectorDatabaseApi'
import { getPromptTemplates, type PromptTemplate } from '@/services/ai-config/promptTemplateApi'
import { getQAConfigDefaults, getQAPresets, getRetrievalModes, updateQAConfigDefaults } from '@/services/qa-config/chatConfigApi'
import type { QAConfigPreset, RetrievalModeOption } from '@/services/qa-config/chatConfigApi'
import { listCollections, type CollectionInfo } from '@/services/pipeline/collectionApi'
import PageHead from '@/components/ui/PageHead.vue'
import Switch from '@/components/ui/Switch.vue'
import LLMSceneSelector from '@/components/llm/LLMSceneSelector.vue'
import { useToast } from '@/composables/useToast'
import { computed, defineComponent, h, nextTick, onMounted, ref, watch, type Ref } from 'vue'
import { useRoute } from 'vue-router'
import { createLogger } from '@/utils/logger'

const logger = createLogger('ChatConfig')

const { success: toastSuccess, error: toastError, warning: toastWarning } = useToast()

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
  { key: 'answer',     label: '⑤ 应答 LLM',   color: '#f97316', desc: 'complete → LLM 回答生成',           required: true  },
  { key: 'prompt-opt', label: '提示词优化',    color: '#64748b', desc: '「一键优化」调用的模型，非管线节点', required: true  },
  { key: 'eval-llm',   label: '评测 LLM',      color: '#ef4444', desc: '评测任务 RAGAS 评分裁判',           required: true  },
  { key: 'graph-extract', label: '抽取 LLM',   color: '#10b981', desc: '图谱构建窗口抽取模型与提示词',      required: true  },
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
    desc: '父块上下文注入',
    items: [sectionByKey('parent')],
  },
  {
    key: 'answer',
    label: '应答生成',
    desc: 'LLM 应答模型配置',
    items: [sectionByKey('answer')],
  },
  {
    key: 'tool',
    label: '工具配置',
    desc: '提示词优化、评测 LLM、图谱抽取等独立工具',
    items: [sectionByKey('prompt-opt'), sectionByKey('eval-llm'), sectionByKey('graph-extract')],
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
    case 'rewrite':    return !!config.value.rewrite_scene?.enabled
    case 'parent':     return config.value.retrieval_config?.enable_parent_context ?? false
    default: return false
  }
}

// ── 配置数据 ────────────────────────────────────────────────────────────────
const RETRIEVAL_DEFAULTS = {
  retrieve_n: 100,
  top_k: 10,
  similarity_threshold: 0.35,
  enable_rerank: false,
  rerank_model_id: undefined as number | undefined,
  rerank_top_n: 10,
  rerank_threshold: 0.5,
  retrieval_mode: 'hybrid' as 'vector' | 'hybrid' | 'local' | 'global' | 'graph' | 'mix',
  enable_hybrid_search: false,
  hybrid_fallback_strategy: 'dense_only',
  enable_graph_retrieve: false,
  graph_max_hops: 2,
  graph_result_limit: 20,
  graph_store: 'neo4j' as const,
  sparse_quota_terms: 2,
  sparse_quota_top_k: 3,
  enable_parent_context: false,
  inject_parent_content: true,
  parent_inject_mode: 'window' as 'window' | 'full',
  parent_window_tokens: 600,
  parent_max_tokens: 8000,
}

const QUERY_PLAN_MAX_CHARS_DEFAULT = 1000

const createEmptyConfig = () => ({
  answer_llm_config: {
    prompt_template_mode: undefined as string | undefined,
    prompt_template_id: undefined as number | undefined,
    llm_config_id: undefined as number | undefined,
    llm_parameters: {} as Record<string, never>,
  },
  fast_llm_config: {
    intent:          { llm_config_id: undefined as number | undefined, llm_parameters: {} as Record<string, any>, prompt_template_id: undefined as number | undefined },
    prompt_optimize: { llm_config_id: undefined as number | undefined, llm_parameters: {} as Record<string, any>, prompt_template_id: undefined as number | undefined },
    eval:            { llm_config_id: undefined as number | undefined, prompt_template_id: undefined as number | undefined, llm_parameters: {} as Record<string, any> },
    graph_extract:   { llm_config_id: undefined as number | undefined, prompt_template_id: undefined as number | undefined, llm_parameters: {} as Record<string, any> },
  },
  // 顶层独立字段（已从 retrieval_config 提取）
  rewrite_scene: { enabled: true, llm_config_id: undefined as number | undefined, llm_parameters: {} as Record<string, any>, prompt_template_id: undefined as number | undefined, prompt_template_mode: 'system', max_query_chars: QUERY_PLAN_MAX_CHARS_DEFAULT } as any,
  retrieval_config: {
    ...RETRIEVAL_DEFAULTS,
  },
  warnings: [] as string[],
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

// 可用数据
const availableTemplates = ref<PromptTemplate[]>([])
const availableLLMs = ref<LLMConfig[]>([])
const availableRerankModels = ref<any[]>([])
const availableEmbeddings = ref<EmbeddingModel[]>([])
const availableVectorDbs = ref<VectorDatabase[]>([])
// 检索模式可用性：后端注册表派生（可见但不可点击，放开时只改数据不发版）
// 内置兜底：接口不可用时六模式全可选（与后端模式可用性一致）
const retrievalModeOptions = ref<RetrievalModeOption[]>([
  { value: 'vector', label: '向量检索', enabled: true, milestone: null, paths: ['dense'] },
  { value: 'hybrid', label: '混合检索', enabled: true, milestone: null, paths: ['dense', 'sparse'] },
  { value: 'local', label: '图局部检索', enabled: true, milestone: null, paths: ['graph_local'] },
  { value: 'global', label: '图全局检索', enabled: true, milestone: null, paths: ['graph_global'] },
  { value: 'graph', label: '图谱检索', enabled: true, milestone: null, paths: ['graph_local', 'graph_global'] },
  { value: 'mix', label: '综合检索', enabled: true, milestone: null, paths: ['dense', 'sparse', 'graph_local', 'graph_global'] },
])
const optionLabel = (o: RetrievalModeOption) => `${o.label}（${o.value}）`

// ── 检索预设（场景化一键配置）──────────────────────────────────────────────
// 内置兜底与后端注册表同源：接口不可用时仍可应用幻觉敏感 preset
const BUILTIN_PRESETS: QAConfigPreset[] = [
  {
    key: 'hallucination_sensitive',
    label: '幻觉敏感',
    description: '对抗性/桥接引用/易幻觉问题推荐默认（新闻/事实类语料实测）：mix 全路径召回 + 图证据注入。依据 n=38 向量难题集统计定论（2026-10-04）：mix 较 hybrid 忠实度 F +0.097（符号 11:4），召回与引用零退步。注意：图证据抗幻觉增益是语料依赖的——修仙小说语料（story_fanren n=30）mix F 反低 0.174，非事实类语料请先用「通用默认」。',
    retrieval_config: {
      retrieval_mode: 'mix',
      enable_graph_retrieve: true,
      graph_mix_inject_quota: 8,
    },
  },
  {
    key: 'balanced_default',
    label: '通用默认',
    description: '新闻/文档事实问答主力：hybrid 稠密+稀疏双路全库召回 + 客户端加权 RRF（v2 基线口径）。含专有名词/数字/型号的精确匹配题同样适用。',
    retrieval_config: {
      retrieval_mode: 'hybrid',
      enable_graph_retrieve: false,
    },
  },
]
const qaPresets = ref<QAConfigPreset[]>(BUILTIN_PRESETS)
const activePresetKey = ref<string | null>(null)

const applyPreset = (preset: QAConfigPreset) => {
  Object.assign(config.value.retrieval_config, preset.retrieval_config)
  activePresetKey.value = preset.key
}
const modePathsHint = computed(() => {
  const hints: Record<string, string> = {
    vector: '仅稠密向量一路全库召回',
    hybrid: '稠密 + 稀疏双路全库召回，RRF 融合（v2 基线口径）',
    local: '仅图局部路径：实体链接 + 受限邻域展开',
    global: '仅图全局路径：双层关键词 + 实体/关系向量检索与图扩展',
    graph: '图局部 + 图全局，不掺向量路',
    mix: '全部路径综合检索',
  }
  return hints[config.value?.retrieval_config?.retrieval_mode] ?? ''
})
const availableWebSearchConfigs = ref<any[]>([])

const enabledLLMs = computed(() => availableLLMs.value.filter(l => l.is_enabled))
const enabledEmbeddings = computed(() => availableEmbeddings.value.filter(m => m.is_enabled))
const enabledVectorDbs = computed(() => availableVectorDbs.value.filter(db => db.enable))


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

// 应答模型来自 AI 配置；问答编排只保存默认模型 ID。
const answerInputLimitFor = (model?: LLMConfig) => {
  const maxInput = Number(model?.max_input_tokens ?? 0)
  if (Number.isFinite(maxInput) && maxInput > 0) {
    return { value: maxInput, source: 'max_input_tokens' as const }
  }
  return { value: 0, source: null }
}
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
  collection_names: [] as string[],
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
  config.value.knowledge_base.collection_names = []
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
  // 主集合变更：剔除自身与维度不符的附加集合
  kb.collection_names = (kb.collection_names || []).filter(
    (name: string) => name !== kb.collection_name
      && kbCollections.value.some(c => c.name === name && (!kb.dimension || c.dimension === kb.dimension))
  )
}

// 附加集合候选：同向量库、同维度、非主集合、非图谱索引集合（_graphrag 后缀）
const extraCollectionOptions = computed(() => {
  const kb = config.value.knowledge_base || {}
  const dim = kb.dimension
  return kbCollections.value.filter(c =>
    c.name !== kb.collection_name && !c.name.endsWith('_graphrag')
    && (!dim || c.dimension === dim)
  )
})

const toggleExtraCollection = (name: string, checked: boolean) => {
  const kb = config.value.knowledge_base
  if (!kb) return
  const list = new Set(kb.collection_names || [])
  if (checked) list.add(name)
  else list.delete(name)
  kb.collection_names = [...list]
}

const loadKbCollections = async () => {
  const kb = config.value.knowledge_base
  if (!kb?.provider || !kb?.vector_db_name) {
    kbCollections.value = []
    return
  }
  loadingKbCollections.value = true
  try {
    const res = await listCollections(kb.provider, kb.vector_db_name, 1, 100, false, true)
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
  const extraCollections = (kb.collection_names || []).filter(
    (name: string) => name && name !== kb.collection_name
  )
  return {
    provider: kb.provider,
    vector_db_name: kb.vector_db_name,
    collection_name: kb.collection_name,
    embedding_config_id: kb.embedding_config_id,
    dimension: kb.dimension,
    ...(extraCollections.length ? { collection_names: extraCollections } : {}),
  }
}


const setDefaultAnswerLLM = (llmConfigId: number) => {
  config.value.answer_llm_config.llm_config_id = llmConfigId
}

const ANSWER_MODEL_ACCENT_COLORS = ['#f97316', '#3b82f6', '#a855f7', '#14b8a6', '#ec4899', '#f59e0b', '#06b6d4']
const answerModelAccentColor = (idx: number) => ANSWER_MODEL_ACCENT_COLORS[idx % ANSWER_MODEL_ACCENT_COLORS.length]

// ── LLM 参数编辑器 ────────────────────────────────────────────────────────────
const intentLlmParameters = ref<Record<string, any>>({})
const promptOptimizeLlmParameters = ref<Record<string, any>>({})
const rewriteSceneLlmParameters = ref<Record<string, any>>({})
const evalLlmParameters = ref<Record<string, any>>({})
const graphExtractLlmParameters = ref<Record<string, any>>({})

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
const rewriteSceneLlmParametersEditor = llmParametersEditorBinding(rewriteSceneLlmParameters)
const evalLlmParametersEditor = llmParametersEditorBinding(evalLlmParameters)
const graphExtractLlmParametersEditor = llmParametersEditorBinding(graphExtractLlmParameters)

// 解析错误
const intentLlmParseError = ref(false)
const rewriteSceneLlmParseError = ref(false)
const promptOptimizeLlmParseError = ref(false)
const evalLlmParseError = ref(false)
const graphExtractLlmParseError = ref(false)
const anyLlmParseError = computed(() =>
  intentLlmParseError.value || rewriteSceneLlmParseError.value || promptOptimizeLlmParseError.value || evalLlmParseError.value || graphExtractLlmParseError.value
)

const ensureRewriteScene = () => {
  if (!config.value.rewrite_scene) {
    config.value.rewrite_scene = { enabled: true, llm_config_id: undefined, llm_parameters: {}, prompt_template_id: undefined, prompt_template_mode: 'system', max_query_chars: QUERY_PLAN_MAX_CHARS_DEFAULT }
  }
  config.value.rewrite_scene.enabled = true
}

const adaptiveRoutingEnabled = computed({
  get: () => (config.value.retrieval_config as any).adaptive_routing?.enabled ?? false,
  set: (val: boolean) => {
    const r = config.value.retrieval_config as any
    if (!r.adaptive_routing) r.adaptive_routing = { enabled: val, direct_generation_prompt_template_id: undefined }
    else r.adaptive_routing.enabled = val
  }
})

const directGenerationPromptTemplateId = computed({
  get: () => (config.value.retrieval_config as any).adaptive_routing?.direct_generation_prompt_template_id,
  set: (val: number | undefined) => {
    const r = config.value.retrieval_config as any
    if (!r.adaptive_routing) r.adaptive_routing = { enabled: false }
    r.adaptive_routing.direct_generation_prompt_template_id = val
  },
})

// ── Payload 构建 ────────────────────────────────────────────────────────────
const buildRewriteScenePayload = () => {
  ensureRewriteScene()
  const scene = config.value.rewrite_scene
  return { ...scene, enabled: true, llm_parameters: { ...rewriteSceneLlmParameters.value } }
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

const buildRetrievalConfigPayload = () => {
  const rc = config.value.retrieval_config
  const hops = Number(rc.graph_max_hops)
  const limit = Number(rc.graph_result_limit)
  const mode = rc.retrieval_mode ?? 'hybrid'
  return {
    ...rc,
    enable_rerank: Boolean(rc.enable_rerank && rc.rerank_model_id),
    // H12 双写规则:retrieval_mode 为准,旧开关按模式派生回写(兼容迁移期)
    enable_hybrid_search: mode === 'hybrid' || mode === 'mix',
    enable_graph_retrieve: ['local', 'global', 'graph', 'mix'].includes(mode),
    graph_max_hops: Number.isFinite(hops) && hops >= 1 ? Math.min(2, Math.trunc(hops)) : RETRIEVAL_DEFAULTS.graph_max_hops,
    graph_result_limit: Number.isFinite(limit) && limit >= 1
      ? Math.min(100, Math.trunc(limit))
      : RETRIEVAL_DEFAULTS.graph_result_limit,
    graph_store: rc.graph_store === 'neo4j' ? 'neo4j' : RETRIEVAL_DEFAULTS.graph_store,
    adaptive_routing: adaptiveRoutingEnabled.value
      ? {
          enabled: true,
          direct_generation_prompt_template_id: directGenerationPromptTemplateId.value,
        }
      : null,
    web_search_fallback: buildWebSearchFallbackPayload(),
  }
}

const buildAnswerLLMConfigPayload = () => {
  return {
    llm_config_id: config.value.answer_llm_config.llm_config_id,
    llm_parameters: {},
    prompt_template_mode: 'system',
    prompt_template_id: config.value.answer_llm_config.prompt_template_id,
  }
}

const buildFastLLMConfigPayload = () => ({
  intent: { ...config.value.fast_llm_config.intent, llm_parameters: { ...intentLlmParameters.value } },
  prompt_optimize: { ...config.value.fast_llm_config.prompt_optimize, llm_parameters: { ...promptOptimizeLlmParameters.value } },
  eval: {
    llm_config_id: config.value.fast_llm_config.eval?.llm_config_id,
    prompt_template_id: config.value.fast_llm_config.eval?.prompt_template_id,
    llm_parameters: { ...evalLlmParameters.value },
  },
  graph_extract: {
    llm_config_id: config.value.fast_llm_config.graph_extract?.llm_config_id,
    prompt_template_id: config.value.fast_llm_config.graph_extract?.prompt_template_id,
    llm_parameters: { ...graphExtractLlmParameters.value },
  },
})

const buildCurrentSnapshot = () => ({
  ...config.value,
  answer_llm_config: buildAnswerLLMConfigPayload(),
  fast_llm_config: buildFastLLMConfigPayload(),
  rewrite_scene: buildRewriteScenePayload(),
  retrieval_config: buildRetrievalConfigPayload(),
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
      // 优先用顶层独立字段，fallback 到 retrieval_config 中的嵌入值
      const rwScene = data.rewrite_scene ?? retrieval.rewrite_scene ?? null

      const legacyPresets = Array.isArray((answer as any).presets) ? (answer as any).presets : []
      const legacyDefault = legacyPresets.find((p: any) => p.is_default) ?? legacyPresets[0]
      const defaultAnswerLLMId = answer.llm_config_id ?? legacyDefault?.llm_config_id
      const answerPromptTemplateId = answer.prompt_template_id ?? legacyDefault?.prompt_template_id

      config.value = {
        answer_llm_config: {
          llm_config_id: defaultAnswerLLMId,
          llm_parameters: {},
          prompt_template_mode: answer.prompt_template_mode,
          prompt_template_id: answerPromptTemplateId,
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
          max_query_chars: rwScene?.max_query_chars ?? QUERY_PLAN_MAX_CHARS_DEFAULT,
        },
        retrieval_config: {
          retrieve_n: retrieval.retrieve_n ?? RETRIEVAL_DEFAULTS.retrieve_n,
          top_k: retrieval.top_k ?? RETRIEVAL_DEFAULTS.top_k,
          similarity_threshold: retrieval.similarity_threshold ?? RETRIEVAL_DEFAULTS.similarity_threshold,
          enable_rerank: retrieval.enable_rerank ?? RETRIEVAL_DEFAULTS.enable_rerank,
          rerank_model_id: retrieval.rerank_model_id ?? undefined,
          rerank_top_n: retrieval.rerank_top_n ?? retrieval.top_k ?? RETRIEVAL_DEFAULTS.rerank_top_n,
          rerank_threshold: retrieval.rerank_threshold ?? RETRIEVAL_DEFAULTS.rerank_threshold,
          retrieval_mode: retrieval.retrieval_mode ?? RETRIEVAL_DEFAULTS.retrieval_mode,
          enable_hybrid_search: retrieval.enable_hybrid_search ?? retrieval.enable_bm25 ?? RETRIEVAL_DEFAULTS.enable_hybrid_search,
          hybrid_fallback_strategy: retrieval.hybrid_fallback_strategy ?? RETRIEVAL_DEFAULTS.hybrid_fallback_strategy,
          enable_graph_retrieve: retrieval.enable_graph_retrieve ?? RETRIEVAL_DEFAULTS.enable_graph_retrieve,
          graph_max_hops: retrieval.graph_max_hops ?? RETRIEVAL_DEFAULTS.graph_max_hops,
          graph_result_limit: retrieval.graph_result_limit ?? RETRIEVAL_DEFAULTS.graph_result_limit,
          graph_store: retrieval.graph_store ?? RETRIEVAL_DEFAULTS.graph_store,
          graph_edge_type_allowlist: retrieval.graph_edge_type_allowlist ?? [],
          graph_id: retrieval.graph_id ?? null,
          sparse_quota_terms: retrieval.sparse_quota_terms ?? RETRIEVAL_DEFAULTS.sparse_quota_terms,
          sparse_quota_top_k: retrieval.sparse_quota_top_k ?? RETRIEVAL_DEFAULTS.sparse_quota_top_k,
          enable_parent_context: retrieval.enable_parent_context ?? RETRIEVAL_DEFAULTS.enable_parent_context,
          inject_parent_content: retrieval.inject_parent_content ?? RETRIEVAL_DEFAULTS.inject_parent_content,
          parent_inject_mode: retrieval.parent_inject_mode ?? RETRIEVAL_DEFAULTS.parent_inject_mode,
          parent_window_tokens: retrieval.parent_window_tokens ?? RETRIEVAL_DEFAULTS.parent_window_tokens,
          parent_max_tokens: retrieval.parent_max_tokens ?? RETRIEVAL_DEFAULTS.parent_max_tokens,
        },
        knowledge_base: data.knowledge_base
          ? {
              provider: data.knowledge_base.provider || '',
              vector_db_name: data.knowledge_base.vector_db_name || '',
              collection_name: data.knowledge_base.collection_name || '',
              embedding_config_id: data.knowledge_base.embedding_config_id,
              dimension: data.knowledge_base.dimension,
              collection_names: Array.isArray(data.knowledge_base.collection_names)
                ? data.knowledge_base.collection_names : [],
            }
          : emptyKnowledgeBase(),
        warnings: Array.isArray(data.warnings) ? data.warnings : [],
      }

      enableRerank.value = config.value.retrieval_config.enable_rerank ?? false
      intentLlmParameters.value = normalizeLlmParametersShape(intent.llm_parameters || {})

      if (fastLlmRaw.prompt_optimize) {
        config.value.fast_llm_config.prompt_optimize = { llm_config_id: fastLlmRaw.prompt_optimize.llm_config_id, llm_parameters: fastLlmRaw.prompt_optimize.llm_parameters || {}, prompt_template_id: fastLlmRaw.prompt_optimize.prompt_template_id }
        promptOptimizeLlmParameters.value = normalizeLlmParametersShape(fastLlmRaw.prompt_optimize.llm_parameters || {})
      }

      const evalCfgRaw = fastLlmRaw.eval || {}
      config.value.fast_llm_config.eval = {
        llm_config_id: evalCfgRaw.llm_config_id,
        prompt_template_id: evalCfgRaw.prompt_template_id,
        llm_parameters: evalCfgRaw.llm_parameters || {},
      }
      evalLlmParameters.value = normalizeLlmParametersShape(evalCfgRaw.llm_parameters || {})

      const graphExtractRaw = fastLlmRaw.graph_extract || {}
      config.value.fast_llm_config.graph_extract = {
        llm_config_id: graphExtractRaw.llm_config_id,
        prompt_template_id: graphExtractRaw.prompt_template_id,
        llm_parameters: graphExtractRaw.llm_parameters || {},
      }
      graphExtractLlmParameters.value = normalizeLlmParametersShape(graphExtractRaw.llm_parameters || {})

      rewriteSceneLlmParameters.value = (rwScene?.enabled && rwScene.llm_parameters) ? normalizeLlmParametersShape(rwScene.llm_parameters) : {}

      const adaptiveData = retrieval.adaptive_routing
      ;(config.value.retrieval_config as any).adaptive_routing = adaptiveData
        ? { enabled: adaptiveData.enabled ?? false, direct_generation_prompt_template_id: adaptiveData.direct_generation_prompt_template_id }
        : undefined

      const webSearchFallbackData = retrieval.web_search_fallback
      ;(config.value.retrieval_config as any).web_search_fallback = webSearchFallbackData
        ? { enabled: webSearchFallbackData.enabled ?? false, web_search_config_id: webSearchFallbackData.web_search_config_id ?? null, max_results: webSearchFallbackData.max_results ?? 5 }
        : undefined

      originalConfig.value = JSON.parse(JSON.stringify(buildCurrentSnapshot()))
    } else {
      config.value = createEmptyConfig()
      enableRerank.value = false
      intentLlmParameters.value = {}
      rewriteSceneLlmParameters.value = {}
      evalLlmParameters.value = {}
      graphExtractLlmParameters.value = {}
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
  if (!config.value.fast_llm_config.intent.prompt_template_id) {
    errors.push('意图识别：必须选择意图提示词模板')
  }

  const defaultAnswerLLM = availableLLMs.value.find(
    llm => llm.id === config.value.answer_llm_config.llm_config_id && llm.is_enabled,
  )
  if (!defaultAnswerLLM) errors.push('应答 LLM：必须选择一个已启用模型作为默认模型')
  if (!config.value.answer_llm_config.prompt_template_id) errors.push('应答 LLM：必须选择公共应答提示词模板')

  const evalLlmId = config.value.fast_llm_config.eval?.llm_config_id
  if (!evalLlmId) {
    errors.push('评测 LLM：必须选择评测 LLM 配置')
  } else if (!availableLLMs.value.find(llm => llm.id === evalLlmId && llm.is_enabled)) {
    errors.push('评测 LLM：必须选择一个已启用模型')
  }
  if (!config.value.fast_llm_config.eval?.prompt_template_id) {
    errors.push('评测 LLM：必须选择 RAGAS 评测提示词模板')
  }

  const graphExtractLlmId = config.value.fast_llm_config.graph_extract?.llm_config_id
  if (!graphExtractLlmId) {
    errors.push('抽取 LLM：必须选择图谱抽取 LLM 配置')
  } else if (!availableLLMs.value.find(llm => llm.id === graphExtractLlmId && llm.is_enabled)) {
    errors.push('抽取 LLM：必须选择一个已启用模型')
  }
  if (!config.value.fast_llm_config.graph_extract?.prompt_template_id) {
    errors.push('抽取 LLM：必须选择图谱抽取提示词模板')
  }

  const rc = config.value.retrieval_config
  if (rc.top_k > rc.retrieve_n) errors.push('知识检索：最终 Top-K 不得超过召回窗口 N')
  if (rc.enable_rerank && !rc.rerank_model_id) errors.push('知识检索：开启 Rerank 时需选择精排模型')
  if (rc.rerank_top_n < rc.top_k) errors.push('知识检索：Rerank 截取不得小于最终 Top-K')
  if (rc.rerank_top_n > rc.retrieve_n) errors.push('知识检索：Rerank 截取不得超过召回窗口 N')

  if (!config.value.rewrite_scene?.llm_config_id) {
    errors.push('规划检索：必须选择规划模型')
  }
  if (!config.value.rewrite_scene?.prompt_template_id) {
    errors.push('规划检索：必须选择规划提示词模板')
  }
  if (adaptiveRoutingEnabled.value && !directGenerationPromptTemplateId.value) {
    errors.push('自适应路由：必须选择直接生成提示词模板')
  }
  if (!knowledgeBaseReady.value) {
    errors.push('默认知识库：必须绑定向量库、集合和嵌入模型')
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
      rewrite_scene: buildRewriteScenePayload(),
    }
    const knowledgeBase = buildKnowledgeBasePayload()
    if (knowledgeBase !== undefined) {
      payload.knowledge_base = knowledgeBase
    }

    const res = await updateQAConfigDefaults(payload)
    if (res.success) {
      toastSuccess('配置保存成功')
      const saveWarnings: string[] = Array.isArray(res.data?.warnings) ? res.data.warnings : []
      if (saveWarnings.length > 0) toastWarning(saveWarnings.join('；'))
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
watch(() => config.value.rewrite_scene?.llm_config_id, (n, o) => { if (n !== o && !isLoadingConfig.value) rewriteSceneLlmParameters.value = {} })
watch(() => enableRerank.value, (v) => {
  config.value.retrieval_config.enable_rerank = v
  if (!v) config.value.retrieval_config.rerank_model_id = undefined
})

onMounted(async () => {
  getRetrievalModes().then((modes) => {
    if (modes.length) retrievalModeOptions.value = modes
  }).catch(() => { /* 常量加载失败保留内置默认：仅 vector/hybrid 可选 */ })
  getQAPresets().then((presets) => {
    if (presets.length) qaPresets.value = presets
  }).catch(() => { /* 接口不可用保留内置兜底（与后端注册表同源） */ })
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

<template>
  <div class="flex flex-col h-full">
    <PageHead
      title="图谱构建"
      subtitle="切块产物逐块抽取为知识图谱 · 构建即同步（自动增量） · Neo4j"
    >
      <template #meta>
        <div class="flex items-center gap-2">
          <button
            type="button"
            @click="refresh"
            :disabled="loading"
            class="btn flex items-center gap-1.5"
          >
            <RefreshCw class="w-4 h-4" :class="{ 'animate-spin': loading }" />
            <span>{{ loading ? '刷新中...' : '刷新' }}</span>
          </button>
          <button
            type="button"
            class="btn flex items-center gap-1.5"
            @click="openHistory"
          >
            <History class="w-4 h-4" />
            <span>构建历史</span>
          </button>

        </div>
      </template>
    </PageHead>

    <div class="flex flex-col flex-1 min-h-0 px-6 pb-6">
      <!-- 运行中横幅 -->
      <div
        v-if="jobRunning"
        class="mb-3 p-3 bg-indigo-50 border border-indigo-200 rounded-lg flex items-center justify-between gap-4 shrink-0"
      >
        <div class="flex items-center gap-2.5 min-w-0">
          <span class="relative flex h-3 w-3 shrink-0">
            <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-indigo-400 opacity-75"></span>
            <span class="relative inline-flex rounded-full h-3 w-3 bg-indigo-600"></span>
          </span>
          <span class="text-sm font-medium text-indigo-900 truncate">{{ progressMessage || '图谱构建任务执行中...' }}</span>
          <span v-if="progressValue > 0" class="text-xs font-semibold text-indigo-700 bg-indigo-100 px-2 py-0.5 rounded-full shrink-0">{{ progressValue }}%</span>
        </div>
        <div class="flex items-center gap-3 shrink-0">
          <div class="w-32 bg-indigo-200 rounded-full h-2 overflow-hidden">
            <div class="bg-indigo-600 h-2 rounded-full transition-all duration-300" :style="{ width: progressValue + '%' }"></div>
          </div>
          <span class="text-xs text-indigo-700 font-medium">worker · 关闭页面不中断</span>
        </div>
      </div>

      <!-- 完成摘要 -->
      <div
        v-if="doneSummary"
        class="mb-3 p-3 bg-emerald-50 border border-emerald-200 rounded-lg flex items-start justify-between gap-4 shrink-0"
      >
        <div class="min-w-0">
          <div>
            <span class="text-sm font-semibold text-emerald-800">{{ doneSummaryPayload.community ? '社区构建完成' : doneSummaryPayload.dry_run ? '试运行完成' : '构建完成' }}</span>
            <span class="text-sm text-emerald-700"> · {{ doneSummaryText }}</span>
          </div>
          <div v-if="dryRunArtifact" class="mt-1 text-xs text-emerald-600 break-all">
            样例文件：{{ dryRunArtifact }}
            <button type="button" class="ml-1 underline hover:text-emerald-800" @click="copyDryRunArtifact">复制路径</button>
          </div>
        </div>
        <button class="text-emerald-600 hover:text-emerald-800 text-sm" @click="doneSummary = null">✕</button>
      </div>

      <!-- 底表：切块产物 × 图谱状态 -->
      <div class="flex-1 min-h-0 bg-white rounded-lg border border-gray-200 p-4 overflow-hidden flex flex-col">
        <div class="flex items-center gap-3 pb-3 mb-1 border-b border-gray-100 flex-wrap shrink-0">
          <select
            v-model="collectionFilter"
            class="px-3 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
            @change="loadStatus"
          >
            <option value="">全部知识库</option>
            <option v-for="c in collections" :key="c" :value="c">{{ c }}</option>
          </select>
          <select
            v-model="stateFilter"
            class="px-3 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
          >
            <option value="">全部图谱状态</option>
            <option value="unbuilt">未构建</option>
            <option value="unchanged">已最新</option>
            <option value="changed">已过期</option>
            <option value="missing">已缺失</option>
            <option value="vanished">已缺失</option>
            <option value="orphan">已残留</option>
          </select>
          <div class="ml-auto flex items-center gap-3">
            <span v-if="buildStateLine" class="text-xs text-gray-400 whitespace-nowrap" v-html="buildStateLine"></span>
            <button
              class="px-3 py-1.5 text-xs font-medium text-gray-600 border border-gray-300 rounded-md hover:bg-gray-50"
              @click="openBuildStates"
            >
              BuildState 明细{{ buildStatesSummary?.total ? ` (${buildStatesSummary.total})` : '' }}
            </button>
            <span v-if="statsLine" class="text-sm text-gray-500 whitespace-nowrap" v-html="statsLine"></span>
            <span v-if="selectedStagesLine" class="text-sm text-gray-500 whitespace-nowrap" v-html="selectedStagesLine"></span>
            <div class="flex items-center gap-1.5 pl-3 border-l border-gray-200">
              <button
                class="px-3 py-1.5 text-sm font-semibold text-white bg-indigo-600 border border-indigo-600 rounded-md hover:bg-indigo-700 disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-1"
                :disabled="jobRunning"
                @click="openBuild()"
              >
                <span class="inline-flex items-center justify-center w-4 h-4 rounded-full bg-white/25 text-[10px]">1</span>
                构建图谱
              </button>
              <span class="text-gray-300" title="先有图谱，再建社区（社区构建以整库图谱为输入）">→</span>
              <button
                class="px-3 py-1.5 text-sm font-semibold text-indigo-700 bg-white border border-indigo-300 rounded-md hover:bg-indigo-50 disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-1"
                :disabled="jobRunning || !communityReady"
                :title="communityReady ? '基于已构建图谱做 Leiden 社区划分与摘要，供 global/graph 检索' : '先完成①图谱构建，社区构建以图谱为输入'"
                @click="openCommunity()"
              >
                <span class="inline-flex items-center justify-center w-4 h-4 rounded-full bg-indigo-100 text-[10px] font-bold">2</span>
                构建社区
              </button>
            </div>
          </div>
        </div>

        <div class="flex-1 min-h-0 overflow-auto">
          <table class="w-full border-collapse text-sm">
            <thead class="sticky top-0 z-[1]">
              <tr>
                <th class="w-9">
                  <input
                    type="checkbox"
                    class="accent-indigo-600"
                    :checked="allVisibleSelected"
                    title="勾选后「构建图谱」默认作用于选中项"
                    @change="toggleSelectAll"
                  />
                </th>
                <th>切块文档</th>
                <th>知识库</th>
                <th>图谱状态</th>
                <th>社区状态</th>

                <th>图实体 / BuildState</th>
                <th>最近构建</th>
                <th class="text-right">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="loading && !items.length">
                <td colspan="8" class="text-center text-gray-400 py-16">加载中…</td>
              </tr>
              <tr v-else-if="!filteredItems.length">
                <td colspan="8" class="text-center text-gray-400 py-16">
                  暂无切块产物——先在「文档切块」产出，再回来构建图谱
                </td>
              </tr>
              <tr
                v-for="item in filteredItems"
                :key="item.artifact_id || item.doc_name"
                class="hover:bg-gray-50 transition-colors"
              >
                <td class="border-b border-gray-100 align-middle">
                  <input type="checkbox" class="accent-indigo-600" :value="item.artifact_id" v-model="selectedIds" />
                </td>
                <td class="border-b border-gray-100 align-middle py-2.5">
                  <div class="font-semibold text-gray-800">{{ item.doc_name }}</div>
                  <div class="text-xs text-gray-400 mt-0.5">{{ docMeta(item) }}</div>
                </td>
                <td class="border-b border-gray-100 align-middle">
                  <span v-for="c in item.collections" :key="c" class="inline-flex mr-1 px-2 py-0.5 rounded-full text-xs font-medium bg-indigo-50 text-indigo-700 border border-indigo-100">{{ c }}</span>
                  <span v-if="!item.collections.length" class="text-gray-300 text-xs">—</span>
                </td>
                <td class="border-b border-gray-100 align-middle">
                  <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-semibold border cursor-help" :class="stateBadgeClass(item.graph.state)" :title="stateTitle(item.graph.state)">
                    {{ stateLabel(item.graph.state) }}
                  </span>
                  <span
                    v-if="item.graph.drift"
                    class="inline-flex items-center gap-1 ml-1.5 px-2 py-0.5 rounded-full text-xs font-semibold border bg-amber-50 text-amber-700 border-amber-100 cursor-help"
                    :title="driftTitle(item.graph.drift)"
                  >
                    ⚠ {{ item.graph.drift === 'missing' ? '图谱缺失' : 'BuildState 不一致' }}
                  </span>
                </td>
                <td class="border-b border-gray-100 align-middle">
                  <template v-for="c in item.collections" :key="'cm-' + c">
                    <div class="flex items-center gap-1.5 flex-wrap" :title="communityTitle(c)">
                      <span
                        class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold border"
                        :class="stageBadge(communityStageOf(c)?.status).cls"
                      >
                        {{ stageBadge(communityStageOf(c)?.status).label }}
                      </span>
                      <span v-if="communityStageOf(c)?.stats" class="text-[11px] text-gray-500 whitespace-nowrap">
                        {{ communityStatsText(c) }}
                      </span>
                    </div>
                  </template>
                  <span v-if="!item.collections.length" class="text-gray-300 text-xs">—</span>
                </td>
                <td class="border-b border-gray-100 align-middle">
                  <template v-if="graphContribution(item)">
                    <span class="font-mono text-gray-800">{{ graphContribution(item)?.value.toLocaleString() }}</span>
                    <span class="text-xs text-gray-400 ml-1">{{ graphContribution(item)?.label }}</span>
                  </template>
                  <span v-else class="text-gray-300 text-xs">—</span>
                  <div
                    v-if="item.graph.build_state_valid && item.graph.build_state && item.graph.live_entities != null && item.graph.live_entities !== (item.graph.build_state.entity_count ?? 0)"
                    class="text-[11px] text-amber-600 mt-0.5"
                  >
                    BuildState {{ (item.graph.build_state.entity_count ?? 0).toLocaleString() }} / {{ (item.graph.build_state.relation_count ?? 0).toLocaleString() }}
                  </div>
                </td>
                <td class="border-b border-gray-100 align-middle text-xs text-gray-500">
                  {{ formatTime(item.graph.build_state?.built_at ?? item.graph.built_at) }}
                </td>
                <td class="border-b border-gray-100 align-middle text-right whitespace-nowrap">
                  <button
                    v-if="item.graph.state !== 'orphan'"
                    class="text-indigo-600 hover:text-indigo-800 hover:underline text-sm font-medium"
                    @click="openBuild(item)"
                  >
                    {{ rowAction(item) }}
                  </button>
                  <button
                    v-if="item.graph.state === 'vanished' || item.graph.state === 'orphan'"
                    class="ml-2.5 text-red-600 hover:text-red-800 hover:underline text-sm font-medium"
                    @click="askCleanup(item)"
                  >
                    清理
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="flex items-center justify-between pt-3 border-t border-gray-100 shrink-0">
          <span class="text-xs text-gray-400">共 {{ total }} 份切块产物 · 每页 {{ pageSize }} 条</span>
          <span class="flex gap-1">
            <button class="min-w-[28px] h-7 inline-flex items-center justify-center border border-gray-200 rounded-md bg-white text-sm text-gray-500 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed" :disabled="page <= 1" @click="page--; loadStatus()">‹</button>
            <button
              v-for="p in pageButtons"
              :key="p"
              class="min-w-[28px] h-7 inline-flex items-center justify-center border rounded-md text-sm"
              :class="p === page ? 'bg-indigo-600 border-indigo-600 text-white' : 'bg-white border-gray-200 text-gray-500 hover:bg-gray-50'"
              @click="page = p; loadStatus()"
            >
              {{ p }}
            </button>
            <button class="min-w-[28px] h-7 inline-flex items-center justify-center border border-gray-200 rounded-md bg-white text-sm text-gray-500 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed" :disabled="page >= totalPages" @click="page++; loadStatus()">›</button>
          </span>
        </div>
      </div>

      <p class="mt-3 text-xs text-gray-400 shrink-0">
        图谱内容查看：开发期用 Neo4j Browser；页面内可视化预览排 P2 / G5。
      </p>
    </div>

    <!-- 构建弹窗：左 = 切块产物 + 同步模式；右 = 抽取类型 -->
    <Dialog v-model:visible="dialogOpen" title="构建图谱" width="max-w-5xl">
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-6 py-1">
        <!-- 左：切块产物 + 同步模式 -->
        <div class="space-y-4">
          <div class="space-y-2">
            <h5 class="text-sm font-semibold text-gray-700 flex items-center gap-2">
              <span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center">1</span>
              切块产物
              <span class="text-xs font-normal text-gray-400">{{ pickMeta }}</span>
            </h5>
            <label class="block text-xs font-semibold text-gray-500">
              目标知识库（= 图谱 graph_id）
              <input
                v-model="targetCollection"
                class="mt-1 w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
                list="graph-collections"
                placeholder="输入或选择知识库名"
              />
              <datalist id="graph-collections">
                <option v-for="c in collections" :key="c" :value="c" />
              </datalist>
            </label>
          </div>

          <div class="border border-gray-200 rounded-lg max-h-56 overflow-y-auto">
            <label
              v-for="a in dialogArtifacts"
              :key="a.artifact_id"
              class="flex items-center gap-2.5 px-3 py-2 border-b border-gray-100 last:border-b-0 hover:bg-gray-50 cursor-pointer text-sm"
            >
              <input type="checkbox" class="accent-indigo-600" :value="a.artifact_id" v-model="selectedIds" />
              <span class="flex-1 min-w-0 truncate">{{ a.doc_name }}</span>
              <span class="text-xs text-gray-400 whitespace-nowrap">{{ stateLabel(a.graph.state) }}</span>
            </label>
            <div v-if="!dialogArtifacts.length" class="px-3 py-4 text-sm text-gray-400">当前页没有切块产物</div>
          </div>

          <div class="bg-gray-50 rounded-lg border border-gray-200 p-3 space-y-3">
            <div class="space-y-2">
              <p class="text-sm font-semibold text-gray-800">窗口合并</p>
              <p class="text-[11px] text-gray-500">N 个连续块合为一窗抽取；小说等切碎语料可降 ~N 倍调用并改善跨块共指</p>
              <div class="flex items-center gap-3 text-sm">
                <select
                  v-model.number="form.window_size"
                  class="px-2 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
                >
                  <option :value="1">一块一窗（默认）</option>
                  <option :value="4">4 块一窗</option>
                  <option :value="6">6 块一窗</option>
                  <option :value="8">8 块一窗</option>
                </select>
                <label v-if="form.window_size > 1" class="flex items-center gap-1.5 text-gray-600">
                  重叠
                  <input
                    v-model.number="form.window_overlap"
                    type="number" min="0" :max="form.window_size - 1"
                    class="w-16 px-2 py-1 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
                  />
                  块
                </label>
                <span v-if="form.window_size > 1" class="text-[11px] text-gray-500">窗口口径变化会触发该库重抽</span>
              </div>
            </div>

            <div class="space-y-2 pt-1 border-t border-gray-200">
              <label class="flex items-start gap-2 text-sm cursor-pointer">
                <input type="radio" class="mt-0.5 accent-indigo-600" value="incremental" v-model="form.mode" />
                <span>增量同步<span class="block text-[11px] text-gray-500">默认 · 未变跳过（0 token）、变更重抽、消失清理</span></span>
              </label>
              <label class="flex items-start gap-2 text-sm cursor-pointer">
                <input type="radio" class="mt-0.5 accent-indigo-600" value="rebuild" v-model="form.mode" />
                <span>清空重建<span class="block text-[11px] text-gray-500">schema/提示词升级后使用</span></span>
              </label>
              <div v-if="form.mode === 'rebuild'" class="ml-1 pl-3 border-l-2 border-indigo-100 space-y-2">
                <label class="flex items-start gap-2 text-sm cursor-pointer">
                  <input type="radio" class="mt-0.5 accent-indigo-600" value="keep" v-model="form.cache_policy" />
                  <span>保留抽取缓存<span class="block text-[11px] text-gray-500">未变块 0 计费</span></span>
                </label>
                <label class="flex items-start gap-2 text-sm cursor-pointer">
                  <input type="radio" class="mt-0.5 accent-indigo-600" value="clear" v-model="form.cache_policy" />
                  <span>一并清空<span class="block text-[11px] text-gray-500">提示词已变时选此项</span></span>
                </label>
              </div>
            </div>
          </div>
        </div>

        <!-- 右：抽取类型（词表 = graph_schema_type：全局预设 ⊕ 本库覆盖，P0-10） -->
        <div class="space-y-4 lg:border-l lg:border-gray-100 lg:pl-6">
          <div class="flex items-center justify-between">
            <h5 class="text-sm font-semibold text-gray-700 flex items-center gap-2">
              <span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center">2</span>
              抽取内容与配置
            </h5>
            <button class="text-xs text-indigo-600 hover:text-indigo-800 hover:underline" @click="applyDefaults">恢复默认</button>
          </div>

          <div>
            <label class="block text-xs font-semibold text-gray-500 mb-1.5">
              实体类型（本次注入 {{ entTags.length }} 类）
            </label>
            <div class="border border-gray-300 rounded-md p-2 flex flex-wrap gap-1.5 focus-within:ring-1 focus-within:ring-indigo-500 focus-within:border-indigo-500">
              <span
                v-for="t in entTags"
                :key="`e-${t}`"
                class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-semibold border"
                :class="lockedEntSet.has(t) ? 'bg-gray-100 text-gray-600 border-gray-200' : 'bg-indigo-50 text-indigo-700 border-indigo-100'"
                :title="termTitle('entity', t)"
              >
                {{ t }}
                <span v-if="lockedEntSet.has(t)" class="text-[10px] font-normal text-gray-400" title="词表已启用，构建时必注入">词表</span>
                <button v-else type="button" class="text-gray-400 hover:text-red-600" @click="removeTag('ent', t)">✕</button>
              </span>
              <input
                v-model="entInput"
                class="flex-1 min-w-[90px] border-none outline-none text-sm bg-transparent"
                placeholder="输入实体类型后回车"
                @keydown.enter.prevent="addTag('ent')"
              />
            </div>
            <!-- 领域包勾选（graph_schema_type 停用词条，勾选后仅本次构建生效） -->
            <div class="mt-2 border border-gray-200 rounded-md overflow-hidden">
              <div class="flex flex-wrap gap-1.5 p-1.5">
                <button
                  v-for="grp in entPackGroups"
                  :key="grp.pack"
                  type="button"
                  class="px-2 py-0.5 rounded-md text-[11px] font-medium border transition-colors"
                  :class="entPackOpen === grp.pack ? 'bg-indigo-600 text-white border-indigo-600' : packChipClass(grp)"
                  @click="entPackOpen = entPackOpen === grp.pack ? '' : grp.pack"
                >
                  {{ packLabel(grp.pack) }}
                  <span class="text-[10px]" :class="entPackOpen === grp.pack ? 'text-indigo-100' : 'text-gray-400'">{{ grp.checked }}/{{ grp.terms.length }}</span>
                </button>
              </div>
              <div v-if="entPackOpen" class="border-t border-gray-100 bg-gray-50/60 px-2 py-2">
                <div class="flex flex-wrap gap-x-3 gap-y-1">
                  <label
                    v-for="term in entPackGroups.find((g) => g.pack === entPackOpen)?.terms ?? []"
                    :key="term.label"
                    class="inline-flex items-center gap-1 text-xs cursor-pointer"
                    :class="term.locked ? 'cursor-default' : ''"
                    :title="term.description || ''"
                  >
                    <input
                      type="checkbox"
                      class="accent-indigo-600"
                      :checked="lockedEntSet.has(term.label) || entTags.includes(term.label)"
                      :disabled="term.locked"
                      @change="togglePackTerm('ent', term.label)"
                    />
                    <span :class="term.locked ? 'text-gray-400' : 'text-gray-700'">{{ term.label }}</span>
                  </label>
                </div>
                <div class="flex items-center gap-2.5 mt-1.5 text-[11px]">
                  <button type="button" class="text-indigo-600 hover:underline" @click="setPackTerms('ent', true)">全选</button>
                  <button type="button" class="text-gray-500 hover:underline" @click="setPackTerms('ent', false)">清空</button>
                  <span class="text-gray-300">勾选仅对本次构建生效</span>
                </div>
              </div>
            </div>
          </div>

          <div>
            <label class="block text-xs font-semibold text-gray-500 mb-1.5">
              关系引导词（本次注入 {{ relTags.length }} 项）
            </label>
            <div class="border border-gray-300 rounded-md p-2 flex flex-wrap gap-1.5 focus-within:ring-1 focus-within:ring-indigo-500 focus-within:border-indigo-500">
              <span
                v-for="t in relTags"
                :key="`r-${t}`"
                class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-semibold border"
                :class="lockedRelSet.has(t) ? 'bg-gray-100 text-gray-600 border-gray-200' : 'bg-indigo-50 text-indigo-700 border-indigo-100'"
                :title="termTitle('relation', t)"
              >
                {{ t }}
                <span v-if="lockedRelSet.has(t)" class="text-[10px] font-normal text-gray-400" title="词表已启用，构建时必注入">词表</span>
                <button v-else type="button" class="text-gray-400 hover:text-red-600" @click="removeTag('rel', t)">✕</button>
              </span>
              <input
                v-model="relInput"
                class="flex-1 min-w-[90px] border-none outline-none text-sm bg-transparent"
                placeholder="输入关系引导词后回车"
                @keydown.enter.prevent="addTag('rel')"
              />
            </div>
            <div class="mt-2 border border-gray-200 rounded-md overflow-hidden">
              <div class="flex flex-wrap gap-1.5 p-1.5">
                <button
                  v-for="grp in relPackGroups"
                  :key="grp.pack"
                  type="button"
                  class="px-2 py-0.5 rounded-md text-[11px] font-medium border transition-colors"
                  :class="relPackOpen === grp.pack ? 'bg-indigo-600 text-white border-indigo-600' : packChipClass(grp)"
                  @click="relPackOpen = relPackOpen === grp.pack ? '' : grp.pack"
                >
                  {{ packLabel(grp.pack) }}
                  <span class="text-[10px]" :class="relPackOpen === grp.pack ? 'text-indigo-100' : 'text-gray-400'">{{ grp.checked }}/{{ grp.terms.length }}</span>
                </button>
              </div>
              <div v-if="relPackOpen" class="border-t border-gray-100 bg-gray-50/60 px-2 py-2">
                <div class="flex flex-wrap gap-x-3 gap-y-1">
                  <label
                    v-for="term in relPackGroups.find((g) => g.pack === relPackOpen)?.terms ?? []"
                    :key="term.label"
                    class="inline-flex items-center gap-1 text-xs cursor-pointer"
                    :class="term.locked ? 'cursor-default' : ''"
                    :title="term.description || ''"
                  >
                    <input
                      type="checkbox"
                      class="accent-indigo-600"
                      :checked="lockedRelSet.has(term.label) || relTags.includes(term.label)"
                      :disabled="term.locked"
                      @change="togglePackTerm('rel', term.label)"
                    />
                    <span :class="term.locked ? 'text-gray-400' : 'text-gray-700'">{{ term.label }}</span>
                  </label>
                </div>
                <div class="flex items-center gap-2.5 mt-1.5 text-[11px]">
                  <button type="button" class="text-indigo-600 hover:underline" @click="setPackTerms('rel', true)">全选</button>
                  <button type="button" class="text-gray-500 hover:underline" @click="setPackTerms('rel', false)">清空</button>
                  <span class="text-gray-300">勾选仅对本次构建生效</span>
                </div>
              </div>
            </div>
          </div>

          <label
            v-if="newPackPicks.length"
            class="flex items-start gap-2 text-xs text-gray-600 bg-indigo-50/60 border border-indigo-100 rounded-md px-2.5 py-2 cursor-pointer"
          >
            <input v-model="persistPackPicks" type="checkbox" class="mt-0.5 accent-indigo-600" />
            <span>记住勾选：把 {{ newPackPicks.length }} 个词条写入「{{ targetCollection }}」词表覆盖，下次构建默认勾选</span>
          </label>

          <p class="text-[11px] text-gray-400 leading-4">
            灰色 = 词表已启用（构建必注入，可在<router-link to="/pipeline/graph-schema" class="text-indigo-600 hover:underline">图谱词表</router-link>页管理）；蓝色 = 本次勾选 / 手输。
            类型表越长 LLM 分类精度越低，建议实体 10~12 类封顶；「位于 / 属于」是防孤儿的关键引导词。
          </p>
        </div>
      </div>

      <template #footer>
        <div class="flex items-center justify-between w-full gap-3">
          <span class="text-xs text-gray-500" v-html="costLine"></span>
          <div class="flex items-center gap-3">
            <button
              class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
              @click="dialogOpen = false"
            >
              取消
            </button>
            <button
              class="px-4 py-2 text-sm font-medium text-indigo-700 bg-indigo-50 border border-indigo-200 rounded-lg hover:bg-indigo-100 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              :disabled="!canSubmit"
              @click="openDryRunConfirm"
            >
              试运行
            </button>
            <button class="btn btn-primary" :disabled="!canSubmit" @click="submitBuild(false)">
              {{ form.mode === 'rebuild' ? '清空重建' : '开始构建' }}
            </button>
          </div>
        </div>
      </template>
    </Dialog>

    <!-- 试运行确认：抽样方式在此选择；窗口合并策略透出确认 -->
    <Dialog v-model:visible="dryRunConfirmVisible" title="确认试运行" width="max-w-lg">
      <div class="space-y-4 text-sm">
        <div class="bg-gray-50 border border-gray-200 rounded-lg p-3 space-y-1.5">
          <div class="flex justify-between"><span class="text-gray-500">目标知识库</span><span class="font-medium">{{ targetCollection }}</span></div>
          <div class="flex justify-between"><span class="text-gray-500">切块产物</span><span class="font-medium">{{ pickedItems.length }} 份 · {{ pickedChunks.toLocaleString() }} 块</span></div>
          <div class="flex justify-between"><span class="text-gray-500">窗口合并</span><span class="font-medium">{{ windowStrategyLabel }}</span></div>
          <div class="flex justify-between"><span class="text-gray-500">预计抽样</span><span class="font-medium">{{ dryRunWindowCount.toLocaleString() }} 窗 · 真实调用 LLM 计费</span></div>
        </div>

        <div class="space-y-2">
          <p class="text-sm font-semibold text-gray-800">抽样方式</p>
          <label class="flex items-start gap-2 text-sm cursor-pointer">
            <input type="radio" class="mt-0.5 accent-indigo-600" value="head" v-model="dryRunSample" />
            <span>前 10 窗<span class="block text-[11px] text-gray-500">快速验证</span></span>
          </label>
          <label class="flex items-start gap-2 text-sm cursor-pointer">
            <input type="radio" class="mt-0.5 accent-indigo-600" value="evenly" v-model="dryRunSample" />
            <span>等距抽样 10 窗<span class="block text-[11px] text-gray-500">头/中/尾各取，验证更可靠</span></span>
          </label>
        </div>

        <p class="text-xs text-gray-500 border-t border-gray-100 pt-2">
          试运行只抽不写图、不登记产物、不写构建状态，产出报价与样例文件；结果用于人工确认后正式构建。
        </p>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <button class="btn btn-ghost" @click="dryRunConfirmVisible = false">取消</button>
          <button class="btn btn-primary" @click="confirmDryRun">开始试运行</button>
        </div>
      </template>
    </Dialog>

    <Dialog v-model:visible="historyDialogVisible" title="构建历史" width="max-w-7xl">
      <div class="flex items-center justify-between mb-3">
        <p class="text-xs text-gray-500">仅显示图谱构建 / 社区构建任务</p>
        <button type="button" class="text-xs text-indigo-600 hover:underline" @click="loadHistory">刷新</button>
      </div>
      <div v-if="historyLoading && historyJobs.length === 0" class="text-sm text-gray-400 py-8 text-center">加载中...</div>
      <div v-else-if="historyTotal === 0" class="text-sm text-gray-400 py-8 text-center">暂无构建历史</div>
      <div v-else class="max-h-[60vh] overflow-auto">
        <table class="w-full border-collapse text-sm">
          <thead class="sticky top-0 bg-white z-[1]">
            <tr class="text-xs text-gray-500">
              <th class="text-left py-2 px-2 border-b border-gray-100 font-semibold whitespace-nowrap">任务 ID</th>
              <th class="text-left py-2 px-2 border-b border-gray-100 font-semibold">状态</th>
              <th class="text-left py-2 px-2 border-b border-gray-100 font-semibold">知识库 / 标签</th>
              <th class="text-left py-2 px-2 border-b border-gray-100 font-semibold">进度</th>
              <th class="text-left py-2 px-2 border-b border-gray-100 font-semibold whitespace-nowrap">创建时间</th>
              <th class="text-left py-2 px-2 border-b border-gray-100 font-semibold">错误信息</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="job in historyJobs" :key="job.id" class="hover:bg-gray-50 align-top">
              <td class="py-2 px-2 border-b border-gray-100 font-mono text-[11px] text-gray-700">{{ job.id }}</td>
              <td class="py-2 px-2 border-b border-gray-100">
                <span class="inline-flex px-2 py-0.5 rounded-full text-[11px] font-semibold border whitespace-nowrap" :class="historyStatusClass(job.status)">
                  {{ historyStatusLabel(job.status) }}
                </span>
              </td>
              <td class="py-2 px-2 border-b border-gray-100 text-xs">{{ job.label || "-" }}</td>
              <td class="py-2 px-2 border-b border-gray-100 text-xs">
                {{ job.progress?.message || "-" }}
                <span v-if="typeof job.progress?.value === 'number'" class="text-gray-400">({{ job.progress.value }}%)</span>
              </td>
              <td class="py-2 px-2 border-b border-gray-100 text-xs whitespace-nowrap">{{ formatTime(job.created_at) }}</td>
              <td class="py-2 px-2 border-b border-gray-100 text-xs text-red-600 max-w-[380px]">
                <div
                  class="truncate cursor-help"
                  @mouseenter="showErrorTip($event, job.error || '')"
                  @mouseleave="hideErrorTip"
                >{{ job.error || "-" }}</div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <!-- 分页（服务端分页查询） -->
      <div v-if="historyTotal > 0" class="flex items-center justify-between pt-3 mt-1 border-t border-gray-100">
        <span class="text-xs text-gray-400">共 {{ historyTotal }} 条任务 · 每页 {{ historyPageSize }} 条</span>
        <span class="flex gap-1">
          <button class="min-w-[28px] h-7 inline-flex items-center justify-center border border-gray-200 rounded-md bg-white text-sm text-gray-500 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed" :disabled="historyPage <= 1 || historyLoading" @click="historyGo(historyPage - 1)">‹</button>
          <button
            v-for="p in historyPageButtons"
            :key="p"
            class="min-w-[28px] h-7 inline-flex items-center justify-center border rounded-md text-sm"
            :class="p === historyPage ? 'bg-indigo-600 border-indigo-600 text-white' : 'bg-white border-gray-200 text-gray-500 hover:bg-gray-50'"
            :disabled="historyLoading"
            @click="historyGo(p)"
          >
            {{ p }}
          </button>
          <button class="min-w-[28px] h-7 inline-flex items-center justify-center border border-gray-200 rounded-md bg-white text-sm text-gray-500 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed" :disabled="historyPage >= historyTotalPages || historyLoading" @click="historyGo(historyPage + 1)">›</button>
        </span>
      </div>
      <!-- 错误信息完整内容悬浮：fixed 定位贴单元格上方，不受弹窗滚动容器裁剪 -->
      <div
        v-if="errorTip.show && errorTip.text"
        class="fixed z-[300] w-[420px] max-w-[60vw] overflow-y-auto rounded-md bg-gray-900 px-3 py-2 text-left text-xs leading-5 text-gray-50 shadow-lg whitespace-pre-wrap break-all"
        :style="{ right: errorTip.right + 'px', bottom: errorTip.bottom + 'px', maxHeight: errorTip.maxHeight + 'px' }"
      >
        {{ errorTip.text }}
      </div>
      <template #footer>
        <div class="flex items-center justify-end w-full">
          <button class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors" @click="historyDialogVisible = false">关闭</button>
        </div>
      </template>
    </Dialog>

    <!-- BuildState 明细：图内 :BuildState 节点可视化 -->
    <Dialog v-model:visible="buildStateDialogVisible" title="图内 BuildState 明细" width="max-w-5xl">
      <p class="text-xs text-gray-500 mb-3">
        图内 <code class="px-1 py-0.5 bg-gray-100 rounded">:BuildState</code> 节点：
        内容哈希 / schema 版本 / 计数 / 构建时间。事实源是图数据本身，BuildState 仅作增量缓存与报告。
      </p>
      <div v-if="!buildStates.length" class="text-sm text-gray-400 py-8 text-center">
        当前没有任何 :BuildState 节点（还没有构建过任何知识库）
      </div>
      <div v-else class="max-h-[60vh] overflow-auto">
        <table class="w-full border-collapse text-sm">
          <thead class="sticky top-0 bg-white z-[1]">
            <tr class="text-xs text-gray-500">
              <th class="text-left py-2 px-2 border-b border-gray-100 font-semibold">知识库</th>
              <th class="text-left py-2 px-2 border-b border-gray-100 font-semibold">文档</th>
              <th class="text-left py-2 px-2 border-b border-gray-100 font-semibold">schema 版本</th>
              <th class="text-left py-2 px-2 border-b border-gray-100 font-semibold">content_hash</th>
              <th class="text-right py-2 px-2 border-b border-gray-100 font-semibold">块</th>
              <th class="text-right py-2 px-2 border-b border-gray-100 font-semibold">实体 / 关系</th>
              <th class="text-left py-2 px-2 border-b border-gray-100 font-semibold">构建时间</th>
              <th class="text-center py-2 px-2 border-b border-gray-100 font-semibold">有效</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="s in buildStates" :key="(s.graph_id || '') + '/' + (s.doc_key || '')" class="hover:bg-gray-50">
              <td class="py-2 px-2 border-b border-gray-50">{{ s.graph_id || '—' }}</td>
              <td class="py-2 px-2 border-b border-gray-50 max-w-[240px] truncate" :title="s.doc_key">{{ s.doc_key || '—' }}</td>
              <td class="py-2 px-2 border-b border-gray-50 font-mono text-xs" :title="s.schema_version">{{ shortHash(s.schema_version) }}</td>
              <td class="py-2 px-2 border-b border-gray-50 font-mono text-xs" :title="s.content_hash">{{ shortHash(s.content_hash) }}</td>
              <td class="py-2 px-2 border-b border-gray-50 text-right font-mono">{{ (s.windows_total ?? 0).toLocaleString() }}</td>
              <td class="py-2 px-2 border-b border-gray-50 text-right font-mono">{{ (s.entity_count ?? 0).toLocaleString() }} / {{ (s.relation_count ?? 0).toLocaleString() }}</td>
              <td class="py-2 px-2 border-b border-gray-50 text-xs text-gray-500">{{ formatTime(s.built_at) }}</td>
              <td class="py-2 px-2 border-b border-gray-50 text-center">
                <span :class="s.valid ? 'text-emerald-600 font-bold' : 'text-red-600 font-bold'">{{ s.valid ? '✓' : '✗' }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <template #footer>
        <span class="text-xs text-gray-400">共 {{ buildStates.length }} 个节点</span>
      </template>
    </Dialog>

    <!-- 社区构建（G3）：既有图谱 → Leiden 层次化社区 → 多级摘要 → 双向量化 -->
    <Dialog v-model:visible="communityOpen" title="构建社区" width="max-w-xl">
      <div class="space-y-4">
        <div
          v-if="communityStage"
          class="flex items-center gap-2 flex-wrap rounded-lg border px-3 py-2"
          :class="stageBadge(communityStage.status).cls"
        >
          <span class="text-xs font-semibold">社区：{{ stageBadge(communityStage.status).label }}</span>
          <span v-if="communityStageText" class="text-xs opacity-80">{{ communityStageText }}</span>
          <span v-for="r in communityStage.reasons" :key="r" class="text-xs opacity-70">· {{ r }}</span>
        </div>
        <div v-else-if="communityForm.collection" class="rounded-lg border border-gray-200 bg-gray-50 px-3 py-2 text-xs text-gray-500">
          社区：未构建
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">目标知识库</label>
          <select v-model="communityForm.collection" class="input w-full">
            <option value="" disabled>选择知识库（须已完成图谱构建）</option>
            <option v-for="c in communityCollections" :key="c" :value="c">{{ c }}</option>
          </select>
          <p class="mt-1 text-xs text-gray-400">社区构建作用于整库图谱（graph_id = 知识库），不选产物；构建后 global / graph 检索模式的 graph_global 路径可用。</p>
        </div>
        <!-- 醒目提示：本操作会在向量库自动生成 {collection}_graphrag 独立集合 -->
        <div class="flex items-start gap-2 rounded-lg border border-orange-200 bg-orange-50 px-3 py-2.5">
          <AlertTriangle class="w-4 h-4 text-orange-500 shrink-0 mt-0.5" />
          <div class="text-xs leading-5">
            <p class="font-semibold text-orange-800">提交后将在向量库自动创建独立集合「{{ communityForm.collection || '{知识库}' }}_graphrag」</p>
            <p class="mt-0.5 text-orange-700">该集合存放实体描述与社区摘要（供 global 检索），每次构建会删除旧集合并全量重建；与原知识库的文档向量互不影响。</p>
          </div>
        </div>
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="flex items-center gap-1 text-sm font-medium text-gray-700 mb-1">
              摘要层级
              <span class="relative inline-flex cursor-help group/hint">
                <AlertCircle class="w-3.5 h-3.5 text-gray-400" />
                <span class="pointer-events-none absolute left-0 top-full z-50 mt-1.5 hidden w-60 rounded-md bg-gray-900 px-2.5 py-2 text-left text-xs font-normal leading-5 text-gray-50 shadow-lg group-hover/hint:block">
                  {{ COMMUNITY_PARAM_HINTS.levels }}
                </span>
              </span>
            </label>
            <select v-model="communityForm.summarize_levels" class="input w-full">
              <option value="top">仅顶层（最快）</option>
              <option value="top2">前两层（推荐）</option>
              <option value="all">全部层级</option>
            </select>
          </div>
          <div>
            <label class="flex items-center gap-1 text-sm font-medium text-gray-700 mb-1">
              LLM 并发
              <span class="relative inline-flex cursor-help group/hint">
                <AlertCircle class="w-3.5 h-3.5 text-gray-400" />
                <span class="pointer-events-none absolute right-0 top-full z-50 mt-1.5 hidden w-60 rounded-md bg-gray-900 px-2.5 py-2 text-left text-xs font-normal leading-5 text-gray-50 shadow-lg group-hover/hint:block">
                  {{ COMMUNITY_PARAM_HINTS.concurrency }}
                </span>
              </span>
            </label>
            <input v-model.number="communityForm.concurrency" type="number" min="1" max="32" class="input w-full" />
          </div>
          <div>
            <label class="flex items-center gap-1 text-sm font-medium text-gray-700 mb-1">
              细分阈值
              <span class="relative inline-flex cursor-help group/hint">
                <AlertCircle class="w-3.5 h-3.5 text-gray-400" />
                <span class="pointer-events-none absolute left-0 top-full z-50 mt-1.5 hidden w-60 rounded-md bg-gray-900 px-2.5 py-2 text-left text-xs font-normal leading-5 text-gray-50 shadow-lg group-hover/hint:block">
                  {{ COMMUNITY_PARAM_HINTS.maxCluster }}
                </span>
              </span>
            </label>
            <input v-model.number="communityForm.max_cluster_size" type="number" min="10" max="5000" class="input w-full" />
          </div>
          <div>
            <label class="flex items-center gap-1 text-sm font-medium text-gray-700 mb-1">
              摘要门槛
              <span class="relative inline-flex cursor-help group/hint">
                <AlertCircle class="w-3.5 h-3.5 text-gray-400" />
                <span class="pointer-events-none absolute right-0 top-full z-50 mt-1.5 hidden w-60 rounded-md bg-gray-900 px-2.5 py-2 text-left text-xs font-normal leading-5 text-gray-50 shadow-lg group-hover/hint:block">
                  {{ COMMUNITY_PARAM_HINTS.minSize }}
                </span>
              </span>
            </label>
            <input v-model.number="communityForm.min_community_size" type="number" min="1" max="1000" class="input w-full" />
          </div>
        </div>
        <p class="text-xs text-gray-400">
          重跑幂等：同图重跑只对内容变化的社区重新摘要，未变部分直接复用缓存、0 token。
        </p>
      </div>
      <template #footer>
        <button type="button" class="btn" @click="communityOpen = false">取消</button>
        <button type="button" class="btn btn-primary" :disabled="!communityForm.collection" @click="submitCommunity">
          提交社区构建
        </button>
      </template>
    </Dialog>

    <DeleteConfirmDialog
      v-model:visible="cleanupVisible"
      title="清理图谱贡献"
      :message="`将从图谱中扣减「${cleanupTarget?.doc_name ?? ''}」的全部贡献（${cleanupTarget?.graph?.build_state?.entity_count ?? 0} 实体 / ${cleanupTarget?.graph?.build_state?.relation_count ?? 0} 关系），多来源关系按来源保留。不消耗 token。`"
      @confirm="doCleanup"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { AlertCircle, AlertTriangle, History, RefreshCw } from 'lucide-vue-next'
import PageHead from '@/components/ui/PageHead.vue'
import Dialog from '@/components/ui/Dialog.vue'
import DeleteConfirmDialog from '@/components/ui/DeleteConfirmDialog.vue'
import { useResumePipelineJob } from '@/composables/useResumePipelineJob'
import { useToast } from '@/composables/useToast'
import {
  cleanupGraphDocument,
  getGraphBuildStates,
  getGraphSchema,
  getGraphSchemaDefaults,
  getGraphStatus,
  startGraphBuildStream,
  startGraphCommunityStream,
  upsertGraphSchemaType,
  type GraphBuildState,
  type GraphBuildStreamEvent,
  type GraphCommunityStageInfo,
  type GraphStageStatusMap,
  type GraphSchemaTypeItem,
  type GraphStatusItem,
} from '@/services/pipeline/graphExtractApi'
import { listPipelineJobsPaged, type PipelineJobInfo, type PipelineJobStatus } from '@/services/pipeline/pipelineJobApi'

const toast = useToast()

// ── 底表状态 ────────────────────────────────────────────────
const loading = ref(false)
const items = ref<GraphStatusItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 10
const collections = ref<string[]>([])
const statsMap = ref<Record<string, { entities: number; relations: number; docs: number }>>({})
const collectionFilter = ref('')
const stateFilter = ref('')
const selectedIds = ref<string[]>([])

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))
const pageButtons = computed(() => {
  const out: number[] = []
  const start = Math.max(1, page.value - 2)
  const end = Math.min(totalPages.value, start + 4)
  for (let i = start; i <= end; i++) out.push(i)
  return out
})

const filteredItems = computed(() =>
  stateFilter.value ? items.value.filter((i) => i.graph.state === stateFilter.value) : items.value,
)
const allVisibleSelected = computed(
  () => filteredItems.value.length > 0 && filteredItems.value.every((i) => selectedIds.value.includes(i.artifact_id)),
)

// ── 阶段标准状态（图谱 / 社区统一枚举，G3）──────────────────
const stageStatus = ref<GraphStageStatusMap | null>(null)
const STAGE_BADGE: Record<string, { label: string; cls: string }> = {
  none: { label: '未构建', cls: 'bg-gray-100 text-gray-500 border-gray-200' },
  building: { label: '构建中', cls: 'bg-indigo-50 text-indigo-700 border-indigo-200' },
  fresh: { label: '已最新', cls: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  stale: { label: '已过期', cls: 'bg-amber-50 text-amber-700 border-amber-200' },
  broken: { label: '已缺失', cls: 'bg-orange-50 text-orange-700 border-orange-200' },
  error: { label: '已失败', cls: 'bg-red-50 text-red-700 border-red-200' },
}

function stageBadge(status: string | undefined) {
  return STAGE_BADGE[status || 'none'] || STAGE_BADGE.none
}

// 任一库存在图谱（fresh/stale/building）即视为可建社区——操作区②的前置条件
const communityReady = computed(() => {
  if (!stageStatus.value) return false
  return Object.values(stageStatus.value.collections).some(
    (e) => ['fresh', 'stale', 'building'].includes(e.graph.status),
  )
})

function communityStageOf(collection: string): GraphCommunityStageInfo | null {
  if (!collection || !stageStatus.value) return null
  return stageStatus.value.collections[collection]?.community ?? null
}

function communityStatsText(collection: string): string {
  const s = communityStageOf(collection)?.stats
  if (!s) return ''
  const parts: string[] = []
  if (s.communities != null) parts.push(`${s.communities} 社区`)
  if (s.summarized != null) parts.push(`${s.summarized} 摘要`)
  if (s.vector_rows != null) parts.push(`${s.vector_rows} 向量`)
  return parts.join(' · ')
}

function communityTitle(collection: string): string {
  const stage = communityStageOf(collection)
  if (!stage) return '社区：未构建'
  const lines = [`社区：${stageBadge(stage.status).label}`]
  const s = stage.stats
  if (s) {
    lines.push(
      `社区 ${s.communities ?? '—'} · 摘要 ${s.summarized ?? '—'} · 向量 ${s.vector_rows ?? '—'} 行`,
    )
    if (s.built_at) lines.push(`构建于 ${s.built_at.replace('T', ' ')}`)
    if (s.entity_count != null) {
      lines.push(`图谱快照：${s.entity_count} 实体 / ${s.relation_count ?? '—'} 关系`)
    }
  }
  if (stage.reasons.length) lines.push(...stage.reasons)
  return lines.join('\n')
}

const communityStage = computed<GraphCommunityStageInfo | null>(() => {
  const name = communityForm.collection || collectionFilter.value
  if (!name || !stageStatus.value) return null
  return stageStatus.value.collections[name]?.community ?? null
})

const communityStageText = computed(() => {
  const stage = communityStage.value
  if (!stage) return ''
  const parts: string[] = []
  const s = stage.stats
  if (s) {
    if (s.communities != null) parts.push(`${s.communities} 社区`)
    if (s.summarized != null) parts.push(`${s.summarized} 摘要`)
    if (s.vector_rows != null) parts.push(`${s.vector_rows} 向量行`)
    if (s.built_at) parts.push(`构建于 ${s.built_at.replace('T', ' ')}`)
  }
  return parts.join(' · ')
})

const selectedStagesLine = computed(() => {
  if (!stageStatus.value) return ''
  const name = collectionFilter.value
  if (name) {
    const entry = stageStatus.value.collections[name]
    if (!entry) return ''
    const g = stageBadge(entry.graph.status).label
    const c = stageBadge(entry.community.status).label
    return `图谱：<b>${g}</b> · 社区：<b>${c}</b>`
  }
  const entries = Object.values(stageStatus.value.collections)
  if (!entries.length) return ''
  const count = (s: string) => entries.filter((e) => e.community.status === s).length
  const parts: string[] = []
  const fresh = count('fresh')
  const stale = count('stale')
  const noneCount = count('none')
  if (fresh) parts.push(`${fresh} 库社区最新`)
  if (stale) parts.push(`${stale} 库社区已过期`)
  if (noneCount) parts.push(`${noneCount} 库未建社区`)
  return `社区构建：${parts.join(' · ') || '—'}`
})

const statsLine = computed(() => {
  const name = collectionFilter.value
  if (!name) {
    const entries = Object.entries(statsMap.value)
    if (!entries.length) return ''
    const agg = entries.reduce(
      (acc, [, s]) => ({ e: acc.e + s.entities, r: acc.r + s.relations, d: acc.d + s.docs }),
      { e: 0, r: 0, d: 0 },
    )
    return `全部图谱：<b>${agg.e.toLocaleString()}</b> 实体 · <b>${agg.r.toLocaleString()}</b> 关系 · <b>${agg.d}</b> 文档已建图`
  }
  const s = statsMap.value[name]
  if (!s) return ''
  return `${name} 图谱：<b>${s.entities.toLocaleString()}</b> 实体 · <b>${s.relations.toLocaleString()}</b> 关系 · <b>${s.docs}</b> 文档已建图`
})

// ── BuildState 可视化 ───────────────────────────────────────
const buildStatesSummary = ref<{
  total: number
  valid: number
  by_collection: Record<string, number>
  by_schema_version: Record<string, number>
} | null>(null)
const buildStates = ref<GraphBuildState[]>([])
const buildStateDialogVisible = ref(false)

const historyDialogVisible = ref(false)
const historyLoading = ref(false)
const historyJobs = ref<PipelineJobInfo[]>([])
const historyPage = ref(1)
const historyPageSize = 10
const historyTotal = ref(0)
const historyTotalPages = computed(() => Math.max(1, Math.ceil(historyTotal.value / historyPageSize)))
const historyPageButtons = computed(() => {
  const out: number[] = []
  const start = Math.max(1, historyPage.value - 2)
  const end = Math.min(historyTotalPages.value, start + 4)
  for (let i = start; i <= end; i++) out.push(i)
  return out
})

// 错误信息完整内容悬浮：fixed 定位 + 贴单元格上方（上方空间必大于下方），
// 不受弹窗滚动容器 overflow 裁剪；高度上限取悬浮行上方的可用空间
const errorTip = reactive({ show: false, text: '', right: 0, bottom: 0, maxHeight: 0 })

function showErrorTip(e: MouseEvent, text: string) {
  if (!text) return
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
  errorTip.text = text
  errorTip.right = Math.max(8, window.innerWidth - r.right)
  errorTip.bottom = window.innerHeight - r.top + 6
  errorTip.maxHeight = Math.max(120, r.top - 14)
  errorTip.show = true
}

function hideErrorTip() {
  errorTip.show = false
}

const HISTORY_STATUS_MAP: Record<PipelineJobStatus, { label: string; cls: string }> = {
  queued: { label: String.fromCharCode(0x6392, 0x961f, 0x4e2d), cls: 'bg-gray-100 text-gray-600 border-gray-200' },
  running: { label: String.fromCharCode(0x8fd0, 0x884c, 0x4e2d), cls: 'bg-indigo-50 text-indigo-700 border-indigo-100' },
  done: { label: String.fromCharCode(0x5df2, 0x5b8c, 0x6210), cls: 'bg-emerald-50 text-emerald-700 border-emerald-100' },
  error: { label: String.fromCharCode(0x5931, 0x8d25), cls: 'bg-red-50 text-red-700 border-red-100' },
}

function historyStatusLabel(status: PipelineJobStatus) {
  return HISTORY_STATUS_MAP[status].label
}

function historyStatusClass(status: PipelineJobStatus) {
  return HISTORY_STATUS_MAP[status].cls
}

async function loadHistory() {
  historyLoading.value = true
  errorTip.show = false
  try {
    const data = await listPipelineJobsPaged({
      job_types: ['graph', 'graph_community'],
      page: historyPage.value,
      page_size: historyPageSize,
    })
    historyJobs.value = data.items
    historyTotal.value = data.total
  } catch (e) {
    const msg = e instanceof Error ? e.message : '加载构建历史失败'
    toast.error(msg)
  } finally {
    historyLoading.value = false
  }
}

function historyGo(p: number) {
  const target = Math.min(Math.max(1, p), historyTotalPages.value)
  if (target === historyPage.value) return
  historyPage.value = target
  loadHistory()
}

async function openHistory() {
  historyDialogVisible.value = true
  historyPage.value = 1
  await loadHistory()
}

const buildStateLine = computed(() => {
  const s = buildStatesSummary.value
  if (!s || !s.total) return ''
  const schemas = Object.keys(s.by_schema_version || {}).length
  return `BuildState <b>${s.total}</b> 节点 · <b>${schemas}</b> 个 schema 版本`
})

async function openBuildStates() {
  buildStateDialogVisible.value = true
  try {
    const data = await getGraphBuildStates()
    buildStates.value = data.items
  } catch (e) {
    toast.error(e instanceof Error ? e.message : '加载 BuildState 明细失败')
  }
}

async function loadStatus() {
  loading.value = true
  try {
    const data = await getGraphStatus(page.value, pageSize, undefined, collectionFilter.value || undefined)
    items.value = data.items
    total.value = data.total
    collections.value = data.collections
    statsMap.value = data.stats
    buildStatesSummary.value = data.build_states ?? null
    stageStatus.value = data.stage_status ?? null
    const live = new Set(data.items.map((i) => i.artifact_id))
    selectedIds.value = selectedIds.value.filter((id) => live.has(id))
  } catch (e) {
    toast.error(e instanceof Error ? e.message : '查询图谱状态失败')
  } finally {
    loading.value = false
  }
}

function refresh() {
  loadStatus()
}

function docMeta(item: GraphStatusItem): string {
  const parts: string[] = []
  if (item.chunk_total) parts.push(`${item.chunk_total.toLocaleString()} 块`)
  if (item.chunk_code) parts.push(item.chunk_code)
  if (item.created_at) parts.push(formatTime(item.created_at)!)
  if (item.graph.state === 'changed') parts.push('内容较上次构建变更')
  if (item.graph.state === 'missing') parts.push('台账有记录但图中无贡献')
  if (item.graph.state === 'vanished') parts.push('产物文件已删除')
  return parts.join(' · ')
}

// ── 状态徽标 ────────────────────────────────────────────────
const STATE_LABEL: Record<string, string> = {
  unbuilt: '未构建',
  unchanged: '已最新',
  changed: '已过期',
  missing: '已缺失',
  vanished: '已缺失',
  vanished_artifact: '已缺失',
  orphan: '已残留',
}
// 徽标短标签对应的长语义（悬浮提示）
const STATE_TITLE: Record<string, string> = {
  unbuilt: '从未构建图谱',
  unchanged: '已构建且内容未变（最新）',
  changed: '切块内容已变更，待重抽',
  missing: '图谱缺失，待重建',
  vanished: '产物已删除，待清理',
  vanished_artifact: '产物文件缺失',
  orphan: '图内有贡献、产物已消失（残留）',
}
function stateLabel(state: string): string {
  return STATE_LABEL[state] ?? state
}
function stateTitle(state: string): string {
  return STATE_TITLE[state] ?? state
}
function stateBadgeClass(state: string): string {
  switch (state) {
    case 'unchanged':
      return 'bg-emerald-50 text-emerald-700 border-emerald-100'
    case 'changed':
      return 'bg-amber-50 text-amber-700 border-amber-100'
    case 'missing':
    case 'vanished':
    case 'vanished_artifact':
    case 'orphan':
      return 'bg-red-50 text-red-700 border-red-100'
    default:
      return 'bg-gray-100 text-gray-500 border-gray-200'
  }
}
function driftTitle(drift: string): string {
  return drift === 'missing'
    ? 'BuildState 记录有贡献但图里没有——图可能被手动清空，建议清空重建'
    : 'BuildState 计数与图实数不一致——图可能被手动改动，建议重抽对齐'
}
/** 贡献列：优先图实数（事实源）；未建图但台账有效时退回台账；否则空。 */
function graphContribution(item: GraphStatusItem): { value: number; label: string } | null {
  const live = item.graph.live_entities
  if (live != null && !(item.graph.state === 'unbuilt' && live === 0)) {
    return { value: live, label: '图实体' }
  }
  if (item.graph.build_state_valid && item.graph.build_state) {
    return { value: item.graph.build_state.entity_count ?? 0, label: 'BuildState' }
  }
  return null
}

function shortHash(v?: string | null): string {
  if (!v) return '—'
  return v.length > 12 ? v.slice(0, 12) + '…' : v
}
function rowAction(item: GraphStatusItem): string {
  switch (item.graph.state) {
    case 'unbuilt':
      return '构建'
    case 'changed':
      return '更新'
    case 'missing':
      return '重建'
    default:
      return '重抽'
  }
}

function formatTime(value?: string | null): string {
  if (!value) return '—'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return value
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function toggleSelectAll(e: Event) {
  const checked = (e.target as HTMLInputElement).checked
  const ids = filteredItems.value.map((i) => i.artifact_id)
  if (checked) selectedIds.value = [...new Set([...selectedIds.value, ...ids])]
  else selectedIds.value = selectedIds.value.filter((id) => !ids.includes(id))
}

// ── 抽取类型（兜底默认值来自后端本体 ontology；运行时事实源是词表）──
const defaultEnt = ref<string[]>([])
const defaultRel = ref<string[]>([])
let defaultsLoaded = false

async function loadDefaults() {
  if (defaultsLoaded) return
  try {
    const d = await getGraphSchemaDefaults()
    defaultEnt.value = d.entity_types
    defaultRel.value = d.relation_types
    if (!entTags.value.length) entTags.value = [...d.entity_types]
    if (!relTags.value.length) relTags.value = [...d.relation_types]
    defaultsLoaded = true
  } catch (e) {
    toast.error(e instanceof Error ? e.message : '加载默认类型失败')
  }
}

// ── 词表（graph_schema_type）：全局预设 ⊕ 本库稀疏覆盖（P0-10）──
const schemaItems = ref<GraphSchemaTypeItem[]>([])

/** 已启用词条（required ∪ enabled ⊕ 本库覆盖）：后端构建必注入，弹窗内锁定不可删。 */
function lockedLabels(kind: 'entity' | 'relation'): string[] {
  if (!schemaItems.value.length) return kind === 'entity' ? [...defaultEnt.value] : [...defaultRel.value]
  const scope = targetCollection.value.trim()
  const globals = schemaItems.value.filter((i) => (i.collection_name || '') === '' && i.kind === kind)
  const overrides = new Map(
    schemaItems.value
      .filter((i) => scope && (i.collection_name || '') === scope && i.kind === kind)
      .map((i) => [i.label, i] as const),
  )
  const chosen = new Set<string>()
  for (const g of globals) if (g.required || g.enabled) chosen.add(g.label)
  for (const [label, o] of overrides) {
    if (o.enabled) chosen.add(label)
    else chosen.delete(label)
  }
  return [...chosen]
}

async function loadSchemaForCollection() {
  try {
    schemaItems.value = await getGraphSchema(targetCollection.value.trim() || undefined)
  } catch {
    schemaItems.value = []
  }
  const ent = lockedLabels('entity')
  const rel = lockedLabels('relation')
  if (ent.length || rel.length) {
    entTags.value = ent
    relTags.value = rel
  } else if (!entTags.value.length) {
    applyDefaults()
  }
}

// ── 构建弹窗 ────────────────────────────────────────────────
const dialogOpen = ref(false)
const targetCollection = ref('')
const entTags = ref<string[]>([])
const relTags = ref<string[]>([])
const entInput = ref('')
const relInput = ref('')
const form = reactive({
  dry_run_sample: 'head' as 'head' | 'evenly',
  mode: 'incremental' as 'incremental' | 'rebuild',
  cache_policy: 'keep' as 'keep' | 'clear',
  window_size: 1,
  window_overlap: 0,
})

// ── 试运行确认弹窗（抽样方式在此选择，窗口合并策略透出确认）──
const dryRunConfirmVisible = ref(false)
const dryRunSample = ref<'head' | 'evenly'>('head')
const pickedChunks = computed(() => pickedItems.value.reduce((s, a) => s + (a.chunk_total || 0), 0))
const windowStrategyLabel = computed(() =>
  form.window_size > 1
    ? `${form.window_size} 块一窗 · 重叠 ${form.window_overlap} 块`
    : '一块一窗（默认）',
)
const dryRunWindowCount = computed(() => {
  const windows = form.window_size > 1
    ? Math.ceil(pickedChunks.value / Math.max(1, form.window_size - form.window_overlap))
    : pickedChunks.value
  return Math.min(windows, 10)
})

function openDryRunConfirm() {
  dryRunSample.value = form.dry_run_sample
  dryRunConfirmVisible.value = true
}

function confirmDryRun() {
  form.dry_run_sample = dryRunSample.value
  dryRunConfirmVisible.value = false
  submitBuild(true)
}

const dialogArtifacts = computed(() => items.value.filter((i) => i.file_alive))
const pickedItems = computed(() =>
  dialogArtifacts.value.filter((a) => selectedIds.value.includes(a.artifact_id)),
)

const pickMeta = computed(() => {
  const n = pickedItems.value.length
  if (!n) return '未选'
  const chunks = pickedItems.value.reduce((s, a) => s + (a.chunk_total || 0), 0)
  return `已选 ${n} 份 · ${chunks.toLocaleString()} 块`
})

const costLine = computed(() => {
  const chunks = pickedItems.value.reduce((s, a) => s + (a.chunk_total || 0), 0)
  if (chunks <= 0) return '请选择切块产物'
  const windows = form.window_size > 1
    ? Math.ceil(chunks / Math.max(1, form.window_size - form.window_overlap))
    : chunks
  const sample = Math.min(windows, 10)
  const action = form.mode === 'rebuild' ? '清空重建' : '正式构建'
  return `试运行抽 <b>${sample.toLocaleString()}</b> 窗·不写图；${action} <b>${windows.toLocaleString()}</b> 窗·未变窗 0 计费`
})

function applyDefaults() {
  entTags.value = lockedLabels('entity')
  relTags.value = lockedLabels('relation')
  entPackOpen.value = ''
  relPackOpen.value = ''
  persistPackPicks.value = false
}

function addTag(kind: 'ent' | 'rel') {
  const input = kind === 'ent' ? entInput : relInput
  const tags = kind === 'ent' ? entTags : relTags
  const v = input.value.trim()
  if (v && !tags.value.includes(v)) tags.value.push(v)
  input.value = ''
}

function removeTag(kind: 'ent' | 'rel', tag: string) {
  const tags = kind === 'ent' ? entTags : relTags
  tags.value = tags.value.filter((t) => t !== tag)
}

// ── 领域包勾选（词表中停用的词条，勾选后本次构建生效）────────
interface PackTerm {
  label: string
  description?: string | null
  locked: boolean
}
interface PackGroup {
  pack: string
  terms: PackTerm[]
  checked: number
}

const PACK_LABEL: Record<string, string> = {
  base: '基础必选',
  news: '新闻',
  policy: '政策',
  legal: '法规',
  novel: '小说',
  corporate: '企业',
  tech: '科技',
  intro: '介绍',
}

function packLabel(pack: string): string {
  return PACK_LABEL[pack] ?? pack
}

const PACK_ORDER = Object.keys(PACK_LABEL)

const lockedEntSet = computed(() => new Set(lockedLabels('entity')))
const lockedRelSet = computed(() => new Set(lockedLabels('relation')))

function packGroupsFor(kind: 'entity' | 'relation', lockedSet: Set<string>, tags: string[]): PackGroup[] {
  const scope = targetCollection.value.trim()
  // 同名词条以本库覆盖行的元数据优先
  const byLabel = new Map<string, GraphSchemaTypeItem>()
  for (const i of schemaItems.value) {
    if (i.kind !== kind) continue
    if (!byLabel.has(i.label) || (scope && (i.collection_name || '') === scope)) byLabel.set(i.label, i)
  }
  const groups = new Map<string, PackTerm[]>()
  for (const row of byLabel.values()) {
    const list = groups.get(row.pack) ?? []
    list.push({ label: row.label, description: row.description, locked: lockedSet.has(row.label) })
    groups.set(row.pack, list)
  }
  for (const label of lockedSet) {
    if (!byLabel.has(label)) {
      const list = groups.get('base') ?? []
      list.push({ label, locked: true })
      groups.set('base', list)
    }
  }
  return [...groups.entries()]
    .map(([pack, terms]) => ({
      pack,
      terms: terms.sort((a, b) => Number(a.locked) - Number(b.locked) || a.label.localeCompare(b.label)),
      checked: terms.filter((t) => t.locked || tags.includes(t.label)).length,
    }))
    .sort((a, b) => PACK_ORDER.indexOf(a.pack) - PACK_ORDER.indexOf(b.pack))
}

const entPackGroups = computed(() => packGroupsFor('entity', lockedEntSet.value, entTags.value))
const relPackGroups = computed(() => packGroupsFor('relation', lockedRelSet.value, relTags.value))
const entPackOpen = ref('')
const relPackOpen = ref('')

function packChipClass(grp: PackGroup): string {
  const full = grp.checked >= grp.terms.length
  return full
    ? 'bg-indigo-50 text-indigo-700 border-indigo-200'
    : grp.checked > 0
      ? 'bg-white text-indigo-600 border-indigo-200'
      : 'bg-white text-gray-600 border-gray-200'
}

function togglePackTerm(kind: 'ent' | 'rel', label: string) {
  const locked = kind === 'ent' ? lockedEntSet : lockedRelSet
  const tags = kind === 'ent' ? entTags : relTags
  if (locked.value.has(label)) return
  if (tags.value.includes(label)) tags.value = tags.value.filter((t) => t !== label)
  else tags.value = [...tags.value, label]
}

function setPackTerms(kind: 'ent' | 'rel', on: boolean) {
  const open = kind === 'ent' ? entPackOpen.value : relPackOpen.value
  const groups = kind === 'ent' ? entPackGroups.value : relPackGroups.value
  const group = groups.find((g) => g.pack === open)
  if (!group) return
  const tags = kind === 'ent' ? entTags : relTags
  const labels = group.terms.filter((t) => !t.locked).map((t) => t.label)
  if (on) tags.value = [...new Set([...tags.value, ...labels])]
  else tags.value = tags.value.filter((t) => !labels.includes(t))
}

/** 词条 tooltip：描述 + 示例（+ 关系方向提示）。 */
function termTitle(kind: 'entity' | 'relation', label: string): string {
  const rows = schemaItems.value.filter((i) => i.kind === kind && i.label === label)
  if (!rows.length) return ''
  const scope = targetCollection.value.trim()
  const row = rows.find((i) => (i.collection_name || '') === scope) ?? rows[0]
  const parts: string[] = []
  if (row.description) parts.push(row.description)
  if (row.examples?.length) parts.push(`例：${row.examples.join('、')}`)
  if (kind === 'relation' && (row.source_hint?.length || row.target_hint?.length)) {
    parts.push(`${(row.source_hint ?? []).join('/')} → ${(row.target_hint ?? []).join('/')}`)
  }
  return parts.join('\n')
}

// ── 勾选记忆（写入本库词表覆盖）──────────────────────────────
const persistPackPicks = ref(false)

/** 本次勾选、但词表中处于停用状态的词条 → 可一键写入本库覆盖行。 */
const newPackPicks = computed(() => {
  const out: { kind: 'entity' | 'relation'; label: string; row?: GraphSchemaTypeItem }[] = []
  if (!targetCollection.value.trim()) return out
  for (const kind of ['entity', 'relation'] as const) {
    const locked = kind === 'entity' ? lockedEntSet.value : lockedRelSet.value
    const tags = kind === 'entity' ? entTags.value : relTags.value
    for (const label of tags) {
      if (locked.has(label)) continue
      const rows = schemaItems.value.filter((i) => i.kind === kind && i.label === label)
      const row = rows.find((i) => (i.collection_name || '') === targetCollection.value.trim()) ?? rows[0]
      if (row && !row.enabled) out.push({ kind, label, row })
    }
  }
  return out
})

async function persistPicks(collection: string): Promise<void> {
  if (!persistPackPicks.value || !newPackPicks.value.length) return
  const results = await Promise.allSettled(
    newPackPicks.value.map((p) =>
      upsertGraphSchemaType({
        collection_name: collection,
        kind: p.kind,
        label: p.label,
        description: p.row?.description ?? null,
        examples: p.row?.examples ?? [],
        source_hint: p.row?.source_hint ?? [],
        target_hint: p.row?.target_hint ?? [],
        pack: p.row?.pack ?? 'base',
        enabled: true,
        origin: 'user',
        sort_order: p.row?.sort_order ?? 0,
      }),
    ),
  )
  const failed = results.filter((r) => r.status === 'rejected').length
  if (failed) toast.warning(`${failed} 个词条写入词表覆盖失败，可到图谱词表页重试`)
  else toast.success(`已把 ${newPackPicks.value.length} 个词条写入「${collection}」词表覆盖`)
  persistPackPicks.value = false
}

async function openBuild(item?: GraphStatusItem) {
  if (item) {
    if (item.artifact_id && !selectedIds.value.includes(item.artifact_id)) selectedIds.value.push(item.artifact_id)
    if (item.graph.collection_name) targetCollection.value = item.graph.collection_name
  } else if (!selectedIds.value.length) {
    selectedIds.value = filteredItems.value
      .filter((i) => i.graph.state === 'unbuilt' || i.graph.state === 'changed' || i.graph.state === 'missing')
      .map((i) => i.artifact_id)
  }
  if (!targetCollection.value && collectionFilter.value) targetCollection.value = collectionFilter.value
  entPackOpen.value = ''
  relPackOpen.value = ''
  persistPackPicks.value = false
  await loadSchemaForCollection()
  form.mode = 'incremental'
  form.cache_policy = 'keep'
  dialogOpen.value = true
}

const canSubmit = computed(
  () =>
    Boolean(targetCollection.value.trim()) &&
    pickedItems.value.length > 0 &&
    !jobRunning.value &&
    form.window_overlap < form.window_size,
)

async function submitBuild(dryRun: boolean) {
  const collection = targetCollection.value.trim()
  if (!collection) {
    toast.warning('请填写目标知识库')
    return
  }
  if (form.window_overlap >= form.window_size) {
    toast.warning('窗口重叠数必须小于窗口大小')
    return
  }
  dialogOpen.value = false
  await persistPicks(collection)
  const request = {
    file_ids: pickedItems.value.map((a) => a.artifact_id),
    collection_name: collection,
    entity_types: entTags.value,
    relation_types: relTags.value,
    dry_run: dryRun,
    dry_run_sample: form.dry_run_sample,
    mode: dryRun ? ('incremental' as const) : form.mode,
    cache_policy: form.cache_policy,
    window_size: form.window_size,
    window_overlap: form.window_overlap,
  }
  for await (const event of startGraphBuildStream(request)) {
    applyStreamEvent(event)
  }
}

// ── 社区构建（G3：整库图谱 → 社区/摘要/量化）────────────────
const communityOpen = ref(false)
const communityForm = reactive({
  collection: '',
  summarize_levels: 'top2' as 'top' | 'top2' | 'all',
  max_cluster_size: 100,
  min_community_size: 5,
  concurrency: 8,
})
// 参数悬浮说明（感叹号图标）
const COMMUNITY_PARAM_HINTS = {
  levels: '社区按层级组织：顶层是大主题，下层是细分主题。决定摘要覆盖到第几层，层数越多覆盖越全，耗时与 token 越多。',
  concurrency: '同时请求 LLM 生成社区摘要的数量；调大更快，但更容易触发供应商限流。',
  maxCluster: '社区成员数超过该值时递归细分为子社区，控制社区粒度。',
  minSize: '成员数达到该值的社区才生成摘要，低于该值的社区跳过。',
}
const communityCollections = computed(() => {
  // 有图谱产物/状态的知识库即社区构建候选（collections 来自图谱状态聚合）
  const set = new Set<string>(collections.value || [])
  for (const s of buildStates.value) if (s.graph_id) set.add(s.graph_id)
  return Array.from(set).sort()
})

function openCommunity() {
  if (collectionFilter.value) communityForm.collection = collectionFilter.value
  communityOpen.value = true
}

async function submitCommunity() {
  const collection = (communityForm.collection || '').trim()
  if (!collection) {
    toast.warning('请选择目标知识库')
    return
  }
  communityOpen.value = false
  for await (const event of startGraphCommunityStream({
    collection_name: collection,
    summarize_levels: communityForm.summarize_levels,
    max_cluster_size: communityForm.max_cluster_size,
    min_community_size: communityForm.min_community_size,
    concurrency: communityForm.concurrency,
  })) {
    applyCommunityEvent(event)
  }
}

function applyCommunityEvent(event: GraphBuildStreamEvent) {
  if (event.type === 'progress') {
    jobRunning.value = true
    progressValue.value = event.value ?? 0
    progressMessage.value = event.message ?? ''
  } else if (event.type === 'done') {
    jobRunning.value = false
    progressValue.value = 100
    doneSummary.value = { ...(event as Record<string, unknown>), community: true }
    toast.success('社区构建任务完成')
    loadStatus()
  } else if (event.type === 'error') {
    jobRunning.value = false
    toast.error(event.message || '社区构建任务失败')
    loadStatus()
  }
}

// ── 清理（产物已消失 → 对账扣减，0 token）──────────────────
const cleanupVisible = ref(false)
const cleanupTarget = ref<GraphStatusItem | null>(null)

function askCleanup(item: GraphStatusItem) {
  cleanupTarget.value = item
  cleanupVisible.value = true
}

async function doCleanup() {
  const item = cleanupTarget.value
  cleanupVisible.value = false
  if (!item) return
  const collection = item.graph.collection_name || collectionFilter.value
  if (!collection) {
    toast.warning('缺少知识库信息，无法清理')
    return
  }
  // 反向对账残留（orphan）：按 doc_id 直接扣减图内贡献，不走同步计划
  if (item.graph.state === 'orphan') {
    try {
      await cleanupGraphDocument(collection, item.doc_id || '')
      toast.success('已清理图谱残留')
      loadStatus()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '清理图谱残留失败')
    }
    return
  }
  for await (const event of startGraphBuildStream({
    file_ids: [],
    collection_name: collection,
    mode: 'incremental',
  })) {
    applyStreamEvent(event)
  }
}

// ── 任务进度（横幅 / 完成摘要 / 断线恢复）──────────────────
const jobRunning = ref(false)
const progressValue = ref(0)
const progressMessage = ref('')
const doneSummary = ref<Record<string, unknown> | null>(null)

const doneSummaryPayload = computed<Record<string, unknown>>(() => {
  const d = doneSummary.value
  if (d === null) return {}
  const nested = d.result
  if (nested && typeof nested === 'object' && Array.isArray(nested) === false) {
    return { ...d, ...(nested as Record<string, unknown>) }
  }
  return d
})

const dryRunArtifact = computed(() => {
  const payload = doneSummaryPayload.value
  const paths = payload.artifact_paths
  if (Array.isArray(paths) && paths.length) return String(paths[0])
  const single = payload.artifact_path
  return typeof single === 'string' ? single : ''
})

async function copyDryRunArtifact() {
  if (dryRunArtifact.value === '') return
  try {
    await navigator.clipboard.writeText(dryRunArtifact.value)
    toast.success('样例文件路径已复制')
  } catch {
    toast.error('复制失败，请手动复制')
  }
}

function applyStreamEvent(event: GraphBuildStreamEvent) {
  if (event.type === 'progress') {
    jobRunning.value = true
    progressValue.value = event.value ?? 0
    progressMessage.value = event.message ?? ''
  } else if (event.type === 'done') {
    jobRunning.value = false
    progressValue.value = 100
    doneSummary.value = event as Record<string, unknown>
    const failed = Number(event.failed ?? 0)
    if (failed > 0) toast.warning(`${failed} 份文档构建失败，详见任务结果`)
    else toast.success('图谱构建任务完成')
    loadStatus()
  } else if (event.type === 'error') {
    jobRunning.value = false
    toast.error(event.message || '图谱构建任务失败')
    loadStatus()
  }
}

const doneSummaryText = computed(() => {
  if (doneSummary.value === null) return ''
  const d = doneSummaryPayload.value
  if (d.community) {
    const parts: string[] = []
    if (d.communities != null) parts.push(`${d.communities} 个社区`)
    if (d.summarized != null) parts.push(`${d.summarized} 份摘要`)
    const vector = d.vector as { rows?: number } | undefined
    if (vector?.rows != null) parts.push(`${vector.rows} 行向量`)
    if (d.duration_seconds != null) parts.push(`耗时 ${d.duration_seconds}s`)
    return parts.join(' · ')
  }
  const parts: string[] = []
  const items = (d.items as { doc: string; action: string; entities?: number; relations?: number; llm_tokens?: number; error?: string }[] | undefined) ?? []
  const built = items.filter((i) => i.action === 'build' || i.action === 'rebuild')
  const skipped = Number(d.skipped ?? 0)
  const cleaned = Number(d.cleaned ?? 0)
  if (built.length) {
    parts.push(
      `${built.length} 份构建（实体 +${built.reduce((s, i) => s + (i.entities ?? 0), 0)} / 关系 +${built.reduce((s, i) => s + (i.relations ?? 0), 0)}）`,
    )
    const tokens = built.reduce((s, i) => s + (i.llm_tokens ?? 0), 0)
    if (tokens) parts.push(`${(tokens / 10000).toFixed(1)}万 tokens`)
  }
  if (skipped) parts.push(`${skipped} 份未变跳过`)
  if (cleaned) parts.push(`${cleaned} 份已清理`)
  if (d.dry_run) parts.push('试运行未入图')
  return parts.join(' · ') || '无变更'
})

function applySnapshot(job: PipelineJobInfo) {
  if (job.status === 'running' || job.status === 'queued') {
    jobRunning.value = true
    progressValue.value = job.progress?.value ?? 0
    progressMessage.value = job.progress?.message ?? ''
  }
}

const { resume } = useResumePipelineJob<GraphBuildStreamEvent>('graph', applyStreamEvent, applySnapshot)
const { resume: resumeCommunity } = useResumePipelineJob<GraphBuildStreamEvent>(
  'graph_community',
  applyCommunityEvent,
  applySnapshot,
)

onMounted(() => {
  loadStatus()
  loadDefaults()
  resume()
  resumeCommunity()
})
</script>

<style scoped>
table th {
  font-size: 0.75rem;
  font-weight: 600;
  color: #6b7280;
  text-align: left;
  padding: 8px 10px;
  background: #f9fafb;
  border-bottom: 1px solid #f3f4f6;
  white-space: nowrap;
}
table td {
  padding: 9px 10px;
}
</style>

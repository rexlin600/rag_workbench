<template>
  <div class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
    <div
      class="bg-white rounded-xl shadow-2xl w-full max-w-6xl mx-4 max-h-[92vh] flex flex-col overflow-hidden"
      @click.stop
    >
      <!-- 头部 -->
      <div class="flex items-center justify-between px-5 py-3 border-b border-gray-200 bg-gray-50/70">
        <div>
          <div class="flex items-center gap-2">
            <h3 class="text-lg font-semibold text-gray-900">新建集合</h3>
            <span
              v-if="isMilvus"
              class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-blue-100 text-blue-800"
            >
              Milvus Standalone (Docker)
            </span>
            <span
              v-else-if="isDashVector"
              class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-purple-100 text-purple-800"
            >
              阿里云 DashVector (全托管)
            </span>
            <span
              v-else-if="isChroma"
              class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-emerald-100 text-emerald-800"
            >
              ChromaDB (嵌入式 / HTTP)
            </span>
          </div>
          <p class="text-xs text-gray-500 mt-1" v-if="vectorDb">
            数据库实例：<span class="font-medium text-gray-700">{{ vectorDb.provider_display_name }} / {{ vectorDb.vector_db_display_name }}</span>
            <span class="mx-1.5 text-gray-300">|</span>
            <span class="text-gray-500">{{ dbEngineDescription }}</span>
          </p>
        </div>
        <button
          class="p-1.5 text-gray-400 hover:text-gray-600 rounded-lg hover:bg-gray-100 transition-colors"
          @click="$emit('close')"
        >
          <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      <!-- 内容区：根据数据库定制 -->
      <div class="flex-1 overflow-y-auto px-5 py-3 space-y-3">

        <!-- ======================================================== -->
        <!-- 模式 1: Milvus 集合创建                                  -->
        <!-- ======================================================== -->
        <div v-if="isMilvus" class="grid grid-cols-12 gap-4">
          <!-- 左栏：基本配置、向量字段、主键、高级设置 -->
          <div class="col-span-6 space-y-3">
            <!-- 基本信息 -->
            <div class="border border-gray-200 rounded-lg p-3 bg-white space-y-2">
              <h4 class="text-sm font-semibold text-gray-900 flex items-center gap-2">
                <span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center shrink-0">1</span>
                <span>基础信息</span>
                <span class="text-xs font-normal text-gray-400">Milvus Collection</span>
              </h4>

              <div>
                <label class="block text-xs font-medium text-gray-700 mb-1">
                  集合名称 <span class="text-red-500">*</span>
                </label>
                <input
                  v-model="formData.name"
                  type="text"
                  placeholder="如：knowledge_base_v1 (以字母/下划线开头，仅含字母数字下划线)"
                  class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 font-mono"
                  :class="{ 'border-red-300': errors.name }"
                />
                <p v-if="errors.name" class="mt-1 text-xs text-red-600">{{ errors.name }}</p>
                <p v-else class="mt-1 text-[11px] text-gray-400">1~255个字符，仅限英文字母、数字和下划线</p>
              </div>

              <div>
                <label class="block text-xs font-medium text-gray-700 mb-1">集合描述</label>
                <input
                  v-model="formData.description"
                  type="text"
                  placeholder="用于说明集合业务用途（可选）"
                  class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
                />
              </div>

              <!-- 主键配置 -->
              <div class="pt-2 border-t border-gray-100">
                <label class="block text-xs font-medium text-gray-700 mb-2">主键字段 (Primary Key)</label>
                <div class="grid grid-cols-2 gap-3">
                  <div>
                    <label class="block text-[11px] text-gray-500 mb-1">主键类型</label>
                    <select
                      v-model="milvusIdType"
                      class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-xs"
                    >
                      <option value="INT64">INT64 (长整数 - 默认)</option>
                      <option value="VARCHAR">VARCHAR (字符串)</option>
                    </select>
                  </div>
                  <div>
                    <label class="block text-[11px] text-gray-500 mb-1">自动生成 ID (Auto ID)</label>
                    <div class="flex items-center h-8">
                      <label class="relative inline-flex items-center cursor-pointer">
                        <input type="checkbox" v-model="milvusAutoId" class="sr-only peer">
                        <div class="w-9 h-5 bg-gray-200 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-blue-600"></div>
                        <span class="ml-2 text-xs text-gray-700">{{ milvusAutoId ? '自动分配自增 ID' : '手动传入主键' }}</span>
                      </label>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <!-- 向量字段与索引配置 -->
            <div class="border border-gray-200 rounded-lg p-3 bg-white space-y-2">
              <h4 class="text-sm font-semibold text-gray-900 flex items-center justify-between">
                <span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center shrink-0">2</span>
                <span>向量配置</span>
                <span class="text-xs font-normal text-gray-400">字段名: vector</span>
              </h4>

              <div>
                <div class="flex items-center justify-between mb-1">
                  <label class="text-xs font-medium text-gray-700">
                    向量维度 (Dimension) <span class="text-red-500">*</span>
                  </label>
                  <span class="text-[11px] text-gray-400">范围: 1 ~ 32768</span>
                </div>
                <input
                  v-model.number="formData.dimension"
                  type="number"
                  min="1"
                  max="32768"
                  placeholder="例如：768"
                  class="w-full px-3 py-1.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 font-mono"
                  :class="{ 'border-red-300': errors.dimension }"
                />
                <div class="flex flex-wrap gap-1.5 mt-1.5">
                  <button
                    v-for="dim in [384, 512, 768, 1024, 1536, 2048]"
                    :key="dim"
                    type="button"
                    @click="formData.dimension = dim"
                    class="px-2 py-0.5 text-[11px] rounded border transition-colors"
                    :class="formData.dimension === dim ? 'bg-blue-50 text-blue-700 border-blue-300 font-medium' : 'bg-gray-50 text-gray-600 border-gray-200 hover:bg-gray-100'"
                  >
                    {{ dim }}
                  </button>
                </div>
                <p v-if="errors.dimension" class="mt-1 text-xs text-red-600">{{ errors.dimension }}</p>
              </div>

              <div class="grid grid-cols-2 gap-3 pt-1">
                <div>
                  <label class="block text-xs font-medium text-gray-700 mb-1">距离度量类型 (Metric)</label>
                  <select
                    v-model="formData.metric_type"
                    class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-xs"
                  >
                    <option value="COSINE">COSINE (余弦相似度 - 推荐)</option>
                    <option value="L2">L2 (欧几里得距离)</option>
                    <option value="IP">IP (内积)</option>
                  </select>
                </div>

                <div>
                  <label class="block text-xs font-medium text-gray-700 mb-1">向量数据类型</label>
                  <select
                    v-model="formData.vector_type"
                    class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-xs"
                  >
                    <option value="FLOAT_VECTOR">FLOAT_VECTOR (32位浮点)</option>
                    <option value="FLOAT16_VECTOR">FLOAT16_VECTOR (16位半精度)</option>
                    <option value="BFLOAT16_VECTOR">BFLOAT16_VECTOR (bfloat16)</option>
                  </select>
                </div>
              </div>

              <div>
                <label class="block text-xs font-medium text-gray-700 mb-1">索引类型 (Index Type)</label>
                <select
                  v-model="milvusIndexType"
                  class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-xs"
                >
                  <option value="AUTOINDEX">AUTOINDEX (自动构建最佳索引 - 官方推荐)</option>
                  <option value="HNSW">HNSW (图索引 - 高性能)</option>
                  <option value="IVF_FLAT">IVF_FLAT (倒排索引 - 节约内存)</option>
                  <option value="FLAT">FLAT (暴力搜索 - 精准100%召回)</option>
                </select>
              </div>

              <div class="rounded-lg border border-violet-200 bg-violet-50/60 p-3">
                <div class="flex items-start justify-between gap-3">
                  <div>
                    <p class="text-xs font-semibold text-violet-950">启用混合检索</p>
                    <p class="mt-1 text-[11px] leading-4 text-violet-800">创建 <code class="font-mono">SPARSE_FLOAT_VECTOR</code>、BM25 Function 与稀疏倒排索引，支持 BM25 + 稠密向量 RRF 召回。</p>
                    <p class="mt-1 text-[11px] text-violet-700">仅对新集合生效；创建后需重新写入向量。</p>
                  </div>
                  <label class="relative inline-flex shrink-0 items-center cursor-pointer">
                    <input v-model="enableHybridSearch" type="checkbox" class="sr-only peer">
                    <div class="w-9 h-5 bg-gray-200 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-violet-600"></div>
                  </label>
                </div>
              </div>
            </div>

            <!-- 高级设置 (可折叠) -->
            <div class="border border-gray-200 rounded-lg p-3 bg-gray-50/50">
              <button
                type="button"
                @click="showMilvusAdvanced = !showMilvusAdvanced"
                class="flex items-center justify-between w-full text-xs font-medium text-gray-700"
              >
                <span class="flex items-center gap-1.5">
                  <svg class="w-4 h-4 text-gray-500 transition-transform" :class="{ 'rotate-90': showMilvusAdvanced }" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
                  </svg>
                  分片与一致性高级参数 (Shards & Consistency)
                </span>
                <span class="text-gray-400 text-[11px]">{{ showMilvusAdvanced ? '收起' : '展开配置' }}</span>
              </button>

              <div v-if="showMilvusAdvanced" class="grid grid-cols-2 gap-3 mt-3 pt-3 border-t border-gray-200">
                <div>
                  <label class="block text-[11px] font-medium text-gray-600 mb-1">一致性级别 (Consistency)</label>
                  <select
                    v-model="milvusConsistencyLevel"
                    class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-xs bg-white"
                  >
                    <option value="Bounded">Bounded (有界不一致 - 默认平衡)</option>
                    <option value="Strong">Strong (强一致性)</option>
                    <option value="Session">Session (会话一致性)</option>
                    <option value="Eventually">Eventually (最终一致性)</option>
                  </select>
                </div>
                <div>
                  <label class="block text-[11px] font-medium text-gray-600 mb-1">分片数量 (num_shards)</label>
                  <input
                    v-model.number="milvusNumShards"
                    type="number"
                    min="1"
                    max="16"
                    class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-xs bg-white font-mono"
                  />
                </div>
              </div>
            </div>
          </div>

          <!-- 右栏：Schema 与标量字段配置 -->
          <div class="col-span-6 space-y-3">
            <div class="border border-gray-200 rounded-lg p-3 bg-white space-y-2">
              <div class="flex items-center justify-between">
                <h4 class="text-sm font-semibold text-gray-900 flex items-center gap-2"><span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center shrink-0">3</span>
                <span>Schema 标量定义</span></h4>
                <!-- 动态字段开关 -->
                <div class="flex items-center gap-2">
                  <span class="text-xs text-gray-600">启用动态字段</span>
                  <label class="relative inline-flex items-center cursor-pointer">
                    <input type="checkbox" v-model="enableDynamicField" class="sr-only peer">
                    <div class="w-8 h-4 bg-gray-200 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-3 after:w-3 after:transition-all peer-checked:bg-blue-600"></div>
                  </label>
                </div>
              </div>

              <p class="text-xs text-gray-500 truncate" title="启用动态字段（enable_dynamic_field）后，未在 Schema 中显式定义的元数据也将自动存入 $meta；若需对特定列建立标量过滤或构建索引，可在下方添加预定义字段。">
                启用动态字段后，未在 Schema 中显式定义的元数据自动存入 <code class="text-xs font-mono bg-gray-100 text-gray-800 px-1 rounded">$meta</code>；需标量过滤或索引的列可在下方添加预定义字段。
              </p>

              <!-- 系统基础保留字段展示 -->
              <div class="bg-gray-50 rounded-lg p-2.5 border border-gray-200">
                <div class="text-[11px] font-medium text-gray-500 mb-1.5">系统内置字段（只读）：</div>
                <div class="flex flex-wrap gap-1.5">
                  <span
                    v-for="field in milvusBaseFields"
                    :key="field.name"
                    class="inline-flex items-center gap-1 px-2 py-0.5 bg-white border border-gray-200 rounded text-[11px] text-gray-700 font-mono shadow-sm"
                  >
                    <span>{{ field.name }}</span>
                    <span class="text-gray-400 text-[10px]">({{ field.type }})</span>
                  </span>
                </div>
              </div>

              <!-- 场景预设下拉 -->
              <div class="flex items-center justify-between pt-1">
                <div class="flex items-center gap-2">
                  <span class="text-xs font-medium text-gray-700">自定义标量字段</span>
                  <span class="text-[11px] text-gray-400">({{ formData.schema_fields.length }} 个)</span>
                </div>
                <div class="flex items-center gap-2">
                  <select
                    @change="onSelectPreset($event)"
                    :disabled="!enableDynamicField"
                    class="px-2 py-1 border border-gray-300 rounded text-xs bg-gray-50 text-gray-700 disabled:bg-gray-100 disabled:text-gray-400 disabled:cursor-not-allowed"
                    :title="enableDynamicField ? '快速载入领域模板' : '关闭动态字段时不可快速载入字段模板'"
                  >
                    <option value="">快速载入领域模板...</option>
                    <optgroup
                      v-for="group in groupedSchemaPresets"
                      :key="group.id"
                      :label="group.label"
                    >
                      <option
                        v-for="preset in group.presets"
                        :key="preset.id"
                        :value="preset.id"
                      >
                        {{ preset.label }}
                      </option>
                    </optgroup>
                  </select>
                  <button
                    type="button"
                    @click="addSchemaField"
                    :disabled="!enableDynamicField"
                    class="inline-flex items-center px-2 py-1 text-xs font-medium text-blue-600 bg-blue-50 border border-blue-200 rounded hover:bg-blue-100 transition-colors disabled:bg-gray-100 disabled:text-gray-400 disabled:border-gray-200 disabled:cursor-not-allowed"
                    :title="enableDynamicField ? '添加字段' : '关闭动态字段时不可添加字段'"
                  >
                    + 添加字段
                  </button>
                </div>
              </div>

              <!-- 自定义字段列表 -->
              <div v-if="formData.schema_fields.length === 0" class="text-center py-3 bg-gray-50 rounded-lg text-xs text-gray-400 border border-dashed border-gray-200">
                暂无自定义标量字段。如需按列过滤，可点击右上角添加字段或选择领域模板。
              </div>
              <div v-else class="border border-gray-200 rounded-lg overflow-hidden max-h-60 overflow-y-auto">
                <div class="grid grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_minmax(0,1.1fr)_44px] gap-2 px-3 py-1.5 bg-gray-50 text-[11px] font-medium text-gray-500 border-b border-gray-200">
                  <span>字段名称</span>
                  <span>描述/别名</span>
                  <span>数据类型</span>
                  <button
                    type="button"
                    @click="clearSchemaFields"
                    class="justify-self-end text-red-500 hover:text-red-700 disabled:text-gray-300 disabled:cursor-not-allowed"
                    :disabled="formData.schema_fields.length === 0"
                    title="清空全部自定义字段"
                  >清空</button>
                </div>
                <div class="divide-y divide-gray-100">
                  <div
                    v-for="(field, idx) in formData.schema_fields"
                    :key="idx"
                    class="grid grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_minmax(0,1.1fr)_44px] gap-2 px-3 py-1.5 items-center bg-white hover:bg-gray-50/50"
                  >
                    <input
                      v-model="field.name"
                      type="text"
                      placeholder="字段标识"
                      class="min-w-0 px-2 py-1 border border-gray-300 rounded text-xs font-mono focus:ring-1 focus:ring-blue-500"
                    />
                    <input
                      v-model="field.label"
                      type="text"
                      placeholder="中文说明"
                      class="min-w-0 px-2 py-1 border border-gray-300 rounded text-xs focus:ring-1 focus:ring-blue-500"
                    />
                    <select
                      v-model="field.type"
                      class="min-w-0 px-2 py-1 border border-gray-300 rounded text-xs focus:ring-1 focus:ring-blue-500"
                    >
                      <option v-for="t in milvusFieldTypes" :key="t.value" :value="t.value">{{ t.label }}</option>
                    </select>
                    <button
                      type="button"
                      @click="removeSchemaField(idx)"
                      class="justify-self-end px-1.5 py-1 text-xs font-medium text-red-600 hover:text-red-700 hover:bg-red-50 rounded transition-colors"
                      title="删除此字段"
                    >删除</button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- ======================================================== -->
        <!-- 模式 2: DashVector 集合创建                              -->
        <!-- ======================================================== -->
        <div v-else-if="isDashVector" class="grid grid-cols-12 gap-4">
          <!-- 左栏：基本信息、向量参数、DashVector 特色量化 -->
          <div class="col-span-6 space-y-3">
            <div class="border border-gray-200 rounded-lg p-3 bg-white space-y-2">
              <h4 class="text-sm font-semibold text-gray-900 flex items-center gap-2">
                <span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center shrink-0">1</span>
                <span>基础与向量配置</span>
                <span class="text-xs font-normal text-purple-600">DashVector Console</span>
              </h4>

              <div>
                <label class="block text-xs font-medium text-gray-700 mb-1">
                  集合名称 <span class="text-red-500">*</span>
                </label>
                <input
                  v-model="formData.name"
                  type="text"
                  placeholder="3-32位英文大小写字母、数字和下划线"
                  class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-purple-500 focus:border-purple-500 font-mono"
                  :class="{ 'border-red-300': errors.name }"
                />
                <p v-if="errors.name" class="mt-1 text-xs text-red-600">{{ errors.name }}</p>
                <p v-else class="mt-1 text-[11px] text-gray-400">符合 DashVector 命名规范：3~32 位字母、数字、下划线</p>
              </div>

              <div>
                <label class="block text-xs font-medium text-gray-700 mb-1">集合描述</label>
                <input
                  v-model="formData.description"
                  type="text"
                  placeholder="可选说明"
                  class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-purple-500 focus:border-purple-500"
                />
              </div>

              <div>
                <div class="flex items-center justify-between mb-1">
                  <label class="text-xs font-medium text-gray-700">
                    向量维度 (Dimension) <span class="text-red-500">*</span>
                  </label>
                  <span class="text-[11px] text-gray-400">范围: 1 ~ 20000</span>
                </div>
                <input
                  v-model.number="formData.dimension"
                  type="number"
                  min="1"
                  max="20000"
                  placeholder="例如：1536"
                  class="w-full px-3 py-1.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-purple-500 focus:border-purple-500 font-mono"
                  :class="{ 'border-red-300': errors.dimension }"
                />
                <div class="flex flex-wrap gap-1.5 mt-1.5">
                  <button
                    v-for="dim in [384, 768, 1024, 1536, 2048]"
                    :key="dim"
                    type="button"
                    @click="formData.dimension = dim"
                    class="px-2 py-0.5 text-[11px] rounded border transition-colors"
                    :class="formData.dimension === dim ? 'bg-purple-50 text-purple-700 border-purple-300 font-medium' : 'bg-gray-50 text-gray-600 border-gray-200 hover:bg-gray-100'"
                  >
                    {{ dim }}
                  </button>
                </div>
                <p v-if="errors.dimension" class="mt-1 text-xs text-red-600">{{ errors.dimension }}</p>
              </div>

              <div class="grid grid-cols-2 gap-3 pt-1">
                <div>
                  <label class="block text-xs font-medium text-gray-700 mb-1">距离度量方式 (Metric)</label>
                  <select
                    v-model="formData.metric_type"
                    class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-xs"
                  >
                    <option value="cosine">cosine (余弦相似度 - 默认)</option>
                    <option value="dotproduct">dotproduct (点积/内积)</option>
                    <option value="euclidean">euclidean (欧氏距离)</option>
                  </select>
                </div>
                <div>
                  <label class="block text-xs font-medium text-gray-700 mb-1">向量数据类型 (dtype)</label>
                  <select
                    v-model="dashDtype"
                    class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-xs"
                  >
                    <option value="FLOAT">FLOAT (32位浮点 - 默认)</option>
                    <option value="INT">INT (整数)</option>
                  </select>
                </div>
              </div>
            </div>

            <!-- DashVector 独有高级特性 -->
            <div class="border border-gray-200 rounded-lg p-3 bg-white space-y-2">
              <h4 class="text-sm font-semibold text-gray-900 flex items-center justify-between">
                <span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center shrink-0">2</span>
                <span>DashVector 压缩与超时设置</span>
                <span class="text-xs font-normal text-gray-400">extra_params</span>
              </h4>

              <div class="grid grid-cols-2 gap-3">
                <div>
                  <label class="block text-xs font-medium text-gray-700 mb-1">量化压缩类型 (quantize_type)</label>
                  <select
                    v-model="dashQuantize"
                    class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-xs"
                  >
                    <option value="">不量化 (全精度存储)</option>
                    <option value="FLOAT16">FLOAT16 (内存减半)</option>
                    <option value="DUODECIM">DUODECIM (阿里独家12-bit高精度量化)</option>
                  </select>
                  <p class="mt-1 text-[10px] text-gray-400">DUODECIM 压缩率高且召回精度无损</p>
                </div>

                <div>
                  <label class="block text-xs font-medium text-gray-700 mb-1">建表超时设置 (timeout)</label>
                  <input
                    v-model.number="dashTimeout"
                    type="number"
                    min="-1"
                    placeholder="留空=默认同步，-1=异步建表"
                    class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-xs"
                  />
                  <p class="mt-1 text-[10px] text-gray-400">单位：秒。填 -1 表示异步提交立即返回</p>
                </div>
              </div>
            </div>
          </div>

          <!-- 右栏：DashVector Schema 说明与字段预定义 -->
          <div class="col-span-6 space-y-3">
            <div class="border border-gray-200 rounded-lg p-3 bg-white space-y-2">
              <div class="flex items-center justify-between">
                <h4 class="text-sm font-semibold text-gray-900 flex items-center gap-2"><span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center shrink-0">3</span>
                <span>预定义字段 (fields_schema)</span></h4>
                <div class="flex items-center gap-2">
                  <select
                    @change="onSelectPreset($event)"
                    class="px-2 py-1 border border-gray-300 rounded text-xs bg-gray-50 text-gray-700"
                  >
                    <option value="">快速载入预设...</option>
                    <optgroup
                      v-for="group in groupedSchemaPresets"
                      :key="group.id"
                      :label="group.label"
                    >
                      <option
                        v-for="preset in group.presets"
                        :key="preset.id"
                        :value="preset.id"
                      >
                        {{ preset.label }}
                      </option>
                    </optgroup>
                  </select>
                  <button
                    type="button"
                    @click="addSchemaField"
                    class="inline-flex items-center px-2 py-1 text-xs font-medium text-purple-600 bg-purple-50 border border-purple-200 rounded hover:bg-purple-100 transition-colors"
                  >
                    + 添加字段
                  </button>
                </div>
              </div>

              <!-- DashVector Schema-Free 官方特性提醒 -->
              <div class="bg-purple-50 border border-purple-200 rounded-lg p-3 text-xs text-purple-900 space-y-1">
                <div class="font-semibold flex items-center gap-1.5">
                  <svg class="w-4 h-4 text-purple-600" fill="currentColor" viewBox="0 0 20 20">
                    <path fill-rule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z" clip-rule="evenodd" />
                  </svg>
                  DashVector Schema-Free 特性
                </div>
                <p class="text-[11px] text-purple-700 leading-relaxed">
                  DashVector 天然支持 Schema-Free，基础标量字段（str, int, float, bool）入库时可自由写入未声明的字段。
                  <strong>但数组类型（如 list[str], list[int]）不支持 Schema-Free，必须在此处预定义！</strong>
                  单个集合最多声明 64 个字段。
                </p>
              </div>

              <!-- 字段列表 -->
              <div v-if="formData.schema_fields.length === 0" class="text-center py-8 bg-gray-50 rounded-lg text-xs text-gray-400 border border-dashed border-gray-200">
                暂无预定义字段。如需保存数组/列表字段（list），请点击上方添加字段。
              </div>
              <div v-else class="border border-gray-200 rounded-lg overflow-hidden max-h-72 overflow-y-auto">
                <div class="grid grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_minmax(0,1.3fr)_44px] gap-2 px-3 py-1.5 bg-gray-50 text-[11px] font-medium text-gray-500 border-b border-gray-200">
                  <span>字段名称</span>
                  <span>说明</span>
                  <span>数据类型</span>
                  <button
                    type="button"
                    @click="clearSchemaFields"
                    class="justify-self-end text-red-500 hover:text-red-700 disabled:text-gray-300 disabled:cursor-not-allowed"
                    :disabled="formData.schema_fields.length === 0"
                    title="清空全部预定义字段"
                  >清空</button>
                </div>
                <div class="divide-y divide-gray-100">
                  <div
                    v-for="(field, idx) in formData.schema_fields"
                    :key="idx"
                    class="grid grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_minmax(0,1.3fr)_44px] gap-2 px-3 py-1.5 items-center bg-white hover:bg-gray-50/50"
                  >
                    <input
                      v-model="field.name"
                      type="text"
                      placeholder="字段标识"
                      class="min-w-0 px-2 py-1 border border-gray-300 rounded text-xs font-mono focus:ring-1 focus:ring-purple-500"
                    />
                    <input
                      v-model="field.label"
                      type="text"
                      placeholder="中文说明"
                      class="min-w-0 px-2 py-1 border border-gray-300 rounded text-xs focus:ring-1 focus:ring-purple-500"
                    />
                    <select
                      v-model="field.type"
                      class="min-w-0 px-2 py-1 border border-gray-300 rounded text-xs focus:ring-1 focus:ring-purple-500"
                    >
                      <option v-for="t in dashVectorFieldTypes" :key="t.value" :value="t.value">{{ t.label }}</option>
                    </select>
                    <button
                      type="button"
                      @click="removeSchemaField(idx)"
                      class="justify-self-end px-1.5 py-1 text-xs font-medium text-red-600 hover:text-red-700 hover:bg-red-50 rounded transition-colors"
                      title="删除此字段"
                    >删除</button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- ======================================================== -->
        <!-- 模式 3: Chroma 集合创建                                  -->
        <!-- ======================================================== -->
        <div v-else-if="isChroma" class="grid grid-cols-12 gap-4">
          <!-- 左栏：Chroma 基础信息与距离算法 -->
          <div class="col-span-6 space-y-3">
            <div class="border border-gray-200 rounded-lg p-3 bg-white space-y-2">
              <h4 class="text-sm font-semibold text-gray-900 flex items-center gap-2">
                <span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center shrink-0">1</span>
                <span>基础信息与距离空间</span>
                <span class="text-xs font-normal text-emerald-600">ChromaDB Official</span>
              </h4>

              <div>
                <label class="block text-xs font-medium text-gray-700 mb-1">
                  集合名称 (Collection Name) <span class="text-red-500">*</span>
                </label>
                <input
                  v-model="formData.name"
                  type="text"
                  placeholder="如：faq_collection (3~63位小写字母、数字、破折号或下划线)"
                  class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 font-mono"
                  :class="{ 'border-red-300': errors.name }"
                />
                <p v-if="errors.name" class="mt-1 text-xs text-red-600">{{ errors.name }}</p>
                <p v-else class="mt-1 text-[11px] text-gray-400">长度为 3~63 个字符，仅包含字母、数字和连接符</p>
              </div>

              <div>
                <label class="block text-xs font-medium text-gray-700 mb-1">集合描述 (Description)</label>
                <input
                  v-model="formData.description"
                  type="text"
                  placeholder="用于集合元数据标注（存入 metadata['description']）"
                  class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500"
                />
              </div>

              <div>
                <label class="block text-xs font-medium text-gray-700 mb-1">
                  空间度量算法 (hnsw:space) <span class="text-red-500">*</span>
                </label>
                <select
                  v-model="chromaSpace"
                  class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500"
                >
                  <option value="cosine">cosine (余弦距离 - 默认推荐)</option>
                  <option value="l2">l2 (Squared L2 欧几里得距离)</option>
                  <option value="ip">ip (内积 Inner Product)</option>
                </select>
                <p class="mt-1 text-[11px] text-gray-400">将作为 hnsw:space 写入集合元数据，决定向量索引检索的距离公式</p>
              </div>

              <div>
                <label class="block text-xs font-medium text-gray-700 mb-1">计划使用的向量维度 (可选标注)</label>
                <input
                  v-model.number="formData.dimension"
                  type="number"
                  min="0"
                  placeholder="如：768 (Chroma插入数据时自动推断，此处标注供工作流参考)"
                  class="w-full px-3 py-1.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 font-mono"
                />
                <div class="flex flex-wrap gap-1.5 mt-1.5">
                  <button
                    v-for="dim in [384, 512, 768, 1024, 1536]"
                    :key="dim"
                    type="button"
                    @click="formData.dimension = dim"
                    class="px-2 py-0.5 text-[11px] rounded border transition-colors"
                    :class="formData.dimension === dim ? 'bg-emerald-50 text-emerald-700 border-emerald-300 font-medium' : 'bg-gray-50 text-gray-600 border-gray-200 hover:bg-gray-100'"
                  >
                    {{ dim }}
                  </button>
                </div>
              </div>
            </div>
          </div>

          <!-- 右栏：Chroma 官方 HNSW 索引调优参数 -->
          <div class="col-span-6 space-y-3">
            <div class="border border-gray-200 rounded-lg p-3 bg-white space-y-2">
              <div class="flex items-center justify-between">
                <h4 class="text-sm font-semibold text-gray-900 flex items-center gap-2"><span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center shrink-0">2</span>
                <span>HNSW 索引微调参数</span></h4>
                <button
                  type="button"
                  @click="resetChromaHnswDefaults"
                  class="text-xs text-emerald-600 hover:text-emerald-700 underline"
                >
                  恢复官方默认值
                </button>
              </div>

              <!-- Chroma 特性说明 -->
              <div class="bg-emerald-50 border border-emerald-200 rounded-lg p-3 text-xs text-emerald-900 space-y-1">
                <div class="font-semibold flex items-center gap-1.5">
                  <svg class="w-4 h-4 text-emerald-600" fill="currentColor" viewBox="0 0 20 20">
                    <path fill-rule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clip-rule="evenodd" />
                  </svg>
                  Chroma 架构特性
                </div>
                <p class="text-[11px] text-emerald-700 leading-relaxed">
                  Chroma 属于纯动态 Schema-less 向量数据库，无需显式预定义标量字段列。文档正文与元数据键值均在入库时自适应存储。下方参数将写入集合元数据直接调优内置 HNSW 索引性能。
                </p>
              </div>

              <div class="space-y-3 pt-1">
                <div class="grid grid-cols-2 gap-3">
                  <div>
                    <label class="block text-xs font-medium text-gray-700 mb-1">
                      构建候选集 (hnsw:construction_ef)
                    </label>
                    <input
                      v-model.number="chromaConstructionEf"
                      type="number"
                      min="1"
                      class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-xs font-mono"
                    />
                    <p class="text-[10px] text-gray-400 mt-0.5">默认 100。数值越大建索引越慢但召回率更高</p>
                  </div>
                  <div>
                    <label class="block text-xs font-medium text-gray-700 mb-1">
                      最大连接数 (hnsw:M)
                    </label>
                    <input
                      v-model.number="chromaM"
                      type="number"
                      min="2"
                      max="128"
                      class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-xs font-mono"
                    />
                    <p class="text-[10px] text-gray-400 mt-0.5">默认 16。控制图中每个节点的最大边数</p>
                  </div>
                </div>

                <div class="grid grid-cols-3 gap-2">
                  <div>
                    <label class="block text-[11px] font-medium text-gray-700 mb-1">检索候选集 (search_ef)</label>
                    <input
                      v-model.number="chromaSearchEf"
                      type="number"
                      min="1"
                      class="w-full px-2 py-1.5 border border-gray-300 rounded-lg text-xs font-mono"
                    />
                  </div>
                  <div>
                    <label class="block text-[11px] font-medium text-gray-700 mb-1">批次大小 (batch_size)</label>
                    <input
                      v-model.number="chromaBatchSize"
                      type="number"
                      min="1"
                      class="w-full px-2 py-1.5 border border-gray-300 rounded-lg text-xs font-mono"
                    />
                  </div>
                  <div>
                    <label class="block text-[11px] font-medium text-gray-700 mb-1">落盘阈值 (sync_threshold)</label>
                    <input
                      v-model.number="chromaSyncThreshold"
                      type="number"
                      min="1"
                      class="w-full px-2 py-1.5 border border-gray-300 rounded-lg text-xs font-mono"
                    />
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- ======================================================== -->
        <!-- 通用兜底模式                                             -->
        <!-- ======================================================== -->
        <div v-else class="grid grid-cols-12 gap-4">
          <div class="col-span-12 border border-gray-200 rounded-lg p-3 bg-white space-y-2">
            <h4 class="text-sm font-semibold text-gray-900 flex items-center gap-2"><span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center shrink-0">1</span>
                <span>创建通用向量集合</span></h4>
            <div class="grid grid-cols-2 gap-3">
              <div>
                <label class="block text-xs font-medium text-gray-700 mb-1">集合名称 <span class="text-red-500">*</span></label>
                <input
                  v-model="formData.name"
                  type="text"
                  class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-sm"
                />
              </div>
              <div>
                <label class="block text-xs font-medium text-gray-700 mb-1">向量维度 <span class="text-red-500">*</span></label>
                <input
                  v-model.number="formData.dimension"
                  type="number"
                  class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-sm"
                />
              </div>
            </div>
          </div>
        </div>

      </div>

      <!-- 底部操作栏 -->
      <div class="flex items-center justify-between px-5 py-2.5 border-t border-gray-200 bg-gray-50/70">
        <div class="text-xs text-gray-500">
          <span v-if="isMilvus">提示：创建后将自动在 Milvus 建立 Schema 并创建向量索引</span>
          <span v-else-if="isDashVector">提示：创建后将在阿里云 DashVector 集群初始化 Partition 与全量索引</span>
          <span v-else-if="isChroma">提示：创建后将在 Chroma 注册集合元数据与 HNSW 空间参数</span>
          <span v-else>提示：请确认集合参数与向量嵌入维度相匹配</span>
        </div>

        <div class="flex items-center gap-3">
          <button
            type="button"
            @click="$emit('close')"
            class="px-4 py-2 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 hover:bg-gray-100 transition-colors"
          >
            取消
          </button>
          <button
            type="button"
            @click="submitCreate"
            :disabled="!canCreate || creating"
            class="px-6 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors flex items-center gap-2 shadow-sm"
          >
            <svg v-if="creating" class="animate-spin h-4 w-4" fill="none" viewBox="0 0 24 24">
              <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
              <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
            </svg>
            {{ creating ? '创建中...' : '确认创建集合' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, watch } from 'vue'
import { createCollection, type CollectionCreate } from '@/services/pipeline/collectionApi'
import { useToast } from '@/composables/useToast'

const props = defineProps<{
  vectorDb: any
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'created'): void
}>()

const toast = useToast()
const creating = ref(false)

// 数据库引擎识别
const dbNameLower = computed(() => props.vectorDb?.vector_db_name?.toLowerCase() || '')
const providerLower = computed(() => props.vectorDb?.provider?.toLowerCase() || '')

const isMilvus = computed(() => dbNameLower.value.includes('milvus') || providerLower.value.includes('zilliz'))
const isDashVector = computed(() => dbNameLower.value.includes('dashvector') || providerLower.value.includes('alibaba'))
const isChroma = computed(() => dbNameLower.value.includes('chroma'))

const dbEngineDescription = computed(() => {
  if (isMilvus.value) return '开源分布式向量数据库，具有强大的 Schema 标量过滤与自适应 AUTOINDEX 索引'
  if (isDashVector.value) return '阿里云全托管向量数据库服务，内置 12-bit DUODECIM 量化压缩，支持 Schema-Free 动态字段'
  if (isChroma.value) return '纯动态 Schema-less 轻量向量库，支持通过 metadata 灵活配置 HNSW 索引'
  return '向量数据库'
})

// 表单通用数据
const formData = reactive({
  name: '',
  description: '',
  dimension: 768,
  metric_type: 'COSINE',
  vector_type: 'FLOAT_VECTOR',
  parameters: {} as Record<string, any>,
  schema_fields: [] as Array<{ name: string; type: string; label: string }>
})

const errors = reactive<Record<string, string>>({})

// ========================================================
// Milvus 特有参数
// ========================================================
const milvusIdType = ref<'INT64' | 'VARCHAR'>('INT64')
const milvusAutoId = ref(true)
const milvusIndexType = ref('AUTOINDEX')
const enableDynamicField = ref(true)
const enableHybridSearch = ref(false)
const showMilvusAdvanced = ref(false)
const milvusConsistencyLevel = ref('Bounded')
const milvusNumShards = ref(1)
const milvusNumPartitions = ref(1)

const milvusBaseFields = [
  { name: 'id',           type: 'INT64 (Primary Key)' },
  { name: 'vector',       type: 'FLOAT_VECTOR' },
  { name: 'content',      type: 'VARCHAR(65535)' },
  { name: 'embedding_id', type: 'VARCHAR' },
  { name: 'word_count',   type: 'INT64' },
  { name: 'token_count',  type: 'INT64' },
  { name: 'dimension',    type: 'INT64' },
  { name: 'ref_chunk_id', type: 'VARCHAR' },
]

const milvusFieldTypes = [
  { label: 'VarChar (字符串)', value: 'varchar' },
  { label: 'Int64 (长整数)', value: 'int64' },
  { label: 'Int32 (整数)', value: 'int32' },
  { label: 'Int16 (短整数)', value: 'int16' },
  { label: 'Int8 (小整数)', value: 'int8' },
  { label: 'Float (单精度浮点)', value: 'float' },
  { label: 'Double (双精度浮点)', value: 'double' },
  { label: 'Bool (布尔值)', value: 'bool' },
  { label: 'JSON (JSON对象)', value: 'json' },
  { label: 'Array (数组)', value: 'array' },
]

// ========================================================
// DashVector 特有参数
// ========================================================
const dashDtype = ref<'FLOAT' | 'INT'>('FLOAT')
const dashQuantize = ref<string>('')
const dashTimeout = ref<number | null>(null)

const dashVectorFieldTypes = [
  { label: 'Str (字符串)', value: 'str' },
  { label: 'Int (32位整数)', value: 'int' },
  { label: 'Long (64位整数)', value: 'long' },
  { label: 'Float (浮点数)', value: 'float' },
  { label: 'Bool (布尔值)', value: 'bool' },
  { label: 'List[Str] (字符串数组)', value: 'list[str]' },
  { label: 'List[Int] (整数数组)', value: 'list[int]' },
  { label: 'List[Long] (长整数数组)', value: 'list[long]' },
  { label: 'List[Float] (浮点数组)', value: 'list[float]' },
  { label: 'List[Bool] (布尔数组)', value: 'list[bool]' },
]

// ========================================================
// Chroma 特有参数
// ========================================================
const chromaSpace = ref<'cosine' | 'l2' | 'ip'>('cosine')
const chromaConstructionEf = ref(100)
const chromaM = ref(16)
const chromaSearchEf = ref(100)
const chromaBatchSize = ref(100)
const chromaSyncThreshold = ref(1000)

const resetChromaHnswDefaults = () => {
  chromaSpace.value = 'cosine'
  chromaConstructionEf.value = 100
  chromaM.value = 16
  chromaSearchEf.value = 100
  chromaBatchSize.value = 100
  chromaSyncThreshold.value = 1000
  toast.success('已恢复 Chroma HNSW 官方默认参数')
}

// 监听数据库变化，初始化合理默认值
watch(
  () => props.vectorDb,
  () => {
    if (isMilvus.value) {
      formData.dimension = 768
      formData.metric_type = 'COSINE'
      formData.vector_type = 'FLOAT_VECTOR'
      enableDynamicField.value = true
    } else if (isDashVector.value) {
      formData.dimension = 1536
      formData.metric_type = 'cosine'
      formData.vector_type = 'FLOAT'
      dashDtype.value = 'FLOAT'
      dashQuantize.value = ''
      dashTimeout.value = null
    } else if (isChroma.value) {
      formData.dimension = 768
      formData.metric_type = 'cosine'
      chromaSpace.value = 'cosine'
    }
  },
  { immediate: true }
)

// ========================================================
// 标量字段管理与业务场景预设 (适用于 Milvus & DashVector)
// ========================================================
type SchemaKind = 'str' | 'int'
type SchemaPresetGroup = 'narrative' | 'legal' | 'knowledge' | 'ops'
type SchemaPresetId =
  | 'novel' | 'news' | 'media'
  | 'legal' | 'announcement' | 'standard' | 'contract'
  | 'internal' | 'manual' | 'academic' | 'textbook' | 'meeting'
  | 'finance' | 'faq' | 'ticket' | 'patent' | 'code' | 'medical'

const SCHEMA_PRESET_GROUP_LABELS: Record<SchemaPresetGroup, string> = {
  narrative: '叙事与媒体',
  legal: '法律与规范',
  knowledge: '知识与科研',
  ops: '业务与服务'
}

const SCHEMA_PRESETS: Array<{
  id: SchemaPresetId
  group: SchemaPresetGroup
  label: string
  fields: Array<{ name: string; kind: SchemaKind; label: string }>
}> = [
  {
    id: 'novel',
    group: 'narrative',
    label: '长篇小说',
    fields: [
      { name: 'book_title', kind: 'str', label: '书名' },
      { name: 'volume_no', kind: 'str', label: '卷号' },
      { name: 'chapter_no', kind: 'str', label: '章号' },
      { name: 'chapter_title', kind: 'str', label: '章节标题' }
    ]
  },
  {
    id: 'news',
    group: 'narrative',
    label: '新闻资讯',
    fields: [
      { name: 'outlet', kind: 'str', label: '媒体来源' },
      { name: 'section', kind: 'str', label: '栏目分类' },
      { name: 'region', kind: 'str', label: '地区' },
      { name: 'publish_date', kind: 'str', label: '发布日期' },
      { name: 'title', kind: 'str', label: '新闻标题' }
    ]
  },
  {
    id: 'legal',
    group: 'legal',
    label: '法律法规',
    fields: [
      { name: 'law_name', kind: 'str', label: '法律名称' },
      { name: 'article_no', kind: 'str', label: '条款序号' },
      { name: 'chapter_title', kind: 'str', label: '章节名称' },
      { name: 'effective_date', kind: 'str', label: '生效日期' }
    ]
  },
  {
    id: 'standard',
    group: 'legal',
    label: '行业标准',
    fields: [
      { name: 'standard_no', kind: 'str', label: '标准编号' },
      { name: 'standard_name', kind: 'str', label: '标准名称' },
      { name: 'version', kind: 'str', label: '版本号' },
      { name: 'committee', kind: 'str', label: '发布机构' }
    ]
  },
  {
    id: 'internal',
    group: 'knowledge',
    label: '企业知识库',
    fields: [
      { name: 'dept', kind: 'str', label: '所属部门' },
      { name: 'doc_type', kind: 'str', label: '文档类型' },
      { name: 'product', kind: 'str', label: '关联产品' },
      { name: 'module', kind: 'str', label: '功能模块' }
    ]
  },
  {
    id: 'academic',
    group: 'knowledge',
    label: '学术论文',
    fields: [
      { name: 'paper_title', kind: 'str', label: '论文题名' },
      { name: 'year', kind: 'int', label: '发表年份' },
      { name: 'venue', kind: 'str', label: '期刊会议' },
      { name: 'doi', kind: 'str', label: 'DOI' }
    ]
  },
  {
    id: 'faq',
    group: 'ops',
    label: '问答与知识条目',
    fields: [
      { name: 'category', kind: 'str', label: '业务分类' },
      { name: 'question', kind: 'str', label: '标准问句' },
      { name: 'channel', kind: 'str', label: '渠道来源' },
      { name: 'status', kind: 'str', label: '状态' }
    ]
  },
  {
    id: 'ticket',
    group: 'ops',
    label: '服务工单',
    fields: [
      { name: 'ticket_id', kind: 'str', label: '工单号' },
      { name: 'severity', kind: 'str', label: '严重级别' },
      { name: 'status', kind: 'str', label: '处理状态' }
    ]
  }
]

const groupedSchemaPresets = computed(() => {
  const order: SchemaPresetGroup[] = ['narrative', 'legal', 'knowledge', 'ops']
  return order.map(id => ({
    id,
    label: SCHEMA_PRESET_GROUP_LABELS[id],
    presets: SCHEMA_PRESETS.filter(p => p.group === id)
  }))
})

const addSchemaField = () => {
  if (!enableDynamicField.value) return
  const defaultType = isMilvus.value ? 'varchar' : isDashVector.value ? 'str' : 'string'
  formData.schema_fields.push({ name: '', type: defaultType, label: '' })
}

const removeSchemaField = (index: number) => {
  formData.schema_fields.splice(index, 1)
}

const clearSchemaFields = () => {
  formData.schema_fields = []
}

const onSelectPreset = (e: Event) => {
  if (!enableDynamicField.value) return
  const select = e.target as HTMLSelectElement
  const presetId = select.value as SchemaPresetId
  if (!presetId) return

  const preset = SCHEMA_PRESETS.find(p => p.id === presetId)
  if (!preset) return

  const reserved = new Set([
    'id', 'vector', 'content', 'metadata', 'embedding_id',
    'word_count', 'token_count', 'dimension', 'ref_chunk_id'
  ])

  formData.schema_fields = preset.fields
    .filter(f => !reserved.has(f.name))
    .map(f => {
      let fieldType = 'varchar'
      if (isMilvus.value) {
        fieldType = f.kind === 'int' ? 'int64' : 'varchar'
      } else if (isDashVector.value) {
        fieldType = f.kind === 'int' ? 'int' : 'str'
      }
      return {
        name: f.name,
        type: fieldType,
        label: f.label
      }
    })

  toast.success(`已载入「${preset.label}」标量预设`)
  select.value = ''
}

// ========================================================
// 校验与提交
// ========================================================
const validateForm = (): boolean => {
  Object.keys(errors).forEach(k => delete errors[k])

  const name = formData.name.trim()
  if (!name) {
    errors.name = '请输入集合名称'
    return false
  }

  if (isMilvus.value) {
    if (!/^[a-zA-Z_][a-zA-Z0-9_]*$/.test(name)) {
      errors.name = 'Milvus 集合名必须以字母或下划线开头，且只能包含字母、数字和下划线'
      return false
    }
    if (name.length > 255) {
      errors.name = 'Milvus 集合名不能超过 255 个字符'
      return false
    }
  } else if (isDashVector.value) {
    if (!/^[a-zA-Z0-9_-]+$/.test(name)) {
      errors.name = 'DashVector 集合名只能包含字母、数字、下划线和中划线'
      return false
    }
    if (name.length < 3 || name.length > 32) {
      errors.name = 'DashVector 集合名长度需在 3 ~ 32 个字符之间'
      return false
    }
    if (formData.schema_fields.length > 64) {
      toast.error('DashVector 单个集合最多声明 64 个预定义字段')
      return false
    }
  } else if (isChroma.value) {
    if (!/^[a-zA-Z0-9][a-zA-Z0-9_.-]*[a-zA-Z0-9]$/.test(name) && name.length > 1) {
      errors.name = 'Chroma 集合名必须以字母或数字开头结尾，中间支持字母数字连接符'
      return false
    }
    if (name.length < 3 || name.length > 63) {
      errors.name = 'Chroma 集合名长度需在 3 ~ 63 个字符之间'
      return false
    }
  }

  if (!isChroma.value && (!formData.dimension || formData.dimension <= 0)) {
    errors.dimension = '请输入合法的正整数向量维度'
    return false
  }

  return true
}

const canCreate = computed(() => {
  return formData.name.trim().length >= 2
})

const submitCreate = async () => {
  if (!validateForm()) return

  creating.value = true
  try {
    const payload: CollectionCreate & Record<string, any> = {
      name: formData.name.trim(),
      description: formData.description?.trim() || undefined,
      dimension: Number(formData.dimension) || 0,
      metric_type: formData.metric_type,
      vector_type: formData.vector_type || 'FLOAT_VECTOR',
      parameters: { ...formData.parameters },
      schema_fields: formData.schema_fields.filter(f => f.name && f.type),
      enable_hybrid_search: isMilvus.value && enableHybridSearch.value,
    }

    // payload.parameters 在请求类型中可选；用局部常量承载后续按库注入
    const parameters = payload.parameters ?? (payload.parameters = {})

    // 针对 Milvus 注入官方特定参数
    if (isMilvus.value) {
      payload.metric_type = formData.metric_type || 'COSINE'
      payload.vector_type = formData.vector_type || 'FLOAT_VECTOR'
      parameters.enable_dynamic_field = enableDynamicField.value
      parameters.auto_id = milvusAutoId.value
      parameters.id_type = milvusIdType.value
      parameters.index_type = milvusIndexType.value
      parameters.consistency_level = milvusConsistencyLevel.value
      parameters.num_shards = milvusNumShards.value || 1
      parameters.num_partitions = milvusNumPartitions.value || 1
    }

    // 针对 DashVector 注入官方特定参数
    if (isDashVector.value) {
      payload.metric_type = formData.metric_type || 'cosine'
      payload.dtype = dashDtype.value
      if (dashQuantize.value) {
        payload.quantize_type = dashQuantize.value
      }
      if (dashTimeout.value !== null && !Number.isNaN(dashTimeout.value)) {
        payload.timeout = Number(dashTimeout.value)
      }
    }

    // 针对 Chroma 注入官方元数据与 HNSW 参数
    if (isChroma.value) {
      payload.metric_type = chromaSpace.value
      parameters['hnsw:space'] = chromaSpace.value
      if (chromaConstructionEf.value) parameters['hnsw:construction_ef'] = Number(chromaConstructionEf.value)
      if (chromaM.value) parameters['hnsw:M'] = Number(chromaM.value)
      if (chromaSearchEf.value) parameters['hnsw:search_ef'] = Number(chromaSearchEf.value)
      if (chromaBatchSize.value) parameters['hnsw:batch_size'] = Number(chromaBatchSize.value)
      if (chromaSyncThreshold.value) parameters['hnsw:sync_threshold'] = Number(chromaSyncThreshold.value)
    }

    const res = await createCollection(
      props.vectorDb.provider,
      props.vectorDb.vector_db_name,
      payload
    )

    if (res.success) {
      toast.success(`集合「${formData.name}」创建成功`)
      emit('created')
      emit('close')
    } else {
      toast.error(res.message || '集合创建失败')
    }
  } catch (error: any) {
    toast.error(error.response?.data?.detail || error.message || '集合创建失败')
  } finally {
    creating.value = false
  }
}
</script>

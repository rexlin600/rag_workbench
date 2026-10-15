# J1 全量操作签收清单（待评审）

草案 SHA-256：`50d3e8cd24ff1b1455662b9172fc9723078bb3df32a36d3da0d8b5340ed16763`。本清单由 `python3 web/scripts/render-j1-inventory.py --write` 生成；仅记录待核对范围，**不代表前后端签收**。字段语义与 D1–D9 见 [J1 契约签收单](J1-contract-review.md)。

鉴权边界：`pending` / `proposed`；此项须与 132 个操作一同签收。

签收时逐行核对请求参数及请求体、2xx 结构、错误体和状态码；通过后在 OpenAPI 中将该操作的 `x-contract-status` 改为 `reviewed`，再重新生成本清单。

## model_management（86 个操作）

| 方法与路径 | operationId | 参数（* 必填） | 请求体 | 2xx 响应 | 错误码 | 来源 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `GET /credentials` | `listCredentials` | query:page, query:size, query:sort, query:provider, query:credential_type | — | 200: application/json: PaginatedCredentialResponse | 422 | G2 · 凭据库 | proposed |
| `POST /credentials` | `createCredential` | — | application/json: CredentialCreate | 200: application/json: Credential | 422, 409 | G2 · 凭据库 | proposed |
| `PUT /credentials/{id}` | `updateCredential` | path:id* | application/json: CredentialUpdate | 200: application/json: Credential | 404, 422, 409 | G2 · 凭据库 | proposed |
| `DELETE /credentials/{id}` | `deleteCredential` | path:id* | — | 204: 无响应体 | 404, 422, 409 | G2 · 凭据库 | proposed |
| `POST /credentials/{id}/connection-tests` | `testCredentialConnection` | path:id* | application/json: object | 200: application/json: ConnectionTestResult | 404, 422 | G2 · 凭据库 | proposed |
| `POST /credentials/{id}/rotations` | `rotateCredential` | path:id* | application/json: CredentialRotation | 200: application/json: Credential | 404, 422 | G2 · 凭据库 | proposed |
| `GET /models` | `listModels` | query:page, query:size, query:provider, query:q, query:mode, query:capability | — | 200: application/json: CatalogModelPage | default | 基础 | proposed |
| `GET /models/detail` | `getModel` | query:model_key* | — | 200: application/json: CatalogModel | default | 基础 | proposed |
| `GET /models/providers` | `listModelProviders` | query:mode | — | 200: application/json: array | default | 基础 | proposed |
| `GET /models/providers/{provider_id}/icon` | `getModelProviderIcon` | path:provider_id* | — | 200: image/svg+xml: string | default | 基础 | proposed |
| `GET /llm/configs` | `listLlmConfigs` | query:page, query:size, query:sort | — | 200: application/json: LLMConfigPage | default | 基础 | proposed |
| `POST /llm/configs` | `createLlmConfig` | — | application/json: LLMConfigCreateReq | 201: application/json: LLMConfigView | default | 基础 | proposed |
| `GET /llm/configs/{id}` | `getLlmConfig` | path:id* | — | 200: application/json: LLMConfigView | default | 基础 | proposed |
| `PUT /llm/configs/{id}` | `updateLlmConfig` | path:id* | application/json: LLMConfigCreateReq | 200: application/json: LLMConfigView | default | 基础 | proposed |
| `DELETE /llm/configs/{id}` | `deleteLlmConfig` | path:id* | — | 204: 无响应体 | default | 基础 | proposed |
| `PATCH /llm/configs/{id}` | `patchLlmConfig` | path:id* | application/json: LLMConfigUpdateReq | 200: application/json: LLMConfigView | default | 基础 | proposed |
| `PATCH /llm/configs/{id}/status` | `setLlmConfigStatus` | path:id* | application/json: EnabledPatch | 200: application/json: LLMConfigView | default, 409 | 基础 | proposed |
| `POST /llm/configs/{id}/connection-tests` | `testLlmConfigConnection` | path:id* | application/json: LLMConfigConnectionTestReq | 200: application/json: ConnectionTestResult | default | 基础 | proposed |
| `GET /embedding/configs` | `listEmbeddingConfigs` | query:page, query:size, query:sort | — | 200: application/json: EmbeddingConfigPage | default | 基础 | proposed |
| `POST /embedding/configs` | `createEmbeddingConfig` | — | application/json: EmbeddingConfigCreateReq | 201: application/json: EmbeddingConfigView | default | 基础 | proposed |
| `GET /embedding/configs/{id}` | `getEmbeddingConfig` | path:id* | — | 200: application/json: EmbeddingConfigView | default | 基础 | proposed |
| `PUT /embedding/configs/{id}` | `updateEmbeddingConfig` | path:id* | application/json: EmbeddingConfigCreateReq | 200: application/json: EmbeddingConfigView | default | 基础 | proposed |
| `DELETE /embedding/configs/{id}` | `deleteEmbeddingConfig` | path:id* | — | 204: 无响应体 | default | 基础 | proposed |
| `PATCH /embedding/configs/{id}/status` | `setEmbeddingConfigStatus` | path:id* | application/json: EnabledPatch | 200: application/json: EmbeddingConfigView | default | 基础 | proposed |
| `GET /rerank/configs` | `listRerankConfigs` | query:page, query:size, query:sort | — | 200: application/json: RerankConfigPage | default | 基础 | proposed |
| `POST /rerank/configs` | `createRerankConfig` | — | application/json: RerankConfigCreateReq | 201: application/json: RerankConfigView | default | 基础 | proposed |
| `GET /rerank/configs/{id}` | `getRerankConfig` | path:id* | — | 200: application/json: RerankConfigView | default | 基础 | proposed |
| `PUT /rerank/configs/{id}` | `updateRerankConfig` | path:id* | application/json: RerankConfigCreateReq | 200: application/json: RerankConfigView | default | 基础 | proposed |
| `DELETE /rerank/configs/{id}` | `deleteRerankConfig` | path:id* | — | 204: 无响应体 | default | 基础 | proposed |
| `PATCH /rerank/configs/{id}/status` | `setRerankConfigStatus` | path:id* | application/json: EnabledPatch | 200: application/json: RerankConfigView | default | 基础 | proposed |
| `GET /vector/stores` | `listVectorStores` | query:page, query:size | — | 200: application/json: VectorStorePage | default | 基础 | proposed |
| `POST /vector/stores` | `createVectorStore` | — | application/json: VectorDatabaseCreateReq | 201: application/json: VectorStoreView | default | 基础 | proposed |
| `GET /vector/stores/{provider}/{db}` | `getVectorStore` | path:provider*, path:db* | — | 200: application/json: VectorStoreView | default | 基础 | proposed |
| `PUT /vector/stores/{provider}/{db}` | `updateVectorStore` | path:provider*, path:db* | application/json: VectorDatabaseCreateReq | 200: application/json: VectorStoreView | default | 基础 | proposed |
| `DELETE /vector/stores/{provider}/{db}` | `deleteVectorStore` | path:provider*, path:db* | — | 204: 无响应体 | default | 基础 | proposed |
| `GET /vector/stores/types` | `listVectorStoreTypes` | — | — | 200: application/json: array | default | 基础 | proposed |
| `POST /vector/stores/connection-tests` | `testVectorStoreConnection` | — | application/json: VectorStoreConnectionTestReq | 200: application/json: ConnectionTestResult | default | 基础 | proposed |
| `PATCH /vector/stores/{provider}/{db}/status` | `setVectorStoreStatus` | path:provider*, path:db* | application/json: EnabledPatch | 200: application/json: VectorStoreView | default | 基础 | proposed |
| `GET /web-search/configs` | `listWebSearchConfigs` | query:page, query:size | — | 200: application/json: WebSearchConfigPage | default | 基础 | proposed |
| `POST /web-search/configs` | `createWebSearchConfig` | — | application/json: WebSearchConfigCreateReq | 201: application/json: WebSearchConfigView | default | 基础 | proposed |
| `GET /web-search/configs/{id}` | `getWebSearchConfig` | path:id* | — | 200: application/json: WebSearchConfigView | default | 基础 | proposed |
| `PUT /web-search/configs/{id}` | `updateWebSearchConfig` | path:id* | application/json: WebSearchConfigCreateReq | 200: application/json: WebSearchConfigView | default | 基础 | proposed |
| `DELETE /web-search/configs/{id}` | `deleteWebSearchConfig` | path:id* | — | 204: 无响应体 | default | 基础 | proposed |
| `GET /prompts` | `listPrompts` | query:page, query:size | — | 200: application/json: PromptPage | default | 基础 | proposed |
| `POST /prompts` | `createPrompt` | — | application/json: PromptTemplateCreate | 201: application/json: PromptView | default | 基础 | proposed |
| `GET /prompts/{id}` | `getPrompt` | path:id* | — | 200: application/json: PromptView | default | 基础 | proposed |
| `PUT /prompts/{id}` | `updatePrompt` | path:id* | application/json: PromptTemplateCreate | 200: application/json: PromptView | default | 基础 | proposed |
| `DELETE /prompts/{id}` | `deletePrompt` | path:id* | — | 204: 无响应体 | default | 基础 | proposed |
| `PATCH /prompts/{id}/status` | `setPromptStatus` | path:id* | application/json: EnabledPatch | 200: application/json: PromptView | default | 基础 | proposed |
| `POST /prompts/optimizations` | `createPromptOptimization` | — | application/json: PromptOptimizeRequest | 200: application/json: PromptOptimizationResult | default | 基础 | proposed |
| `POST /prompts/batch` | `batchPrompts` | — | application/json: PromptBatchRequest | 200: application/json: PromptBatchResult | default | 基础 | proposed |
| `GET /graph-stores` | `listGraphStores` | query:page, query:size | — | 200: application/json: GraphStorePage | default | 基础 | proposed |
| `POST /graph-stores` | `createGraphStore` | — | application/json: GraphStoreCreateReq | 201: application/json: GraphStoreView | default | 基础 | proposed |
| `GET /graph-stores/{id}` | `getGraphStore` | path:id* | — | 200: application/json: GraphStoreView | default | 基础 | proposed |
| `PUT /graph-stores/{id}` | `updateGraphStore` | path:id* | application/json: GraphStoreCreateReq | 200: application/json: GraphStoreView | default | 基础 | proposed |
| `DELETE /graph-stores/{id}` | `deleteGraphStore` | path:id* | — | 204: 无响应体 | default | 基础 | proposed |
| `POST /graph-stores/{id}/connection-tests` | `testGraphStoreConnection` | path:id* | — | 200: application/json: GraphStoreConnTestResp | default | 基础 | proposed |
| `GET /credentials/{id}/reveal` | `revealCredential` | path:id* | — | 200: application/json: CredentialReveal | 404, 422 | G2 · 凭据库 | proposed |
| `GET /models/providers/options` | `listProviderOptions` | query:capability | — | 200: application/json: array | default | 基础 | 缺失 |
| `GET /credentials/bindable` | `listBindableCredentials` | query:kind*, query:provider | — | 200: application/json: array | 422 | 基础 | 缺失 |
| `GET /credentials/{id}/usage` | `getCredentialUsage` | path:id* | — | 200: application/json: CredentialUsage | 404, 422 | 基础 | 缺失 |
| `GET /file-storages` | `listFileStorages` | query:page, query:size | — | 200: application/json: FileStoragePage | default | 基础 | proposed |
| `POST /file-storages` | `createFileStorage` | — | application/json: FileStorageCreateReq | 201: application/json: FileStorageView | default | 基础 | proposed |
| `GET /file-storages/types` | `listFileStorageTypes` | — | — | 200: application/json: array | default | 基础 | proposed |
| `POST /file-storages/connection-tests` | `testFileStorageConnection` | — | application/json: FileStorageConnectionTestReq | 200: application/json: ConnectionTestResult | default | 基础 | proposed |
| `GET /file-storages/{id}` | `getFileStorage` | path:id* | — | 200: application/json: FileStorageView | default | 基础 | proposed |
| `PUT /file-storages/{id}` | `updateFileStorage` | path:id* | application/json: FileStorageCreateReq | 200: application/json: FileStorageView | default | 基础 | proposed |
| `DELETE /file-storages/{id}` | `deleteFileStorage` | path:id* | — | 204: 无响应体 | default | 基础 | proposed |
| `PATCH /file-storages/{id}/status` | `setFileStorageStatus` | path:id* | application/json: EnabledPatch | 200: application/json: FileStorageView | default | 基础 | proposed |
| `GET /parsing-engines` | `listParsingEngines` | query:page, query:size | — | 200: application/json: ParsingEnginePage | default | 基础 | proposed |
| `POST /parsing-engines` | `createParsingEngine` | — | application/json: ParsingEngineCreateReq | 201: application/json: ParsingEngineView | default | 基础 | proposed |
| `GET /parsing-engines/types` | `listParsingEngineTypes` | — | — | 200: application/json: array | default | 基础 | proposed |
| `GET /parsing-engines/catalog` | `listParsingEngineCatalog` | — | — | 200: application/json: array | default | 基础 | proposed |
| `POST /parsing-engines/connection-tests` | `testParsingEngineConnection` | — | application/json: ParsingEngineConnectionTestReq | 200: application/json: ConnectionTestResult | default | 基础 | proposed |
| `GET /parsing-engines/{id}` | `getParsingEngine` | path:id* | — | 200: application/json: ParsingEngineView | default | 基础 | proposed |
| `PUT /parsing-engines/{id}` | `updateParsingEngine` | path:id* | application/json: ParsingEngineCreateReq | 200: application/json: ParsingEngineView | default | 基础 | proposed |
| `DELETE /parsing-engines/{id}` | `deleteParsingEngine` | path:id* | — | 204: 无响应体 | default | 基础 | proposed |
| `PATCH /parsing-engines/{id}/status` | `setParsingEngineStatus` | path:id* | application/json: EnabledPatch | 200: application/json: ParsingEngineView | default | 基础 | proposed |
| `POST /parsing-engines/{id}/connection-tests` | `testParsingEngineById` | path:id* | — | 200: application/json: ConnectionTestResult | default | 基础 | proposed |
| `GET /graph-stores/types` | `listGraphStoreTypes` | — | — | 200: application/json: array | default | 基础 | proposed |
| `GET /media-models` | `listMediaModels` | query:page, query:size, query:model_kind, query:enabledOnly | — | 200: application/json: MediaModelPage | default | 基础 | proposed |
| `POST /media-models` | `createMediaModel` | — | application/json: MediaModelCreateRequest | 201: application/json: MediaModelView | default | 基础 | proposed |
| `GET /media-models/{config_id}` | `getMediaModel` | path:config_id* | — | 200: application/json: MediaModelView | default | 基础 | proposed |
| `PUT /media-models/{config_id}` | `updateMediaModel` | path:config_id* | application/json: MediaModelCreateRequest | 200: application/json: MediaModelView | default | 基础 | proposed |
| `DELETE /media-models/{config_id}` | `deleteMediaModel` | path:config_id* | — | 204: 无响应体 | default | 基础 | proposed |
| `PATCH /media-models/{config_id}/status` | `setMediaModelStatus` | path:config_id* | application/json: EnabledPatch | 200: application/json: MediaModelView | default | 基础 | proposed |

## pipeline（58 个操作）

| 方法与路径 | operationId | 参数（* 必填） | 请求体 | 2xx 响应 | 错误码 | 来源 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `GET /pipeline/documents` | `listPipelineDocuments` | query:page, query:size, query:sort, query:status, query:provider, query:db, query:collection | — | 200: application/json: PaginatedDocumentStatusResponse | 422 | G3 · 文档统一视图 | proposed |
| `POST /pipeline/files/uploads` | `uploadPipelineFile` | — | multipart/form-data: object | 200: application/json: FileUploadResult | 422 | G4 · 文件上传 | proposed |
| `POST /pipeline/jobs` | `createPipelineJob` | — | application/json: PipelineJobRequest | 201: application/json: PipelineJobView | default | 基础 | proposed |
| `GET /pipeline/jobs` | `listPipelineJobs` | query:page, query:size, query:job_type, query:status | — | 200: application/json: PipelineJobPage | default | 基础 | proposed |
| `GET /pipeline/jobs/{job_id}` | `getPipelineJob` | path:job_id* | — | 200: application/json: PipelineJobView | default | 基础 | proposed |
| `DELETE /pipeline/jobs/{job_id}` | `cancelPipelineJob` | path:job_id* | — | 204: 无响应体 | default | 基础 | proposed |
| `GET /loaders` | `listLoaders` | query:group, query:page, query:size | — | 200: application/json: LoaderPage | default | 基础 | proposed |
| `POST /loaders` | `createLoader` | — | application/json: DocumentLoaderCreate | 201: application/json: LoaderView | default | 基础 | proposed |
| `GET /loaders/{code}` | `getLoader` | path:code* | — | 200: application/json: LoaderView | default | 基础 | proposed |
| `PUT /loaders/{code}` | `updateLoader` | path:code* | application/json: DocumentLoaderCreate | 200: application/json: LoaderView | default | 基础 | proposed |
| `GET /loaders/file-types` | `listLoaderFileTypes` | — | — | 200: application/json: array | default | 基础 | proposed |
| `PATCH /loaders/{code}/status` | `setLoaderStatus` | path:code* | application/json: EnabledPatch | 200: application/json: LoaderView | default | 基础 | proposed |
| `GET /chunk/strategies` | `listChunkStrategies` | query:codes, query:page, query:size | — | 200: application/json: ChunkStrategyPage | default | 基础 | proposed |
| `POST /chunk/strategies` | `createChunkStrategy` | — | application/json: ChunkingStrategyCreate | 201: application/json: ChunkStrategyView | default | 基础 | proposed |
| `GET /chunk/strategies/{code}` | `getChunkStrategy` | path:code* | — | 200: application/json: ChunkStrategyView | default | 基础 | proposed |
| `PUT /chunk/strategies/{code}` | `updateChunkStrategy` | path:code* | application/json: ChunkingStrategyCreate | 200: application/json: ChunkStrategyView | default | 基础 | proposed |
| `PATCH /chunk/strategies/{code}/status` | `setChunkStrategyStatus` | path:code* | application/json: EnabledPatch | 200: application/json: ChunkStrategyView | default | 基础 | proposed |
| `POST /chunk/strategies/previews` | `previewChunkStrategy` | — | application/json: ChunkPreviewRequest | 200: application/json: ChunkPreviewResult | default | 基础 | proposed |
| `POST /chunk/strategies/batch` | `batchChunkStrategies` | — | application/json: ChunkStrategyBatchRequest | 200: application/json: BatchResult | default | 基础 | proposed |
| `GET /pipeline/records/{stage}` | `listPipelineRecords` | path:stage*, query:page, query:size, query:search | — | 200: application/json: PipelineRecordPage | default | 基础 | proposed |
| `GET /pipeline/records/{stage}/{record_id}` | `getPipelineRecord` | path:stage*, path:record_id* | — | 200: application/json: PipelineRecord | default | 基础 | proposed |
| `DELETE /pipeline/records/{stage}/{record_id}` | `deletePipelineRecord` | path:stage*, path:record_id* | — | 204: 无响应体 | default | 基础 | proposed |
| `GET /pipeline/records/{stage}/{record_id}/content` | `getPipelineRecordContent` | path:stage*, path:record_id* | — | 200: application/json: object, text/event-stream: string | default | 基础 | proposed |
| `GET /vector/stores/{provider}/{db}/collections` | `listVectorCollections` | path:provider*, path:db*, query:page, query:size | — | 200: application/json: VectorCollectionPage | default | 基础 | proposed |
| `POST /vector/stores/{provider}/{db}/collections` | `createVectorCollection` | path:provider*, path:db* | application/json: CollectionCreate | 201: application/json: VectorCollectionView | default | 基础 | proposed |
| `GET /vector/stores/{provider}/{db}/collections/{name}` | `getVectorCollection` | path:provider*, path:db*, path:name* | — | 200: application/json: VectorCollectionView | default | 基础 | proposed |
| `DELETE /vector/stores/{provider}/{db}/collections/{name}` | `deleteVectorCollection` | path:provider*, path:db*, path:name* | — | 204: 无响应体 | default | 基础 | proposed |
| `GET /vector/stores/{provider}/{db}/collections/{name}/vectors` | `listVectorCollectionVectors` | path:provider*, path:db*, path:name*, query:page, query:size | — | 200: application/json: VectorItemPage | default | 基础 | proposed |
| `DELETE /vector/stores/{provider}/{db}/collections/{name}/vectors` | `deleteVectorCollectionVectors` | path:provider*, path:db*, path:name* | application/json: VectorDataDeleteRequest | 204: 无响应体 | default | 基础 | proposed |
| `GET /vector/stores/{provider}/{db}/collections/{name}/vectors/{vector_id}` | `getVectorCollectionVector` | path:provider*, path:db*, path:name*, path:vector_id* | — | 200: application/json: VectorItem | default | 基础 | proposed |
| `GET /knowledge-bases` | `listKnowledgeBases` | — | — | 200: application/json: array | — | 基础 | 缺失 |
| `POST /knowledge-bases` | `createKnowledgeBase` | — | application/json: KnowledgeBaseCreateRequest | 201: application/json: KnowledgeBaseView | 422 | 基础 | 缺失 |
| `GET /knowledge-bases/{kb_id}` | `getKnowledgeBase` | path:kb_id* | — | 200: application/json: KnowledgeBaseView | 422 | 基础 | 缺失 |
| `PATCH /knowledge-bases/{kb_id}` | `updateKnowledgeBase` | path:kb_id* | application/json: KnowledgeBaseUpdateRequest | 200: application/json: KnowledgeBaseView | 422 | 基础 | 缺失 |
| `POST /knowledge-bases/{kb_id}/graph-runtime` | `bindKnowledgeBaseGraphRuntime` | path:kb_id* | application/json: KnowledgeBaseGraphBindRequest | 200: application/json: KnowledgeBaseView | 422 | 基础 | 缺失 |
| `GET /knowledge-bases/{kb_id}/runtime` | `getKnowledgeBaseRuntime` | path:kb_id* | — | 200: application/json: object | 422 | 基础 | 缺失 |
| `GET /runtime-profiles` | `listRuntimeProfiles` | — | — | 200: application/json: array | — | 基础 | 缺失 |
| `POST /runtime-profiles` | `createRuntimeProfile` | — | application/json: ProfileCreateRequest | 201: application/json: ProfileView | 422 | 基础 | 缺失 |
| `POST /runtime-profiles/{profile_id}/versions` | `createRuntimeProfileVersion` | path:profile_id* | application/json: VersionCreateRequest | 201: application/json: VersionView | 422 | 基础 | 缺失 |
| `POST /runtime-profiles/versions/{version_id}/publish` | `publishRuntimeProfileVersion` | path:version_id* | application/json: VersionPublishRequest | 200: application/json: VersionView | 422 | 基础 | 缺失 |
| `GET /runtime-profiles/versions/{version_id}` | `getRuntimeProfileVersion` | path:version_id* | — | 200: application/json: VersionView | 422 | 基础 | 缺失 |
| `GET /knowledge-bases/config-options` | `listKnowledgeBaseConfigOptions` | — | — | 200: application/json: KBConfigOptions | default | 基础 | proposed |
| `POST /knowledge-bases/direct` | `createKnowledgeBaseDirect` | — | application/json: KBDirectConfigPayload | 200: application/json: KBDirectConfigResult | default | 基础 | proposed |
| `GET /knowledge-bases/{kb_id}/config` | `getKnowledgeBaseConfig` | path:kb_id* | — | 200: application/json: KBDirectConfigView | default | 基础 | proposed |
| `PUT /knowledge-bases/{kb_id}/config` | `updateKnowledgeBaseConfig` | path:kb_id* | application/json: KBDirectConfigPayload | 200: application/json: KBDirectConfigResult | default | 基础 | proposed |
| `GET /knowledge-bases/{kb_id}/index-revisions` | `listKnowledgeBaseIndexRevisions` | path:kb_id* | — | 200: application/json: array | default | 基础 | proposed |
| `POST /knowledge-bases/{kb_id}/documents` | `uploadKnowledgeBaseDocument` | path:kb_id* | multipart/form-data: object | 200: application/json: KBDocumentUploadResult | default | 基础 | proposed |
| `GET /knowledge-bases/{kb_id}/documents` | `listKnowledgeBaseDocuments` | path:kb_id* | — | 200: application/json: array | default | 基础 | proposed |
| `GET /knowledge-bases/{kb_id}/attempts/{attempt_id}` | `getKnowledgeBaseAttempt` | path:kb_id*, path:attempt_id* | — | 200: application/json: KBAttemptView | default | 基础 | proposed |
| `POST /knowledge-bases/{kb_id}/attempts/{attempt_id}/cancel` | `cancelKnowledgeBaseAttempt` | path:kb_id*, path:attempt_id* | — | 200: 无响应体 | default | 基础 | proposed |
| `POST /knowledge-bases/{kb_id}/attempts/{attempt_id}/retry` | `retryKnowledgeBaseAttempt` | path:kb_id*, path:attempt_id* | application/json: object | 200: 无响应体 | default | 基础 | proposed |
| `POST /knowledge-bases/{kb_id}/graph-builds` | `startKnowledgeBaseGraphBuild` | path:kb_id* | application/json: object | 200: application/json: KBGraphBuildView | default | 基础 | proposed |
| `GET /knowledge-bases/{kb_id}/graph-builds` | `listKnowledgeBaseGraphBuilds` | path:kb_id* | — | 200: application/json: array | default | 基础 | proposed |
| `POST /knowledge-bases/{kb_id}/graph-builds/{build_id}/pause` | `pauseKnowledgeBaseGraphBuild` | path:kb_id*, path:build_id* | — | 200: 无响应体 | default | 基础 | proposed |
| `POST /knowledge-bases/{kb_id}/graph-builds/{build_id}/cancel` | `cancelKnowledgeBaseGraphBuild` | path:kb_id*, path:build_id* | — | 200: 无响应体 | default | 基础 | proposed |
| `POST /knowledge-bases/{kb_id}/storage-migrations` | `createKnowledgeBaseStorageMigration` | path:kb_id* | application/json: object | 200: application/json: KBStorageMigrationView | default | 基础 | proposed |
| `GET /knowledge-bases/{kb_id}/storage-migrations` | `listKnowledgeBaseStorageMigrations` | path:kb_id* | — | 200: application/json: array | default | 基础 | proposed |
| `POST /knowledge-bases/{kb_id}/storage-migrations/{migration_id}/cancel` | `cancelKnowledgeBaseStorageMigration` | path:kb_id*, path:migration_id* | — | 200: 无响应体 | default | 基础 | proposed |

## graph（15 个操作）

| 方法与路径 | operationId | 参数（* 必填） | 请求体 | 2xx 响应 | 错误码 | 来源 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `GET /graph/entities` | `listGraphEntities` | query:page, query:size, query:q, query:graph_id | — | 200: application/json: GraphEntityPage | default | 基础 | proposed |
| `GET /graph/subgraph` | `getGraphSubgraph` | query:entity_id, query:hops | — | 200: application/json: GraphSubgraph | default | 基础 | proposed |
| `GET /graph/entities/{id}` | `getGraphEntity` | path:id* | — | 200: application/json: GraphEntity | default | 基础 | proposed |
| `PATCH /graph/entities/{id}` | `updateGraphEntity` | path:id* | application/json: EntityEditReq | 200: application/json: GraphEntity | default | 基础 | proposed |
| `DELETE /graph/entities/{id}` | `deleteGraphEntity` | path:id* | — | 204: 无响应体 | default | 基础 | proposed |
| `DELETE /graph/relations/{id}` | `deleteGraphRelation` | path:id* | — | 204: 无响应体 | default | 基础 | proposed |
| `POST /graph/entities/{id}/merges` | `mergeGraphEntities` | path:id* | application/json: EntityMergeReq | 200: application/json: GraphMergeResult | default | 基础 | proposed |
| `GET /graph/vocabulary` | `listGraphVocabulary` | — | — | 200: application/json: array | default | 基础 | proposed |
| `POST /graph/vocabulary` | `createGraphVocabularyType` | — | application/json: GraphSchemaTypeUpsert | 201: application/json: GraphVocabularyItem | default | 基础 | proposed |
| `GET /graph/vocabulary/defaults` | `getGraphVocabularyDefaults` | — | — | 200: application/json: array | default | 基础 | proposed |
| `DELETE /graph/vocabulary/{type_id}` | `deleteGraphVocabularyType` | path:type_id* | — | 204: 无响应体 | default | 基础 | proposed |
| `PATCH /graph/vocabulary/{type_id}/status` | `setGraphVocabularyTypeStatus` | path:type_id* | application/json: VocabularyStatusPatch | 200: application/json: GraphVocabularyItem | default | 基础 | proposed |
| `GET /graph/build-states` | `listGraphBuildStates` | query:page, query:size | — | 200: application/json: GraphBuildStatePage | default | 基础 | proposed |
| `GET /graph/status` | `getGraphStatus` | query:collection | — | 200: application/json: GraphStatus | default | 基础 | proposed |
| `POST /graph/cleanups` | `createGraphCleanup` | — | application/json: GraphCleanupRequest | 200: application/json: GraphCleanupResult | default | 基础 | proposed |

## qa（16 个操作）

| 方法与路径 | operationId | 参数（* 必填） | 请求体 | 2xx 响应 | 错误码 | 来源 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `GET /qa/sessions` | `listSessions` | query:page, query:size, query:sort, query:pinned | — | 200: application/json: PaginatedSessionResponse | 422 | G1 · qa 会话 | proposed |
| `POST /qa/sessions` | `createSession` | — | application/json: SessionCreate | 200: application/json: Session | 422 | G1 · qa 会话 | proposed |
| `GET /qa/sessions/{id}` | `getSession` | path:id* | — | 200: application/json: SessionDetail | 404, 422 | G1 · qa 会话 | proposed |
| `PATCH /qa/sessions/{id}` | `updateSession` | path:id* | application/json: SessionUpdate | 200: application/json: Session | 404, 422 | G1 · qa 会话 | proposed |
| `DELETE /qa/sessions/{id}` | `deleteSession` | path:id* | — | 204: 无响应体 | 404, 422 | G1 · qa 会话 | proposed |
| `GET /qa/presets` | `listPresets` | — | — | 200: application/json: array | 422 | G5 · Agent 预设 | proposed |
| `POST /qa/presets` | `createPreset` | — | application/json: PresetCreate | 200: application/json: Preset | 422 | G5 · Agent 预设 | proposed |
| `GET /qa/presets/{id}` | `getPreset` | path:id* | — | 200: application/json: Preset | 404, 422 | G5 · Agent 预设 | proposed |
| `PUT /qa/presets/{id}` | `updatePreset` | path:id* | application/json: PresetUpdate | 200: application/json: Preset | 404, 422 | G5 · Agent 预设 | proposed |
| `PATCH /qa/presets/{id}` | `patchPreset` | path:id* | application/json: PresetPatch | 200: application/json: Preset | 404, 422 | G5 · Agent 预设 | proposed |
| `DELETE /qa/presets/{id}` | `deletePreset` | path:id* | — | 204: 无响应体 | 404, 422 | G5 · Agent 预设 | proposed |
| `POST /qa/answers` | `submitQaAnswer` | — | application/json: QaAnswerRequest | 200: application/json: QaAnswerResult, text/event-stream: string | default, 422 | 基础 | proposed |
| `GET /qa/config` | `getQaConfig` | — | — | 200: application/json: QaConfig | default | 基础 | proposed |
| `PUT /qa/config` | `updateQaConfig` | — | application/json: UpdateQAConfigRequest | 200: application/json: QaConfig | default | 基础 | proposed |
| `GET /qa/config/presets` | `listQaConfigPresets` | — | — | 200: application/json: array | default | 基础 | proposed |
| `GET /qa/retrieval-modes` | `listQaRetrievalModes` | — | — | 200: application/json: RetrievalModes | default | 基础 | proposed |

## eval（15 个操作）

| 方法与路径 | operationId | 参数（* 必填） | 请求体 | 2xx 响应 | 错误码 | 来源 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `GET /eval/sets` | `listEvalSets` | query:page, query:size | — | 200: application/json: EvalSetPage | default | 基础 | proposed |
| `POST /eval/sets` | `createEvalSet` | — | application/json: EvalSetCreateReq, multipart/form-data: Body_upload_eval_set_api_v1_eval_sets_upload_post | 201: application/json: EvalSetResp | default | 基础 | proposed |
| `DELETE /eval/sets/{set_id}` | `deleteEvalSet` | path:set_id* | — | 204: 无响应体 | default | 基础 | proposed |
| `GET /eval/sets/template` | `downloadEvalSetTemplate` | — | — | 200: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet: string | default | 基础 | proposed |
| `GET /eval/sets/{set_id}/items` | `listEvalSetItems` | path:set_id*, query:page, query:size, query:status | — | 200: application/json: EvalSetItemPage | default | 基础 | proposed |
| `POST /eval/sets/{set_id}/items` | `addEvalSetItems` | path:set_id* | application/json: BulkAddItemsReq, multipart/form-data: Body_upload_items_to_set_api_v1_eval_sets__set_id__items_upload_post | 200: application/json: EvalItemsImportResult | default | 基础 | proposed |
| `DELETE /eval/sets/{set_id}/items/{item_id}` | `deleteEvalSetItem` | path:set_id*, path:item_id* | — | 204: 无响应体 | default | 基础 | proposed |
| `GET /eval/runs` | `listEvalRuns` | query:page, query:size, query:retrieval_mode, query:eval_set_id | — | 200: application/json: EvalRunPage | default | 基础 | proposed |
| `POST /eval/runs` | `createEvalRun` | — | application/json: EvalRunCreateReq | 201: application/json: EvalRunResp | default | 基础 | proposed |
| `GET /eval/runs/{run_id}` | `getEvalRun` | path:run_id* | — | 200: application/json: EvalRunResp | default | 基础 | proposed |
| `DELETE /eval/runs/{run_id}` | `deleteEvalRun` | path:run_id* | — | 204: 无响应体 | default | 基础 | proposed |
| `GET /eval/runs/{run_id}/items` | `listEvalRunItems` | path:run_id*, query:page, query:size, query:sort | — | 200: application/json: EvalRunItemPage | default | 基础 | proposed |
| `GET /eval/runs/{run_id}/items/{item_id}` | `getEvalRunItem` | path:run_id*, path:item_id* | — | 200: application/json: EvalRunItemDetailResp | default | 基础 | proposed |
| `POST /eval/runs/{run_id}/retries` | `retryEvalRun` | path:run_id* | — | 200: application/json: EvalRunResp | default | 基础 | proposed |
| `POST /eval/runs/{run_id}/cancel` | `cancelEvalRun` | path:run_id* | — | 204: 无响应体 | 404, 409, default | 基础 | 缺失 |

## system（3 个操作）

| 方法与路径 | operationId | 参数（* 必填） | 请求体 | 2xx 响应 | 错误码 | 来源 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `GET /system/middleware` | `getSystemMiddleware` | — | — | 200: application/json: array | 422 | G6 · 系统监控 | proposed |
| `GET /system/services` | `getSystemServices` | — | — | 200: application/json: array | 422 | G6 · 系统监控 | proposed |
| `GET /system/events` | `listSystemEvents` | query:page, query:size, query:sort, query:level | — | 200: application/json: PaginatedSystemEventResponse | 422 | G6 · 系统监控 | proposed |

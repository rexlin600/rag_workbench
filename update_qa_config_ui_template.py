import sys
import re

file_path = "graphrag_app/web/src/pages/graph-rag/configuration/QAConfigDefaults.vue"
with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

# 1. Update createEmptyConfig to include prompt_template_id
content = content.replace(
    "prompt_optimize: { llm_config_id: undefined, llm_parameters: {} }",
    "prompt_optimize: { llm_config_id: undefined, llm_parameters: {}, prompt_template_id: undefined }"
)

# 2. Update UI Template: Change show-prompt-template to true and bind template id
old_selector = """                  <LLMSceneSelector
                    v-model:llm-config-id="config.fast_llm_config.prompt_optimize.llm_config_id"
                    v-model:params="promptOptimizeLlmParametersEditor"
                    :show-prompt-template="false"
                    :llm-list="availableLLMs"
                    :loading-llm="loadingLLMs"
                    model-placeholder="不使用独立模型（默认沿用配置）"
                    @parse-error="promptOptimizeLlmParseError = $event"
                  />"""

new_selector = """                  <LLMSceneSelector
                    v-model:llm-config-id="config.fast_llm_config.prompt_optimize.llm_config_id"
                    v-model:params="promptOptimizeLlmParametersEditor"
                    v-model:prompt-template-id="config.fast_llm_config.prompt_optimize.prompt_template_id"
                    :show-prompt-template="true"
                    :llm-list="availableLLMs"
                    :template-list="availableTemplates"
                    :loading-llm="loadingLLMs"
                    :loading-templates="loadingTemplates"
                    model-placeholder="不使用独立模型（默认沿用配置）"
                    @parse-error="promptOptimizeLlmParseError = $event"
                  />"""

content = content.replace(old_selector, new_selector)

# 3. Update buildCurrentSnapshot to include prompt_template_id
content = content.replace(
    "llm_parameters: { ...promptOptimizeLlmParameters.value }",
    "llm_parameters: { ...promptOptimizeLlmParameters.value },\n      prompt_template_id: config.value.fast_llm_config.prompt_optimize.prompt_template_id"
)

# 4. Update loadCurrentConfig to include prompt_template_id
content = content.replace(
    "llm_parameters: fastLlm.prompt_optimize.llm_parameters || {}",
    "llm_parameters: fastLlm.prompt_optimize.llm_parameters || {},\n          prompt_template_id: fastLlm.prompt_optimize.prompt_template_id"
)

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)
print("QA Config UI template support updated.")

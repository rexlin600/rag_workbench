import fs from 'fs';
import path from 'path';

// Vue files directory
const vueDir = path.join(process.cwd(), 'src', 'pages');

// Files to fix
const filesToFix = [
  'config/ChunkingStrategies.vue',
  'config/EmbeddingModels.vue',
  'config/LLMConfig.vue',
  'config/Loaders.vue',
  'config/PromptTemplateManage.vue',
  'config/RerankModels.vue',
  'config/VectorDatabases.vue',
  'resource/CollectionManage.vue',
  'resource/LoadedDocuments.vue',
  'resource/VectorStores.vue',
  'workflow/DocumentChunk.vue',
  'workflow/DocumentLoad.vue',
  'workflow/DocumentRetrieval.vue',
  'workflow/VectorRetrieval.vue',
  'workflow/VectorStore.vue'
];

// Common fixes
const fixes = [
  {
    find: 'import JsonEditor from "@/components/ui/JsonEditor.vue";',
    replace: 'import JsonEditor from "@/components/ui/JsonEditor.vue";'
  },
  {
    find: 'import { useToast } from "@/composables/useToast";',
    replace: 'import { useToast } from "@/composables/useToast";'
  },
  {
    find: 'import { ChevronDown, Plus, X } from "lucide-vue-next";',
    replace: 'import { ChevronDown, Plus, X } from "lucide-vue-next";'
  },
  {
    find: 'const message =\n      error.response?.data?.detail || error.message || "操作失败，请稍后重试";',
    replace: 'const apiError = error as ApiError;\n    const message =\n      apiError.response?.data?.detail || apiError.message || "操作失败，请稍后重试";'
  }
];

filesToFix.forEach(file => {
  const filePath = path.join(vueDir, file);
  if (fs.existsSync(filePath)) {
    let content = fs.readFileSync(filePath, 'utf8');

    // Add ApiError import if not present
    if (!content.includes('import type { ApiError } from "@/types/api";')) {
      const importMatch = content.match(/} from "@\/services\/\w+Api";/);
      if (importMatch) {
        content = content.replace(
          importMatch[0],
          importMatch[0] + '\nimport type { ApiError } from "@/types/api";'
        );
      }
    }

    // Fix error handling
    content = content.replace(
      /} catch \(error: unknown\) \{\s+const message =\s+error\.response\?\.data\?\.detail \|\| error\.message \|\| "[^"]+";\s+toast\.error\(message\);\s+\}/g,
      (match) => {
        return match.replace(
          'const message =\n      error.response?.data?.detail || error.message || "操作失败，请稍后重试";',
          'const apiError = error as ApiError;\n    const message =\n      apiError.response?.data?.detail || apiError.message || "操作失败，请稍后重试";'
        );
      }
    );

    // Fix rerankTopK to rerankTopN
    content = content.replace(/rerankTopK/g, 'rerankTopN');

    // Fix Element type issues
    content = content.replace(
      /const minInput = ref<HTMLInputElement \| null>\(null\);/g,
      'const minInput = ref<HTMLInputElementWithMinValue | null>(null);'
    );
    content = content.replace(
      /const maxInput = ref<HTMLInputElement \| null>\(null\);/g,
      'const maxInput = ref<HTMLInputElementWithMinValue | null>(null);'
    );

    // Add ElementWithMinValue import if needed
    if (content.includes('ref<HTMLInputElementWithMinValue')) {
      if (!content.includes('import type { HTMLElementWithMinValue } from "@/types/api";')) {
        content = content.replace(
          'import type { ApiError } from "@/types/api";',
          'import type { ApiError, HTMLElementWithMinValue } from "@/types/api";'
        );
      }
    }

    fs.writeFileSync(filePath, content);
    console.log(`Fixed: ${file}`);
  }
});

console.log('All fixes applied!');
<template>
  <div class="home-page">
    <div v-if="readmeContent" class="readme-container">
      <div class="readme-content" v-html="renderedMarkdown"></div>
    </div>
    <div v-else class="empty-state">
      <div class="empty-icon">
        <BookOpen :size="48" />
      </div>
      <h3>欢迎使用 DocStudio</h3>
      <p>文档加载 / 切块 / 嵌入 / 入库 — 数据加工平台</p>
      <div class="empty-actions">
        <button class="btn btn-primary" @click="navigateToPipeline">开始使用</button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue';
import { useRouter } from 'vue-router';
import { marked } from 'marked';
import DOMPurify from 'dompurify';
import { BookOpen } from 'lucide-vue-next';

const router = useRouter();
const readmeContent = ref('');
const renderedMarkdown = ref('');

const loadReadme = async () => {
  try {
    const response = await fetch('/README.md');
    if (response.ok) {
      readmeContent.value = await response.text();
      // 配置 marked 选项
      marked.setOptions({
        breaks: true,
        gfm: true,
      });
      // 渲染 Markdown 并清理 HTML
      const html = await marked.parse(readmeContent.value);
      renderedMarkdown.value = DOMPurify.sanitize(html);
    }
  } catch (error) {
    console.log('README.md not found:', error);
  }
};

const navigateToPipeline = () => {
  router.push('/pipeline/document-load');
};

onMounted(() => {
  loadReadme();
});
</script>

<style scoped>
.home-page {
  width: 100%;
  height: 100%;
  min-height: 400px;
}

.readme-container {
  max-width: 900px;
  margin: 0 auto;
  padding: 2rem;
}

.readme-content {
  line-height: 1.6;
  color: #374151;
}

.readme-content :deep(h1) {
  font-size: 2rem;
  font-weight: 700;
  margin-bottom: 1rem;
  padding-bottom: 0.5rem;
  border-bottom: 1px solid #e5e7eb;
}

.readme-content :deep(h2) {
  font-size: 1.5rem;
  font-weight: 600;
  margin-top: 2rem;
  margin-bottom: 1rem;
  padding-bottom: 0.3rem;
  border-bottom: 1px solid #e5e7eb;
}

.readme-content :deep(h3) {
  font-size: 1.25rem;
  font-weight: 600;
  margin-top: 1.5rem;
  margin-bottom: 0.75rem;
}

.readme-content :deep(p) {
  margin-bottom: 1rem;
}

.readme-content :deep(code) {
  background-color: #f3f4f6;
  padding: 0.2rem 0.4rem;
  border-radius: 0.25rem;
  font-size: 0.875rem;
  font-family: 'Courier New', monospace;
}

.readme-content :deep(pre) {
  background-color: #1f2937;
  color: #f9fafb;
  padding: 1rem;
  border-radius: 0.5rem;
  overflow-x: auto;
  margin-bottom: 1rem;
}

.readme-content :deep(pre code) {
  background-color: transparent;
  color: inherit;
  padding: 0;
}

.readme-content :deep(ul),
.readme-content :deep(ol) {
  margin-left: 2rem;
  margin-bottom: 1rem;
}

.readme-content :deep(li) {
  margin-bottom: 0.5rem;
}

.readme-content :deep(a) {
  color: #3b82f6;
  text-decoration: underline;
}

.readme-content :deep(a:hover) {
  color: #2563eb;
}

.readme-content :deep(blockquote) {
  border-left: 4px solid #3b82f6;
  padding-left: 1rem;
  margin-left: 0;
  margin-bottom: 1rem;
  color: #6b7280;
  font-style: italic;
}

.readme-content :deep(table) {
  width: 100%;
  border-collapse: collapse;
  margin-bottom: 1rem;
}

.readme-content :deep(th),
.readme-content :deep(td) {
  border: 1px solid #e5e7eb;
  padding: 0.5rem;
  text-align: left;
}

.readme-content :deep(th) {
  background-color: #f9fafb;
  font-weight: 600;
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  min-height: 400px;
  text-align: center;
}

.empty-icon {
  color: #9ca3af;
  margin-bottom: 1rem;
}

.empty-state h3 {
  font-size: 1.5rem;
  font-weight: 600;
  margin-bottom: 0.5rem;
  color: #1f2937;
}

.empty-state p {
  color: #6b7280;
  margin-bottom: 2rem;
}

.empty-actions {
  display: flex;
  gap: 0.5rem;
}
</style>

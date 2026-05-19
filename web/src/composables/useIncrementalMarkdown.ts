import { ref, watch, type Ref, computed } from 'vue'

export function useIncrementalMarkdown(
  sourceText: Ref<string>,
  renderFn: (text: string) => string,
  chunkSize: number = 500
) {
  const stableHtml = ref('')
  const activeText = ref('')
  let stableTextLength = 0
  let previousFullText = ''

  const isInsideCodeBlock = (text: string, index: number) => {
    const prefix = text.substring(0, index)
    const matches = prefix.match(/```/g)
    return matches ? matches.length % 2 !== 0 : false
  }

  const findLastSafeBoundary = (text: string) => {
    // 优先寻找 \n\n
    let searchPos = text.length
    while (true) {
      const idx = text.lastIndexOf('\n\n', searchPos)
      if (idx === -1) break
      if (!isInsideCodeBlock(text, idx)) return idx + 2
      searchPos = idx - 1
    }

    // 其次寻找 \n
    searchPos = text.length
    while (true) {
      const idx = text.lastIndexOf('\n', searchPos)
      if (idx === -1) break
      if (!isInsideCodeBlock(text, idx)) return idx + 1
      searchPos = idx - 1
    }

    return -1
  }

  watch(sourceText, (newText) => {
    if (!newText) {
      stableHtml.value = ''
      activeText.value = ''
      stableTextLength = 0
      previousFullText = ''
      return
    }

    // 检查是否重置或发生非追加的修改
    if (newText.length < previousFullText.length || !newText.startsWith(previousFullText)) {
      stableHtml.value = ''
      activeText.value = newText
      stableTextLength = 0
    } else {
      activeText.value = newText.substring(stableTextLength)
    }
    
    previousFullText = newText

    // 当 activeText 超过 chunkSize 时，尝试提取可以固化的部分
    if (activeText.value.length > chunkSize) {
      const splitIndex = findLastSafeBoundary(activeText.value)
      if (splitIndex > 0) {
        const chunkToStable = activeText.value.substring(0, splitIndex)
        stableHtml.value += renderFn(chunkToStable)
        stableTextLength += splitIndex
        activeText.value = activeText.value.substring(splitIndex)
      }
    }
  }, { immediate: true })

  const renderedHtml = computed(() => {
    return stableHtml.value + (activeText.value ? renderFn(activeText.value) : '')
  })

  return { renderedHtml }
}

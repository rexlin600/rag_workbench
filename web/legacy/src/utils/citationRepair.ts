const SOURCE_FOOTER_HEADING_RE = /(?:^|\n)[ \t]*(?:#{1,6}[ \t]*)?原文依据[ \t]*[:：]?[ \t]*/
const CITATION_ONLY_LINE_RE = /^[ \t]*(?:\[(?:doc:\d+|mem)\][ \t]*)+$/i
const REFUSE_BODY_MAX_LEN = 24
const REFUSE_COMPACT_RE = /[\s*_`#>\[\]()（）：:。.!！,，;；?？-]/g
const REFUSE_EXACT = new Set([
  '无法回答上下文未提及',
  '无法答上下文未提',
  '根据提供的信息无法回答',
  '无法回答',
  '上下文未提及',
])
const REFUSE_STARTERS = ['无法回答', '无法答', '根据提供的信息无法回答']
const REFUSE_HEADING_RE = /^[#*_ \t]*(结论|回答|答案)[#*_ \t:：]*$/
const REFUSE_CONTRAST_RE = /(但|但是|不过|然而)/

function stripTrailingCitationOnlyLines(text: string): string {
  const lines = (text || '').split('\n')
  while (lines.length) {
    const stripped = lines[lines.length - 1].trim()
    if (!stripped || CITATION_ONLY_LINE_RE.test(stripped)) {
      lines.pop()
      continue
    }
    break
  }
  return lines.join('\n').replace(/\s+$/, '')
}

function stripSourceFooter(text: string): string {
  if (!text) return ''
  const match = SOURCE_FOOTER_HEADING_RE.exec(text)
  const body = match ? text.slice(0, match.index).replace(/\s+$/, '') : text
  return stripTrailingCitationOnlyLines(body)
}

function compactRefuseText(text: string): string {
  return (text || '').replace(REFUSE_COMPACT_RE, '')
}

function lastRefuseParagraph(text: string): string {
  let last = ''
  for (const raw of (text || '').split(/\n/)) {
    const line = raw.trim()
    if (!line || REFUSE_HEADING_RE.test(line)) continue
    last = line
  }
  return last
}

function isRefuseCompact(compact: string): boolean {
  if (!compact) return false
  if (REFUSE_CONTRAST_RE.test(compact)) return false
  if (REFUSE_EXACT.has(compact)) return true
  if (!REFUSE_STARTERS.some((starter) => compact.startsWith(starter))) return false
  return compact.length <= REFUSE_BODY_MAX_LEN || compact.includes('上下文未提及')
}

export function isContextRefuseAnswer(text: string): boolean {
  const body = stripSourceFooter(text || '')
  if (isRefuseCompact(compactRefuseText(body))) return true
  return isRefuseCompact(compactRefuseText(lastRefuseParagraph(body)))
}

export function repairAnswerCitations(
  answer: string,
  _reasoning = '',
  memoryUsed = false
): string {
  if (!answer) return answer

  let repaired = answer
    .replace(/`(\[(?:doc:\d+|mem|ltm)\])`/gi, '$1')
    .replace(/【doc:(\d+)】/gi, '[doc:$1]')
    .replace(/［doc:(\d+)］/gi, '[doc:$1]')
    .replace(/【mem】/gi, '[mem]')

  repaired = stripSourceFooter(repaired)

  if (isContextRefuseAnswer(repaired)) {
    return repaired
  }

  if (!memoryUsed) {
    repaired = repaired.replace(/\s*\[mem\]/gi, '')
  }

  return repaired
}

import { useEffect, useRef, useState } from 'react'
import { MoreHorizontal, Play } from 'lucide-react'
import type { LLMConfigView, PromptView } from '@/api/generated/model'
import type { RoleBinding, RoleDef } from '@/features/system/llmRoles'

/** 角色卡（原型 qa-agents.html .role-card 直译）：名称/徽章/职责 + 绑定摘要 + 配置入口。 */
export function RoleCard({
  def,
  binding,
  llmById,
  promptById,
  saving,
  onOpen,
  onToggle,
  onTest,
}: {
  def: RoleDef
  binding: RoleBinding
  llmById: Map<number, LLMConfigView>
  promptById: Map<number, PromptView>
  saving: boolean
  onOpen: () => void
  onToggle: (next: boolean) => void
  onTest: () => void
}) {
  const [menuOpen, setMenuOpen] = useState(false)
  const menuRef = useRef<HTMLDivElement | null>(null)
  const Icon = def.icon

  useEffect(() => {
    if (!menuOpen) return
    const onDocClick = (e: globalThis.MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuOpen(false)
    }
    document.addEventListener('click', onDocClick)
    return () => document.removeEventListener('click', onDocClick)
  }, [menuOpen])

  const llm = binding.llmConfigId != null ? llmById.get(binding.llmConfigId) : undefined
  const prompt = binding.promptTemplateId != null ? promptById.get(binding.promptTemplateId) : undefined
  const llmName = llm ? llm.model_display_name || llm.model_name : '未绑定'
  const promptName = prompt?.template_name ?? '未绑定'
  const temperature = typeof binding.params.temperature === 'number' ? binding.params.temperature : null

  return (
    <div
      className={`card role-card${binding.enabled ? '' : ' off'}`}
      data-role={def.key}
      onClick={(e) => {
        if ((e.target as Element).closest('.switch, .btn, .dropdown, label, a')) return
        onOpen()
      }}
    >
      <div className="pc-h">
        <span className="pc-ic">
          <Icon className="ic-lg" aria-hidden />
        </span>
        <div className="flex1" style={{ minWidth: 0 }}>
          <div className="row" style={{ gap: 8 }}>
            <h3 style={{ margin: 0 }}>{def.name}</h3>
            <span className="badge neutral">{def.badge}</span>
          </div>
        </div>
        <label title={def.required ? '必选角色（链路强制启用）' : '启用 / 停用'}>
          <input
            type="checkbox"
            role="switch"
            className="switch"
            checked={binding.enabled}
            disabled={def.required || saving}
            aria-label={`启用 ${def.name}`}
            onChange={(e) => onToggle(e.target.checked)}
            onClick={(e) => e.stopPropagation()}
          />
        </label>
      </div>
      <div className="pc-b">
        <p>{def.desc}</p>
      </div>
      <div className="pc-f">
        <span className="metrics num">
          <span>{llmName}</span>
          <span className="sep">·</span>
          <span>{promptName}</span>
          <span className="sep">·</span>
          温度 <span>{temperature != null ? temperature : '—'}</span>
        </span>
        <button className="btn sm" onClick={onOpen}>
          配置
        </button>
        <div className={`dropdown${menuOpen ? ' open' : ''}`} ref={menuRef}>
          <button
            className="btn sm ghost icon"
            onClick={(e) => {
              e.stopPropagation()
              setMenuOpen((o) => !o)
            }}
            aria-label={`${def.name} 更多操作`}
            aria-expanded={menuOpen}
          >
            <MoreHorizontal className="ic" aria-hidden />
          </button>
          <div className="menu">
            <button
              className="item"
              onClick={(e) => {
                e.stopPropagation()
                setMenuOpen(false)
                onTest()
              }}
            >
              <Play className="ic ic-sm" aria-hidden />
              测试角色
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

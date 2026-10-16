import type { LLMConfigView, PromptView } from '@/api/generated/model'
import { ModelMgmtProviderIcon } from '@/features/model-management/components/ModelMgmtProviderIcon'
import type { RoleBinding, RoleDef } from '@/features/system/llmRoles'

/** 任务卡（原型 qa-agents.html .role-card 直译）：名称/徽章/职责 + 绑定摘要 + 新建/编辑/启停/删除。
 *
 * binding=null 表示该 task_type 尚无任务记录（显示「新建」入口，不显示启停开关）。 */
export function RoleCard({
  def,
  binding,
  llmById,
  promptById,
  saving,
  onOpen,
  onToggle,
  onRemove,
}: {
  def: RoleDef
  binding: RoleBinding | null
  llmById: Map<number, LLMConfigView>
  promptById: Map<number, PromptView>
  saving: boolean
  onOpen: () => void
  onToggle: (next: boolean) => void
  onRemove: () => void
}) {
  const Icon = def.icon
  const created = binding != null
  const llm = binding?.llmConfigId != null ? llmById.get(binding.llmConfigId) : undefined
  const prompt =
    binding?.promptTemplateId != null ? promptById.get(binding.promptTemplateId) : undefined
  const llmName = llm ? llm.model_display_name || llm.model_name : '未绑定'
  const promptName = prompt?.template_name ?? '未绑定'
  const temperature =
    typeof binding?.params.temperature === 'number' ? binding.params.temperature : null

  return (
    <div
      className={`card role-card${created && binding.enabled ? '' : ' off'}`}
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
            <span className="badge neutral">
              {created ? def.badge : '未配置'}
            </span>
          </div>
        </div>
        {created && (
          <label title="启用 / 停用（停用后消费方按未配置回退）">
            <input
              type="checkbox"
              role="switch"
              className="switch"
              checked={binding.enabled}
              disabled={saving}
              aria-label={`启用 ${def.name}`}
              onChange={(e) => onToggle(e.target.checked)}
              onClick={(e) => e.stopPropagation()}
            />
          </label>
        )}
      </div>
      <div className="pc-b">
        <p>{def.desc}</p>
      </div>
      <div className="pc-f">
        {created ? (
          <span className="metrics num">
            <span className="row" style={{ gap: 5 }}>
              {llm && <ModelMgmtProviderIcon provider={llm.provider} size="xs" />}
              {llmName}
            </span>
            <span className="sep">·</span>
            <span>{promptName}</span>
            <span className="sep">·</span>
            温度 <span>{temperature != null ? temperature : '—'}</span>
          </span>
        ) : (
          <span className="metrics muted">尚未创建任务，消费方按未配置回退</span>
        )}
        <div className="row" style={{ gap: 6 }}>
          <button className="btn sm" onClick={onOpen}>
            {created ? '配置' : '新建'}
          </button>
          {created && (
            <button className="btn sm" disabled={saving} onClick={onRemove}>
              删除
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

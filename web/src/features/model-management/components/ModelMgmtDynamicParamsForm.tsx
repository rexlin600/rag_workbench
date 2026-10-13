/**
 * DynamicParamsForm · 目录快照「支持参数」驱动的默认参数表单。
 * 目录契约无 supported_openai_params 字段，参数集按原型口径预设（lib/catalog.ts ParamFieldSpec）。
 */
import type { ParamFieldSpec } from '../lib/catalog'

function coerce(field: ParamFieldSpec, raw: string): unknown {
  if (field.type === 'number') {
    const n = Number.parseFloat(raw)
    return Number.isFinite(n) ? n : undefined
  }
  if (field.options?.includes('true') && field.options.includes('false')) {
    if (raw === 'true') return true
    if (raw === 'false') return false
  }
  return raw
}

export function ModelMgmtDynamicParamsForm({
  fields,
  values,
  onChange,
  columns = 3,
}: {
  fields: ParamFieldSpec[]
  values: Record<string, unknown>
  onChange: (values: Record<string, unknown>) => void
  columns?: 2 | 3
}) {
  if (!fields.length) return null
  return (
    <>
      <div className={`form-grid${columns === 2 ? ' two-col' : ''}`} style={columns === 2 ? { gridTemplateColumns: 'repeat(2, minmax(0, 1fr))' } : undefined}>
        {fields.map((f) => {
          const value = values[f.name]
          return (
            <div key={f.name}>
              <span className="label mono">{f.label}</span>
              {f.type === 'select' ? (
                <select
                  className="select"
                  aria-label={f.label}
                  value={String(value ?? f.options?.[0] ?? '')}
                  onChange={(e) => onChange({ ...values, [f.name]: coerce(f, e.target.value) })}
                >
                  {f.options?.map((opt) => (
                    <option key={opt} value={opt}>
                      {f.optionLabels?.[opt] ?? opt}
                    </option>
                  ))}
                </select>
              ) : (
                <input
                  className="input num"
                  type="number"
                  aria-label={f.label}
                  step={f.step}
                  min={f.min}
                  max={f.max}
                  value={value === undefined || value === null ? '' : String(value)}
                  onChange={(e) => onChange({ ...values, [f.name]: coerce(f, e.target.value) })}
                />
              )}
            </div>
          )
        })}
      </div>
      <span className="help">
        参数项由目录快照的 <code>supported_openai_params</code> 口径生成，默认值取快照值，可改
      </span>
    </>
  )
}

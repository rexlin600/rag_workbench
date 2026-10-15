/** 统一文件选择组件：单块虚线拖拽区——点击 = 打开文件选择，拖入 = 直接读取；
 *  选中后原地变为文件卡（文件名 + 附加信息 + 移除），不再叠放独立「选择文件」按钮。
 *  评估题集上传/导入共用，后续上传场景优先复用本组件。 */
import { useRef, useState, type ChangeEvent, type DragEvent, type KeyboardEvent, type ReactNode } from 'react'
import { FileText, Upload, X } from 'lucide-react'

export function FileDropzone({
  file,
  onFile,
  accept = '.jsonl,.csv,.json,application/json,text/csv',
  title = '点击选择或拖拽文件到此处',
  hint,
  fileExtra,
}: {
  file: File | null
  onFile: (f: File | null) => void
  accept?: string
  title?: string
  hint?: ReactNode
  /** 选中文件后的附加信息（如解析行数），以徽章显示在文件名后。 */
  fileExtra?: string
}) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)

  const openPicker = () => inputRef.current?.click()

  const onDrop = (e: DragEvent) => {
    e.preventDefault()
    setDragging(false)
    const f = e.dataTransfer?.files?.[0]
    if (f) onFile(f)
  }

  const onPick = (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0] ?? null
    e.target.value = ''
    if (f) onFile(f)
  }

  return (
    <div
      role="button"
      tabIndex={0}
      aria-label={title}
      onClick={openPicker}
      onKeyDown={(e: KeyboardEvent) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          openPicker()
        }
      }}
      onDragOver={(e) => {
        e.preventDefault()
        setDragging(true)
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={onDrop}
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 6,
        padding: '22px 16px',
        textAlign: 'center',
        cursor: 'pointer',
        border: `1.5px ${dragging ? 'solid var(--primary)' : 'dashed var(--input)'}`,
        borderRadius: 'var(--radius-sm)',
        background: dragging ? 'color-mix(in oklab, var(--primary) 6%, var(--card))' : 'var(--secondary)',
        color: dragging ? 'var(--primary)' : 'var(--muted-fg)',
        transition: 'border-color .12s, background .12s',
      }}
    >
      {file ? (
        <>
          <span
            className="row"
            style={{ gap: 8, maxWidth: '100%', color: 'var(--foreground)', fontSize: 13 }}
            onClick={(e) => e.stopPropagation()}
          >
            <FileText className="ic ic-sm" style={{ color: 'var(--primary)', flex: 'none' }} />
            <span className="truncate" style={{ fontWeight: 600 }} title={file.name}>
              {file.name}
            </span>
            {fileExtra ? (
              <span className="badge neutral" style={{ flex: 'none' }}>
                {fileExtra}
              </span>
            ) : null}
            <button
              type="button"
              title="移除文件"
              aria-label="移除文件"
              onClick={(e) => {
                e.stopPropagation()
                onFile(null)
              }}
              style={{
                display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
                width: 18, height: 18, borderRadius: '50%', flex: 'none',
                border: 'none', padding: 0, background: 'var(--border)', color: 'var(--muted-fg)', cursor: 'pointer',
              }}
            >
              <X style={{ width: 10, height: 10 }} />
            </button>
          </span>
          {hint ? <span style={{ fontSize: 12 }}>{hint}</span> : <span style={{ fontSize: 12 }}>点击可重新选择文件</span>}
        </>
      ) : (
        <>
          <Upload style={{ width: 20, height: 20, opacity: 0.8 }} />
          <span style={{ color: 'var(--foreground)' }}>{title}</span>
          {hint ? <span style={{ fontSize: 12 }}>{hint}</span> : null}
        </>
      )}
      <input ref={inputRef} type="file" accept={accept} hidden onChange={onPick} />
    </div>
  )
}

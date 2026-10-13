/** 404（原型 not-found.html）。 */
export function Component() {
  return (
    <main className="page">
      <div className="card" style={{ maxWidth: 480, margin: '12vh auto', padding: 32, textAlign: 'center' }}>
        <div className="num" style={{ fontSize: 40, fontWeight: 700, color: 'var(--muted-fg)' }}>404</div>
        <h2 style={{ marginTop: 8 }}>页面不存在</h2>
        <p className="muted">地址可能已变更，或链接有误。</p>
        <a className="btn" href="/workbench/chat" style={{ marginTop: 12 }}>回到知识问答</a>
      </div>
    </main>
  )
}

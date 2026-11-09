/**
 * PromptsManagePage — /prompts（配置中心 · 提示词管理独立页）。
 *
 * 提示词模板自「模型管理」一级页签拆分为独立导航页（R6 改造，与凭据库拆分同款）：
 * 页面不保留「模型配置 / 提示词模板」一级页签，直接承载模板列表（PromptsPage）。
 * 旧深链 /models?tab=prompts 与旧路由 /models/prompts 均重定向至本页；
 * 问答预设 / 任务模型运行时引用模板，模板全局公用不与具体模型绑定。
 */
import { PromptsPage } from './PromptsPage'

export function Component() {
  return (
    <div className="app-page mm">
      <header className="page-head">
        <div className="spread">
          <div>
            <h1>提示词管理</h1>
            <p className="sub">提示词模板集中维护；问答预设与任务模型运行时引用，模板全局公用不绑定具体模型。</p>
          </div>
        </div>
      </header>

      <main className="content">
        <PromptsPage />
      </main>
    </div>
  )
}

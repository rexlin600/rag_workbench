import { Component } from 'react'
import type { ErrorInfo, ReactNode } from 'react'
import { RotateCcw, Home, Copy } from 'lucide-react'

interface Props {
  children: ReactNode
}

interface State {
  error: Error | null
}

/** 域级错误界（方案 A §1）：恢复路径 = 重试 / 回首页 / 复制错误信息。 */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null }

  static getDerivedStateFromError(error: Error): State {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('[ErrorBoundary]', error, info.componentStack)
  }

  private reset = () => this.setState({ error: null })

  private copy = () => {
    if (this.state.error) {
      void navigator.clipboard?.writeText(
        `${this.state.error.message}\n${this.state.error.stack ?? ''}`,
      )
    }
  }

  render() {
    if (!this.state.error) return this.props.children
    return (
      <div className="page" role="alert">
        <div className="card" style={{ maxWidth: 560, margin: '10vh auto', padding: 24 }}>
          <h2>页面出现异常</h2>
          <p className="muted" style={{ marginTop: 8, wordBreak: 'break-all' }}>
            {this.state.error.message}
          </p>
          <div className="row" style={{ marginTop: 16 }}>
            <button className="btn" onClick={this.reset}>
              <RotateCcw className="ic ic-sm" /> 重试
            </button>
            <a className="btn ghost" href="/">
              <Home className="ic ic-sm" /> 回首页
            </a>
            <button className="btn ghost" onClick={this.copy}>
              <Copy className="ic ic-sm" /> 复制错误
            </button>
          </div>
        </div>
      </div>
    )
  }
}

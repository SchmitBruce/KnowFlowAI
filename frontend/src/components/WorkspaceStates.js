import React from 'react';

/**
 * 顶层错误边界：任何子树渲染异常都只替换该子树，避免整页白屏。
 * 重试按钮原地复位，让用户不必刷新页面。
 */
export class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
    this.reset = this.reset.bind(this);
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch(error, info) {
    if (this.props.onError) this.props.onError(error, info);
  }

  reset() {
    this.setState({ hasError: false });
    if (this.props.onReset) this.props.onReset();
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="error-boundary" role="alert">
          <h1>界面遇到问题</h1>
          <p>当前模块渲染失败，工作空间的其他入口仍然可用。可以尝试重新加载该模块。</p>
          <button type="button" className="primary-button" onClick={this.reset}>
            重试
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

/** 与真实布局等高的加载占位，禁止使用全屏遮罩转圈。 */
export function SkeletonBlock({ width = '100%', height = 16, className = '', style }) {
  return (
    <div
      className={`skeleton-block${className ? ` ${className}` : ''}`}
      style={{ width, height, ...style }}
      aria-busy="true"
      aria-label="正在加载"
    />
  );
}

export function EmptyStatePanel({ title, description, actionLabel, onAction }) {
  return (
    <div className="state-panel empty-state-panel">
      <h2 className="state-title">{title}</h2>
      {description ? <p className="state-description">{description}</p> : null}
      {actionLabel && onAction ? (
        <button type="button" className="primary-button" onClick={onAction}>
          {actionLabel}
        </button>
      ) : null}
    </div>
  );
}

export function InlineErrorPanel({ message, onRetry }) {
  return (
    <div className="inline-error-panel" role="alert">
      <span>{message}</span>
      {onRetry ? (
        <button type="button" className="inline-button" onClick={onRetry}>
          重试
        </button>
      ) : null}
    </div>
  );
}

/** 离线兜底提示只在生成类工作台的模型选择器旁出现，不在壳体顶部悬挂告警。 */
export function OfflineModeBadge() {
  return (
    <span
      className="offline-mode-badge"
      title="服务端未配置大模型密钥，当前采用确定性检索与抽取式生成兜底"
    >
      离线检索模式
    </span>
  );
}

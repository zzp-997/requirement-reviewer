import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.jsx';
import { MotionProvider } from './lib/motion.jsx';
import { TooltipProvider } from './components/OverflowTooltip.jsx';
import './styles.css';

// Avoid development-only duplicate initial reads from StrictMode; actions are explicit.
class ErrorBoundary extends React.Component {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? (
      <main className="fatal-error">
        <h1>页面暂时无法显示</h1>
        <p>请刷新页面后查看已保存的记录。</p>
        <button className="btn btn-primary" onClick={() => location.reload()}>
          重新加载页面
        </button>
      </main>
    ) : (
      this.props.children
    );
  }
}
createRoot(document.getElementById('root')).render(
  <ErrorBoundary>
    <MotionProvider>
      <TooltipProvider>
        <App />
      </TooltipProvider>
    </MotionProvider>
  </ErrorBoundary>,
);

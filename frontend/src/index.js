import React from 'react';
import ReactDOM from 'react-dom/client';
// Hallmark 令牌必须先于任何页面样式加载，保证所有组件共享同一套 Dose 变量。
import './tokens.css';
import './index.css';
import App from './App';

const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);


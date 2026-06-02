/**
 * main.jsx — 应用入口
 *
 * 这是浏览器加载的第一个 JS 文件。
 * 它把 <App /> 组件渲染到 index.html 里的 <div id="root"> 上。
 */

import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";

// createRoot 是 React 18 的新 API
ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);

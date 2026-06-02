/**
 * hooks/useChat.js — 聊天状态管理 Hook
 *
 * 什么是 Hook？它就是 React 中"带状态的函数"。
 * 组件调用 useChat() 就能拿到 messages、sendMessage 等，
 * 而不需要把状态散落在很多地方。
 *
 * 涉及的概念：
 *   useState  → 声明一个状态变量（变了界面就自动更新）
 *   useRef    → 引用一个不会触发重渲染的"盒子"
 *   useCallback → 让函数引用稳定，避免子组件无谓的重渲染
 */

import { useState, useRef, useCallback } from "react";
import { sendMessageStream, resetChat as apiReset } from "../api/chat";

/**
 * 自定义 Hook：管理对话状态
 *
 * @returns {{
 *   messages: Array<{role: string, content: string, route?: string}>,
 *   isLoading: boolean,
 *   sendMessage: (text: string) => void,
 *   reset: () => void,
 * }}
 */
export function useChat() {
  // ── 状态 ──────────────────────────────────────────
  // messages 是消息数组，每次 setMessages 都会触发界面更新
  const [messages, setMessages] = useState([]);
  // isLoading 表示是否正在等待回复
  const [isLoading, setIsLoading] = useState(false);

  // useRef 就像一个不会触发重渲染的"抽屉"
  // 这里用它保存当前 assistant 消息的索引，在流式追加时不会因为闭包问题拿到旧值
  const assistantIdxRef = useRef(-1);

  // ── 发消息 ────────────────────────────────────────
  const sendMessage = useCallback((text) => {
    if (!text.trim()) return;

    // 1. 添加用户消息
    const userMsg = { role: "user", content: text };
    setMessages((prev) => [...prev, userMsg]);

    // 2. 预留一条 assistant 空消息（后续流式填入）
    const assistantMsg = { role: "assistant", content: "", route: "" };
    setMessages((prev) => {
      const next = [...prev, assistantMsg];
      assistantIdxRef.current = next.length - 1;
      return next;
    });

    setIsLoading(true);

    // 3. 发起流式请求
    sendMessageStream(text, {
      // 收到路由元数据
      onMeta: (route) => {
        setMessages((prev) => {
          const next = [...prev];
          const idx = assistantIdxRef.current;
          if (idx >= 0 && idx < next.length) {
            next[idx] = { ...next[idx], route };
          }
          return next;
        });
      },
      // 收到一个字符
      onToken: (char) => {
        setMessages((prev) => {
          const next = [...prev];
          const idx = assistantIdxRef.current;
          if (idx >= 0 && idx < next.length) {
            next[idx] = { ...next[idx], content: next[idx].content + char };
          }
          return next;
        });
      },
      // 流结束
      onDone: () => {
        setIsLoading(false);
      },
      // 出错
      onError: (err) => {
        console.error("Chat stream error:", err);
        setMessages((prev) => {
          const next = [...prev];
          const idx = assistantIdxRef.current;
          if (idx >= 0 && idx < next.length) {
            next[idx] = { ...next[idx], content: "抱歉，出错了：" + err.message };
          }
          return next;
        });
        setIsLoading(false);
      },
    });
  }, []);

  // ── 重置会话 ──────────────────────────────────────
  const reset = useCallback(() => {
    apiReset().catch(console.error);
    setMessages([]);
    setIsLoading(false);
    assistantIdxRef.current = -1;
  }, []);

  return { messages, isLoading, sendMessage, reset };
}

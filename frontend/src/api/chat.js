/**
 * api/chat.js — 网络层封装
 *
 * 职责：和后端 API 通信，不涉及 React 状态
 * 这里只做两件事：发请求、返回数据
 */

// 工具：获取或创建 session_id（存 localStorage，刷新后不会丢）
function getSessionId() {
  let sid = localStorage.getItem("crm_session_id");
  if (!sid) {
    sid = crypto.randomUUID();
    localStorage.setItem("crm_session_id", sid);
  }
  return sid;
}

// 通用请求头
function headers() {
  return {
    "Content-Type": "application/json",
    "X-Session-Id": getSessionId(),
  };
}

/**
 * 同步对话 — 一次拿到完整回复
 * @param {string} message
 * @returns {Promise<{reply: string, route: string}>}
 */
export async function sendMessage(message) {
  const res = await fetch("/api/chat", {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ message }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

/**
 * 流式对话 — 通过 SSE 逐字符推送回复
 *
 * @param {string} message
 * @param {object} callbacks
 * @param {(token: string) => void} callbacks.onToken  收到一个字符时回调
 * @param {(route: string) => void} callbacks.onMeta   收到路由信息时回调
 * @param {() => void} callbacks.onDone                流结束时回调
 * @param {(err: Error) => void} callbacks.onError      出错时回调
 */
export function sendMessageStream(message, callbacks) {
  const { onToken, onMeta, onDone, onError } = callbacks;

  fetch("/api/chat/stream", {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ message }),
  })
    .then(async (response) => {
      if (!response.ok) throw new Error(`HTTP ${response.status}`);

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });

        // SSE 协议：event: xxx\ndata: xxx\n\n
        const lines = buffer.split("\n");
        // 保留最后一个不完整的块
        buffer = lines.pop() || "";

        let currentEvent = "";
        for (const line of lines) {
          if (line.startsWith("event: ")) {
            currentEvent = line.slice(7).trim();
          } else if (line.startsWith("data: ")) {
            const data = line.slice(6);
            if (currentEvent === "meta") {
              onMeta && onMeta(data);
            } else if (currentEvent === "token") {
              onToken && onToken(data);
            } else if (currentEvent === "done") {
              onDone && onDone();
            }
          }
        }
      }
    })
    .catch((err) => {
      onError && onError(err);
    });
}

/**
 * 重置当前会话
 */
export async function resetChat() {
  await fetch("/api/chat/reset", {
    method: "POST",
    headers: headers(),
  });
}

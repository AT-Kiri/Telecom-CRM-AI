"""FastAPI 后端 — 为 Telecom CRM 提供聊天 API"""

import sys
import os

# 保证从项目根目录能导入 src/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import asyncio
import uuid
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from backend.session_manager import SessionManager

app = FastAPI(title="Telecom CRM AI", version="1.0.0")
sessions = SessionManager()

# CORS — 开发时前端用不同端口时需要
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── 请求模型 ────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    message: str


# ── 工具函数 ────────────────────────────────────────────────────
def _get_session_id(request: Request) -> str:
    """从请求头获取 session_id，缺失则生成新 ID（前端首次访问时生成）"""
    sid = request.headers.get("X-Session-Id", "")
    if not sid:
        sid = str(uuid.uuid4())
    return sid


# ── API 端点 ────────────────────────────────────────────────────

@app.post("/api/chat")
def chat(req: ChatRequest, request: Request):
    """
    同步对话接口
    返回 { "reply": "...", "route": "套餐咨询" }
    """
    session_id = _get_session_id(request)
    agent = sessions.get_or_create(session_id)
    reply = agent.chat(req.message)
    return {"reply": reply, "route": agent.last_route_name}


@app.post("/api/chat/stream")
async def chat_stream(req: ChatRequest, request: Request):
    """
    SSE 流式对话接口

    第一阶段实现（零后端改造）：
      1. 先调用 agent.chat() 拿到完整回复
      2. 发送一个 meta 事件（含路由名）
      3. 逐字符推送 token 事件
      4. 发送 done 事件
    """
    session_id = _get_session_id(request)
    agent = sessions.get_or_create(session_id)

    # 先同步拿到完整回复
    loop = asyncio.get_event_loop()
    reply = await loop.run_in_executor(None, agent.chat, req.message)

    async def event_generator():
        # 第一帧：路由信息
        yield {"event": "meta", "data": agent.last_route_name}
        # 逐字符推送
        for char in reply:
            yield {"event": "token", "data": char}
            await asyncio.sleep(0.02)  # 20ms 间隔，模拟打字效果
        yield {"event": "done", "data": ""}

    return EventSourceResponse(event_generator())


@app.post("/api/chat/reset")
def reset(request: Request):
    """重置当前 session 的对话状态"""
    session_id = _get_session_id(request)
    ok = sessions.reset(session_id)
    return {"ok": ok, "session_id": session_id}


# ── 前端静态文件服务 ──────────────────────────────────────────

# 构建产物的路径
_FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


@app.get("/")
def serve_index():
    """提供前端 SPA 入口"""
    index = _FRONTEND_DIST / "index.html"
    if index.exists():
        return FileResponse(str(index))
    return {"error": "前端尚未构建，请先执行 cd frontend && npm run build"}


@app.get("/assets/{path:path}")
def serve_assets(path: str):
    """提供前端静态资源"""
    asset = _FRONTEND_DIST / "assets" / path
    if asset.exists():
        return FileResponse(str(asset))
    return {"error": f"资源 {path} 不存在"}

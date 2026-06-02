"""Session 管理器 — 管理多轮对话的 UnifiedAgent 实例"""

import time
from typing import Optional
from src.unified_agent import UnifiedAgent


class SessionManager:
    """内存 session 管理器，按 session_id 缓存 UnifiedAgent 实例"""

    def __init__(self, max_sessions: int = 100):
        self._sessions: dict[str, UnifiedAgent] = {}
        self._created_at: dict[str, float] = {}
        self._max_sessions = max_sessions

    def get_or_create(self, session_id: str) -> UnifiedAgent:
        """获取或创建 session，超上限时淘汰最旧的"""
        if session_id in self._sessions:
            return self._sessions[session_id]

        # 淘汰最旧
        if len(self._sessions) >= self._max_sessions:
            oldest = min(self._created_at, key=self._created_at.get)
            del self._sessions[oldest]
            del self._created_at[oldest]

        agent = UnifiedAgent()
        self._sessions[session_id] = agent
        self._created_at[session_id] = time.time()
        return agent

    def reset(self, session_id: str) -> bool:
        """重置指定 session，删除其 agent 实例"""
        if session_id in self._sessions:
            del self._sessions[session_id]
            del self._created_at[session_id]
            return True
        return False

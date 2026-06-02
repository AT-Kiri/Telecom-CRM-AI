"""应用配置"""

import os
from dotenv import load_dotenv

load_dotenv()

# DeepSeek LLM
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-chat"

# DashScope Embedding
DASHSCOPE_API_KEY = os.environ.get("DASHSCOPE_API_KEY", "")
DASHSCOPE_EMBEDDING_MODEL = "text-embedding-v2"

# Database
DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "crm.db")

# Vector Store
VECTOR_STORE_PATH = os.path.join(
    os.path.dirname(__file__), "..", "data", "chroma_db"
)

# RAG
RETRIEVER_TOP_K = 5
RERANKER_TOP_K = 3

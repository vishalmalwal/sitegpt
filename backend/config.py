"""Central configuration, loaded from environment / .env."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # LLM (default: fully local & free via Ollama)
    llm_provider: str = "ollama"                 # "ollama" (free/local) or "anthropic"
    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"               # pull once: `ollama pull llama3.1`
    llm_timeout: int = 180                        # local models can be slow to load
    # Optional paid fallback (only used if llm_provider="anthropic"):
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-6"

    # Local models
    embed_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    rerank_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    # Storage
    db_path: str = "./data/app.db"

    # Crawl / chunk / retrieval
    crawl_max_pages: int = 40
    crawl_timeout: int = 15
    # A descriptive User-Agent. Sites like Wikipedia return HTTP 403 for generic bots,
    # so this includes "bot" + a contact URL. Put your own GitHub/email here for best results.
    crawl_user_agent: str = "SiteGPTBot/1.0 (local RAG demo; +https://github.com/vishalmalwal/sitegpt)"
    chunk_size: int = 220
    chunk_overlap: int = 40
    retrieve_top_k: int = 20
    rerank_top_n: int = 5
    hybrid_alpha: float = 0.5

    allowed_origins: str = "*"

    @property
    def origins_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


settings = Settings()

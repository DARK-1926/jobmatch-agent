"""All settings in one place, read from env / .env (pydantic-settings)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://jobmatch:jobmatch@localhost:55433/jobmatch"
    redis_url: str = "redis://localhost:56380/0"

    # Embeddings
    embed_model: str = "BAAI/bge-small-en-v1.5"
    embed_dim: int = 384
    embed_backend: str = "st"  # "st" = sentence-transformers, "fake" = hash vectors for tests

    # Retrieval
    search_mode: str = "hybrid"  # dense | keyword | hybrid
    rrf_k: int = 60
    hnsw_ef_search: int = 40
    candidate_k: int = 50
    keyword_or_fallback: bool = True  # retry keyword search with OR when AND finds nothing
    embed_query_prefix: bool = True  # bge instruction prefix on queries

    # LLM (any OpenAI-compatible endpoint). Default: Gemini's OpenAI endpoint.
    llm_backend: str = "openai"  # "openai" = any OpenAI-compatible API, "fake" = scripted, no network
    judge_model: str = "gemini-3.5-flash"
    judge_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    judge_api_key: str = ""  # empty = reuse LLM_API_KEY
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_api_key: str = ""
    llm_model: str = "gemini-2.5-flash"
    # Fallback when the main provider fails (quota, outage, retired model). Default: another Gemini model,
    # which has its own daily quota and uses no local GPU/RAM. For offline use set the Ollama URL instead
    # (http://localhost:11434/v1, model qwen2.5:7b). Empty base URL = no fallback.
    llm_fallback_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_fallback_model: str = "gemini-3.5-flash-lite"
    llm_fallback_api_key: str = ""  # empty = reuse LLM_API_KEY (right for Gemini; Ollama ignores keys)
    llm_timeout_s: float = 60.0
    llm_max_retries: int = 2
    agent_max_iterations: int = 6
    match_prompt_version: int = 2  # 1 = prose format (old), 2 = JSON example (see docs/EVAL.md)
    history_turns: int = 8  # older turns get folded into a rolling summary

    # Ranking weights (named features, see app/ranking.py)
    w_semantic: float = 0.40
    w_roles: float = 0.15
    w_skills: float = 0.20
    w_location: float = 0.05
    w_remote: float = 0.05
    w_seniority: float = 0.05
    w_salary: float = 0.03
    w_feedback: float = 0.07
    w_blocklist: float = 1.0  # subtracted, effectively a filter

    # Ingestion
    sources: str = "arbeitnow,jobicy"
    arbeitnow_pages: int = 3
    jobicy_count: int = 100
    http_timeout_s: float = 20.0
    refresh_minutes: int = 360

    # Ops
    admin_token: str = "change-me"
    rate_limit_per_min: int = 20


@lru_cache
def get_settings() -> Settings:
    return Settings()

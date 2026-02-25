"""
Configuration management for the Graph Ingestion Utility.
Uses pydantic-settings for .env file support and type validation.
"""

from __future__ import annotations
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """All configuration loaded from environment variables or .env file."""

    # ── OpenAI ────────────────────────────────────────────────
    openai_api_key: str = Field(default="", description="OpenAI API key")
    openai_model: str = Field(default="gpt-4o", description="OpenAI model for ontology extraction")
    openai_max_tokens: int = Field(default=4096, description="Max tokens for LLM response")
    openai_temperature: float = Field(default=0.0, description="LLM temperature (0=deterministic)")

    # ── Neo4j ─────────────────────────────────────────────────
    neo4j_uri: str = Field(default="bolt://localhost:7687", description="Neo4j bolt URI")
    neo4j_user: str = Field(default="neo4j", description="Neo4j username")
    neo4j_password: str = Field(default="", description="Neo4j password")
    neo4j_database: str = Field(default="neo4j", description="Neo4j database name")

    # ── Output ────────────────────────────────────────────────
    output_dir: str = Field(default="./output", description="Directory for generated Cypher files")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }

    @property
    def output_path(self) -> Path:
        """Ensure output directory exists and return Path object."""
        path = Path(self.output_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def has_openai(self) -> bool:
        """True if OpenAI API key is configured."""
        return bool(self.openai_api_key and self.openai_api_key.startswith("sk-"))

    def has_neo4j(self) -> bool:
        """True if Neo4j credentials are configured."""
        return bool(self.neo4j_password)


# Singleton instance — import this everywhere
settings = Settings()

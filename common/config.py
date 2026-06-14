from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # LLM
    openai_api_key: str
    anthropic_api_key: str = ""

    # Qdrant
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "codebase_memory"

    # MongoDB
    mongo_url: str
    mongo_db: str = "codebase_memory"

    # Kafka
    kafka_bootstrap_servers: str = "localhost:9092"

    # App
    repo_path: str = "."

    class Config:
        env_file = ".env"

# this line was missing
settings = Settings()
import os
from functools import lru_cache
from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()


class Settings(BaseModel):
    mongodb_uri: str = Field(..., min_length=10)
    mongodb_db_name: str = Field(default="folioqa", min_length=1)
    groq_api_key: str = Field(..., min_length=10)
    groq_model: str = Field(default="openai/gpt-oss-120b", min_length=1)
    jwt_secret: str = Field(..., min_length=16)
    jwt_algorithm: str = Field(default="HS256")
    jwt_expire_hours: int = Field(default=72, ge=1, le=720)


@lru_cache
def get_settings() -> Settings:
    return Settings(
        mongodb_uri=os.getenv("MONGODB_URI", ""),
        mongodb_db_name=os.getenv("MONGODB_DB_NAME", "folioqa"),
        groq_api_key=os.getenv("GROQ_API_KEY", ""),
        groq_model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
        jwt_secret=os.getenv("JWT_SECRET", ""),
        jwt_algorithm=os.getenv("JWT_ALGORITHM", "HS256"),
        jwt_expire_hours=int(os.getenv("JWT_EXPIRE_HOURS", "72")),
    )
from functools import lru_cache
from pymongo import ASCENDING, MongoClient
from pymongo.database import Database
from backend.config import get_settings


@lru_cache
def get_mongo_client() -> MongoClient:
    settings = get_settings()
    return MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=8000)


def get_database() -> Database:
    settings = get_settings()
    return get_mongo_client()[settings.mongodb_db_name]


def ensure_indexes() -> None:
    db = get_database()

    # Keep user email unique for clean login/registration
    db["users"].create_index([("email", ASCENDING)], unique=True)

    # Speed up session, chat history, and document lookups by user/session
    db["sessions"].create_index([("user_id", ASCENDING), ("updated_at", ASCENDING)])
    db["messages"].create_index([("session_id", ASCENDING), ("created_at", ASCENDING)])
    db["documents"].create_index([("session_id", ASCENDING), ("uploaded_at", ASCENDING)])


def ping_database() -> bool:
    client = get_mongo_client()
    client.admin.command("ping")
    return True
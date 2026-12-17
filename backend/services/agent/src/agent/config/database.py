from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from agent.config.settings import settings

client: AsyncMongoClient | None = None
db: AsyncDatabase | None = None


# mongoose.connect(process.env.MONGO_URI)
async def connect_db() -> None:
    global client, db
    # tz_aware: datetimes come back in UTC, same as the other services
    client = AsyncMongoClient(settings.mongo_uri, tz_aware=True)
    db = client[settings.mongo_db_name]
    await client.admin.command("ping")  # fails fast if the URI/credentials are wrong
    print(f"connected to MongoDB: {settings.mongo_db_name}")


async def close_db() -> None:
    if client is not None:
        await client.close()


def get_db() -> AsyncDatabase:
    if db is None:
        raise RuntimeError("Database not connected")
    return db

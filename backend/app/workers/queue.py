from arq import create_pool
from arq.connections import ArqRedis

from app.workers.jobs import redis_settings


async def get_queue() -> ArqRedis:
    return await create_pool(redis_settings)

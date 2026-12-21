"""调用上下文内的用量回执，避免并发任务相互覆盖。"""
from contextvars import ContextVar
provider_usage: ContextVar[dict | None] = ContextVar("bidmaster_provider_usage",default=None)

"""
ARES Application Package.

Инициализация пакета и экспорт основных компонентов.
"""

# Экспортируем основные компоненты
from . import ares_bridge
from . import service_registry
from . import api_registry
from . import ai_registry

# Экспортируем удобные функции
from .ares_bridge import ARES_READY, get_status, initialize

__version__ = "4.1.0"
__all__ = [
    "ares_bridge",
    "service_registry",
    "api_registry",
    "ai_registry",
    "ARES_READY",
    "get_status",
    "initialize",
]

# Проверяем, что все компоненты готовы
def is_ready():
    """Проверяет, что все компоненты ARES готовы."""
    try:
        status = get_status()
        return status.get("ready", False)
    except Exception:
        return False

# Инициализируем при импорте
try:
    initialize()
except Exception:
    pass

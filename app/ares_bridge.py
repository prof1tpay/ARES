"""
ARES Bridge.

Central integration point between production main.py
and the new ARES application tree.

IMPORTANT:
- Does not import registries during module initialization.
- Does not import main.py.
- Does not modify PostgreSQL schema.
"""

ARES_READY = True
ARES_API_READY = False
ARES_AI_READY = False
ARES_TABLE_COUNT = 18


def _load_components():
    """
    Load ARES components after bridge initialization.

    Lazy imports prevent circular dependency during startup.
    """
    global ARES_API_READY
    global ARES_AI_READY

    try:
        from app.api_registry import ARES_API_MODULES
        ARES_API_READY = bool(ARES_API_MODULES)
    except Exception:
        ARES_API_READY = False

    try:
        from app.ai_registry import ARES_AI_READY as AI_READY
        ARES_AI_READY = bool(AI_READY)
    except Exception:
        ARES_AI_READY = False

    return True


def get_status():
    """
    Return current ARES integration status.
    """
    return {
        "ready": ARES_READY,
        "api_ready": ARES_API_READY,
        "ai_ready": ARES_AI_READY,
        "table_count": ARES_TABLE_COUNT,
    }


def initialize():
    """
    Initialize ARES components safely.
    """
    _load_components()
    return get_status()


# Do not eagerly import app registries here.

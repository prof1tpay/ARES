"""
ARES AI Registry.
"""

from app.ai import router
from app.ai import analyst
from app.ai import telemetry

ARES_AI_MODULES = (
    router,
    analyst,
    telemetry,
)

ARES_AI_READY = True
ARES_AI_COUNT = len(ARES_AI_MODULES)

def get_ai_modules():
    return ARES_AI_MODULES

def get_ai_status():
    return {
        "ready": ARES_AI_READY,
        "modules": ARES_AI_COUNT,
        "router": True,
        "analyst": True,
        "telemetry": True,
    }

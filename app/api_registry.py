"""
ARES API Registry.
"""

from app.api import clients
from app.api import attribution
from app.api import experiments
from app.api import funnel
from app.api import ai
from app.api import finance
from app.api import control
from app.api import postbacks
from app.api import health

ARES_API_MODULES = (
    clients,
    attribution,
    experiments,
    funnel,
    ai,
    finance,
    control,
    postbacks,
    health,
)

ARES_API_READY = True
ARES_API_COUNT = len(ARES_API_MODULES)

def get_api_modules():
    return ARES_API_MODULES


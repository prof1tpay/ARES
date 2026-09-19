"""
ARES Service Registry.

Центральная точка подключения сервисного слоя.
Legacy main.py не заменяется.
"""

from app.services import (
    database,
    clients,
    ai,
    attribution,
    postbacks,
    experiments,
    finance,
)

ARES_SERVICES = {
    "database": database,
    "clients": clients,
    "ai": ai,
    "attribution": attribution,
    "postbacks": postbacks,
    "experiments": experiments,
    "finance": finance,
}

ARES_SERVICES_READY = True


def get_service(name):
    return ARES_SERVICES.get(name)


def get_services():
    return ARES_SERVICES.copy()


def service_status():
    return {
        name: module is not None
        for name, module in ARES_SERVICES.items()
    }

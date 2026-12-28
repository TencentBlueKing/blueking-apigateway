"""Full L4 services use production Dashboard settings plus local platform endpoints."""

import os

from apigateway.settings import *  # noqa: F403
from apigateway.settings import ACCESS_LOG_CONFIG

BKMONITOR_CALLBACK_TOKEN = os.environ["BKMONITOR_CALLBACK_TOKEN"]
BKMONITOR_ALARM_CONFIG = {"app_request": {"es_index": ACCESS_LOG_CONFIG["es_index"]}}
BK_ITSM4_URL_PREFIX = "http://external:8080/itsm"

PYPI_MIRRORS_CONFIG = {
    "default": {
        "repository_url": "http://external:8080/upload/",
        "index_url": "http://external:8080/simple/",
        "username": "dashboard",
        "password": "l4-only-repository",
    }
}

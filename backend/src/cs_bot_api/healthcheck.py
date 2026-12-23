"""Healthcheck de l'image backend, qui sert à la fois pour l'API et pour le worker.

Le worker touche un fichier chaque minute : s'il existe, on vérifie qu'il est récent.
Sinon c'est l'API, et on interroge /health.

    python -m cs_bot_api.healthcheck
"""

import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HEARTBEAT = Path(tempfile.gettempdir()) / "cs-bot-worker-heartbeat"
# Le worker touche le fichier chaque minute : trois minutes sans signe de vie, il est bloqué.
HEARTBEAT_MAX_AGE_SECONDS = 180
API_HEALTH_URL = "http://127.0.0.1:8000/health"


def healthy() -> bool:
    if HEARTBEAT.exists():
        return time.time() - HEARTBEAT.stat().st_mtime < HEARTBEAT_MAX_AGE_SECONDS
    try:
        with urllib.request.urlopen(API_HEALTH_URL, timeout=4) as response:
            return bool(response.status == 200)
    except OSError:
        return False


if __name__ == "__main__":
    sys.exit(0 if healthy() else 1)

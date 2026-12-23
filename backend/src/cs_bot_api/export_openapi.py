"""Écrit le schéma OpenAPI de l'API, source des types du frontend.

uv run python -m cs_bot_api.export_openapi ../frontend/openapi.json
"""

import json
import sys
from pathlib import Path

from cs_bot_api.main import app

if __name__ == "__main__":
    Path(sys.argv[1]).write_text(json.dumps(app.openapi(), indent=1) + "\n", encoding="utf-8")

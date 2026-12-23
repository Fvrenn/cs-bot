"""Écrit le schéma OpenAPI de l'API, source des types du frontend.

uv run python -m cs_bot_api.export_openapi ../frontend/openapi.json
"""

import json
import sys
from pathlib import Path

from cs_bot_api.main import app

if __name__ == "__main__":
    # Fins de ligne LF même sous Windows : la CI compare ce fichier octet par octet.
    Path(sys.argv[1]).write_text(
        json.dumps(app.openapi(), indent=1) + "\n", encoding="utf-8", newline="\n"
    )

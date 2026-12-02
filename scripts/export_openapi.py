"""Write the API's OpenAPI schema to web/openapi.json (the dashboard's typed client is
generated from it: `cd web && npm run gen:api`). No server or database needed."""

from __future__ import annotations

import json
from pathlib import Path

from citewise.api.main import app

out = Path(__file__).resolve().parents[1] / "web" / "openapi.json"
out.write_text(json.dumps(app.openapi(), indent=1) + "\n", encoding="utf-8", newline="\n")
print(f"wrote {out}")

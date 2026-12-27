"""Start the app on http://127.0.0.1:8000 (this computer only, unless HOST says otherwise)."""
import os
import sys
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from triage.web.app import create_app  # noqa: E402

if __name__ == "__main__":
    uvicorn.run(create_app(), host=os.environ.get("HOST", "127.0.0.1"), port=8000)

"""Arranca o VibeCut: backend + frontend compilado em http://localhost:8557"""
import os
import sys
import threading
import time
import webbrowser

import uvicorn

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.main import app  # noqa: E402

if __name__ == "__main__":
    port = int(os.environ.get("VIBECUT_PORT", "8557"))
    threading.Timer(1.2, lambda: webbrowser.open(f"http://localhost:{port}")).start()
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")

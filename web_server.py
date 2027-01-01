"""Local runner for the DOCUVISTA AI SaaS web application.

Usage:
    python web_server.py
"""

from __future__ import annotations

import os
import uvicorn

if __name__ == "__main__":
    host = os.getenv("DOCUVISTA_HOST", "127.0.0.1")
    port = int(os.getenv("DOCUVISTA_PORT", "8000"))
    print(f"\n  DOCUVISTA AI running at http://{host}:{port}\n")
    uvicorn.run("api.index:app", host=host, port=port, reload=False)

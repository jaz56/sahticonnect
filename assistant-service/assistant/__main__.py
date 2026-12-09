"""``python -m assistant`` : lance le service sur le port 8086 (variable PORT pour le changer)."""

import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run("assistant.main:creer_app", factory=True, host="0.0.0.0", port=int(os.environ.get("PORT", "8086")),
                log_config=None, proxy_headers=True, forwarded_allow_ips="*")

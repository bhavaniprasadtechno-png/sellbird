"""Run the dashboard on a hosting platform (Render) behind its HTTPS proxy.

The dashboard's own guard only answers to localhost and checks that the
Origin matches the Host. Here a thin ASGI shim maps the one public hostname
the platform gives us (SELLBIRD_PUBLIC_HOST, or Render's
RENDER_EXTERNAL_HOSTNAME) onto the loopback host the guard expects, then
hands the request to the unchanged guard. Every other check stays as is:
the dashboard token is still required for every API call, and requests for
any other hostname are still refused.

Start with:  python -m sellbird.hosted
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

INTERNAL_HOST = "127.0.0.1"


def _public_host() -> str:
    host = (os.environ.get("SELLBIRD_PUBLIC_HOST")
            or os.environ.get("RENDER_EXTERNAL_HOSTNAME") or "").strip().lower()
    if not host:
        sys.exit("Set SELLBIRD_PUBLIC_HOST to the public hostname (e.g. sellbird.onrender.com).")
    return host.split(":")[0]


def seed_home(home: Path, source: Path) -> None:
    """First start on an empty disk: copy the default config and knowledge."""
    home.mkdir(parents=True, exist_ok=True)
    (home / "data").mkdir(exist_ok=True)
    for name in ("sellbird.yaml", "prompts", "skills"):
        src, dst = source / name, home / name
        if dst.exists() or not src.exists():
            continue
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    env = home / ".env"
    if not env.exists() and (source / ".env.example").exists():
        shutil.copy2(source / ".env.example", env)


class PublicHostShim:
    """Rewrite Host/Origin for the one public hostname, nothing else."""

    def __init__(self, app, public_host: str, internal: str):
        self.app = app
        self.public = public_host.encode("latin-1")
        self.public_origin = f"https://{public_host}".encode("latin-1")
        self.internal = internal.encode("latin-1")
        self.internal_origin = f"http://{internal}".encode("latin-1")

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = []
            for k, v in scope.get("headers") or []:
                key = k.lower()
                if key == b"host" and v.lower().split(b":")[0] == self.public:
                    v = self.internal
                elif key == b"origin" and v.lower() == self.public_origin:
                    v = self.internal_origin
                headers.append((k, v))
            scope = {**scope, "headers": headers}
        return await self.app(scope, receive, send)


def main() -> None:
    import uvicorn

    port = int(os.environ.get("PORT", "10000"))
    public = _public_host()
    home = Path(os.environ.get("SELLBIRD_HOME", "/data"))
    seed_home(home, Path(os.environ.get("SELLBIRD_SEED_DIR", "/app")))

    from sellbird.dashboard import app, token_store  # after SELLBIRD_HOME is ready

    token = token_store.get()
    print("\n  Sellbird Dashboard is up. Open this private link to unlock it:\n")
    print(f"    https://{public}/#token={token}\n", flush=True)
    print("  Anyone with the link can use the dashboard. To rotate it, delete",
          f"{token_store.path} and restart.\n", flush=True)

    uvicorn.run(PublicHostShim(app, public, f"{INTERNAL_HOST}:{port}"),
                host="0.0.0.0", port=port, log_level="warning",
                proxy_headers=False, server_header=False, date_header=False)


if __name__ == "__main__":
    main()

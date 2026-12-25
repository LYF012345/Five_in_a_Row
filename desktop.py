"""Windows single-file launcher."""
import os
import socket
import sys
import threading
import webbrowser

import uvicorn
from starlette.middleware.trustedhost import TrustedHostMiddleware


def main():
    if getattr(sys, "frozen", False):
        from bundled_settings import SETTINGS
        os.environ.update(SETTINGS)
    from backend.main import app

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}/"
        config = uvicorn.Config(app, host="127.0.0.1", port=port,
                                loop="asyncio", http="h11", ws="none",
                                log_level="error", access_log=False)
        server = uvicorn.Server(config)

        def launch():
            while not server.started:
                if server.should_exit:
                    return
                import time
                time.sleep(.05)
            print(url, flush=True)
            if "--no-browser" not in sys.argv:
                webbrowser.open(url)
            print("游戏运行中，请保留此窗口。按回车退出游戏。", flush=True)
            try:
                input()
            except (EOFError, OSError):
                return
            server.should_exit = True

        threading.Thread(target=launch, daemon=True).start()
        server.run(sockets=[sock])


if __name__ == "__main__":
    main()

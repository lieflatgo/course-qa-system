"""Start the local course notebook from a source checkout."""

import os
import sys
import subprocess
import threading
import time
import webbrowser
from http.client import HTTPConnection
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def ready(port):
    client = HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        client.request("GET", "/api/courses")
        resp = client.getresponse()
        return resp.status == 200 and resp.getheader("content-type", "").startswith(
            "application/json"
        )
    except OSError:
        return False
    finally:
        client.close()


def show_when_ready(port):
    for _ in range(50):
        if ready(port):
            webbrowser.open(f"http://127.0.0.1:{port}/")
            return
        time.sleep(0.25)


if __name__ == "__main__":
    os.chdir(ROOT)
    venv = ROOT / (
        ".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python"
    )
    if venv.exists() and sys.prefix == sys.base_prefix:
        sys.exit(subprocess.call([str(venv), __file__, *sys.argv[1:]]))
    import uvicorn

    if not (ROOT / "dist/index.html").is_file() and "--api" not in sys.argv:
        npm = "npm.cmd" if os.name == "nt" else "npm"
        if not (ROOT / "node_modules").is_dir():
            subprocess.run([npm, "ci"], check=True)
        subprocess.run([npm, "run", "build"], check=True)
    port = int(os.getenv("COURSE_PORT", "8765"))
    # 本机直接运行默认只监听回环地址；Docker 镜像里设为 0.0.0.0，
    # 再由 compose 把端口只发布到宿主机 127.0.0.1。
    host = os.getenv("COURSE_HOST", "127.0.0.1")
    if "--open" in sys.argv:
        if ready(port):
            webbrowser.open(f"http://127.0.0.1:{port}/")
            sys.exit(0)
        threading.Thread(target=show_when_ready, args=(port,), daemon=True).start()
    print(f"Course Notebook  http://127.0.0.1:{port}", flush=True)
    uvicorn.run("server.app:app", host=host, port=port, access_log=False)

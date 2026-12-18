"""Start Expo Go and the mobile API on a trusted local network."""

import os
import subprocess
from ipaddress import IPv4Address
from pathlib import Path

from starlette.responses import Response

MOBILE = Path(__file__).resolve().parent
ENDPOINTS = {
    "/api/v1/reference-options",
    "/api/v1/reference-analysis",
    "/api/v1/market/overview",
    "/api/v1/market/insights",
    "/api/v1/market/search",
    "/api/v1/market/filters",
    "/api/v1/market/discover",
    "/api/v1/market/quotes",
}


async def app(scope, receive, send):
    from api.app import app as backend

    if scope["type"] == "lifespan" or (
        scope["type"] == "http" and scope["path"] in ENDPOINTS
    ):
        await backend(scope, receive, send)
    else:
        await Response(status_code=404)(scope, receive, send)


def main():
    import sys

    host = (
        os.getenv("PHONE_HOST")
        or subprocess.check_output(["ipconfig", "getifaddr", "en0"], text=True).strip()
    )
    address = IPv4Address(host)
    if not address.is_private or address.is_loopback or address.is_unspecified:
        raise SystemExit("PHONE_HOST için bilgisayarınızın yerel ağ IP adresini girin.")

    url = f"exp://{host}:8082"
    (MOBILE / "dist").mkdir(exist_ok=True)
    subprocess.run(
        ["node_modules/.bin/qrcode", "-o", "dist/expo-go.png", "-w", "480", url],
        cwd=MOBILE,
        check=True,
    )
    print(f"Expo Go  {url}   •   {MOBILE / 'dist/expo-go.png'}", flush=True)
    print(
        "iPhone için Mac'te ve Expo Go'da aynı Expo hesabını kullanın. "
        "Mac'te giriş yapmak için mobile klasöründe npx expo login --browser çalıştırın.",
        flush=True,
    )
    env = {**os.environ, "API_COMING_SOON": "false"}
    api = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "mobile.phone:app",
            "--host",
            host,
            "--port",
            "8000",
        ],
        cwd=MOBILE.parent,
        env=env,
    )
    sync = subprocess.Popen(
        [sys.executable, "-m", "scripts.import_pipeline_database", "--watch"],
        cwd=MOBILE.parent,
        env=env,
    )
    try:
        expo = subprocess.Popen(
            ["node_modules/.bin/expo", "start", "--go", "--lan", "--port", "8082"],
            cwd=MOBILE,
            env={
                **os.environ,
                "REACT_NATIVE_PACKAGER_HOSTNAME": host,
                "EXPO_PUBLIC_API_URL": f"http://{host}:8000",
            },
        )
        try:
            while api.poll() is None and expo.poll() is None:
                try:
                    expo.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    continue
            raise SystemExit(api.poll() or expo.poll() or 0)
        finally:
            if expo.poll() is None:
                expo.terminate()
            expo.wait()
    finally:
        if sync.poll() is None:
            sync.terminate()
        sync.wait()
        if api.poll() is None:
            api.terminate()
        api.wait()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass

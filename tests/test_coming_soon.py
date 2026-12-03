from fastapi.testclient import TestClient

from kazikmi.api.app import create_app
from kazikmi.config import APISettings


def test_default_site_only_serves_coming_soon(monkeypatch):
    monkeypatch.delenv("API_COMING_SOON", raising=False)
    with TestClient(create_app(coming_soon=APISettings().coming_soon)) as client:
        for path in ("/", "/promo", "/piyasa", "/piyasa-tanitim"):
            page = client.get(path)
            assert page.status_code == 200
            assert "Çok Yakında" in page.text

        hero = client.get("/static/coming_soon_hero.jpg")
        assert hero.status_code == 200
        assert hero.headers["content-type"] == "image/jpeg"

        for path in ("/static/index.html", "/static/js/app.js", "/api/v1/demo",
                     "/docs", "/redoc", "/openapi.json", "/health"):
            assert client.get(path).status_code == 404
        assert client.post("/api/v1/manual-analysis", json={}).status_code == 404

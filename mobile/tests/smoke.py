"""Run from repository root after exporting the web preview (see mobile/README.md)."""

import os
from pathlib import Path
from urllib.parse import urlsplit

os.environ["API_COMING_SOON"] = "false"
os.environ["NEON_DATABASE_URL"] = ""
os.environ["DATABASE_URL"] = "postgresql+psycopg://localhost:1/test"

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from api.app import app

preview = Path(__file__).resolve().parents[1] / "dist/web"


def run():
    with TestClient(app) as client, sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.set_default_timeout(12000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        offline_quotes = False

        def resolve(route):
            req = route.request
            url = urlsplit(req.url)
            if offline_quotes and url.path.endswith("/market/quotes"):
                route.abort()
            elif url.path.startswith("/api/v1/"):
                response = client.request(
                    req.method,
                    req.url,
                    content=req.post_data,
                    headers={"content-type": "application/json"},
                )
                route.fulfill(
                    status=response.status_code,
                    body=response.content,
                    content_type="application/json",
                )
            elif url.path == "/" or url.path.startswith(("/_expo/", "/assets/")):
                route.fulfill(path=preview / (url.path.lstrip("/") or "index.html"))
            else:
                route.abort()

        page.route("**/*", resolve)
        page.goto("http://127.0.0.1:8123/")

        def tap(label):
            page.get_by_text(label, exact=True).first.click()

        def snap(name):
            page.wait_for_timeout(300)
            page.screenshot(path=str(preview.parent / (name + ".png")))

        try:
            page.get_by_text("Piyasanın nabzı", exact=True).wait_for()
            snap("home")
            tap("Analiz")
            page.get_by_text("Örnek doldur").wait_for()
            snap("analysis")
            for label in [
                "Marka seçin",
                "BMW",
                "Seri seçin",
                "3 Serisi",
                "Motor / model",
                "320i",
                "Paket (isteğe bağlı)",
                "Sport Line",
                "Model yılı",
                "2021",
                "Devam et",
            ]:
                tap(label)
            page.get_by_placeholder("45.000").fill("45000")
            page.get_by_placeholder("3.200.000").fill("3200000")
            tap("Devam et")
            tap("Liste")
            tap("Kaput")
            tap("Boyalı")
            tap("Şema")
            snap("damage")
            tap("Fiyatı analiz et")
            page.get_by_text("Analizi kaydet").wait_for()
            snap("report")
            tap("Özeti paylaş")
            page.get_by_text("Paylaşım önizlemesi", exact=True).wait_for()
            page.get_by_label("Kapat", exact=True).last.click()
            tap("Analizi kaydet")
            page.get_by_text("Kayıtlardan kaldır").wait_for()
            page.get_by_text("Kazık skoru", exact=True).wait_for()
            page.get_by_label("Alternatif kilometre", exact=True).fill("85000")
            tap("Ağır hasar var")
            tap("Senaryoyu hesapla")
            page.get_by_text("Yeni tahmin", exact=True).wait_for()
            snap("scenario")
            tap("Ana sayfa")
            tap("SON ANALİZ")
            tap("Kopyasını düzenle")
            assert page.get_by_label("Kilometre", exact=True).input_value() == "45.000"
            tap("Devam et")
            tap("Fiyatı analiz et")
            tap("Garajıma ekle")
            page.get_by_placeholder("GG.AA.YYYY").fill("01.01.2024")
            tap("Aracı kaydet")
            tap("Kilometre ve değeri güncelle")
            page.get_by_label("Güncel kilometre", exact=True).fill("86000")
            tap("Değeri yenile")
            page.get_by_text("86.000 km", exact=False).first.wait_for()
            snap("garage")
            tap("Araç ekle")
            tap("Örnek doldur")
            tap("Devam et")
            page.get_by_placeholder("3.200.000").fill("500000")
            tap("Devam et")
            tap("Fiyatı analiz et")
            page.get_by_text("Şüpheli fiyat", exact=True).wait_for()
            page.get_by_text("Satın almadan önce doğrulayın", exact=True).wait_for()
            tap("Analizi kaydet")
            tap("Piyasa")
            page.get_by_text("Fiyat", exact=True).wait_for()
            snap("market")
            tap("Fark")
            page.get_by_label("Renault grafiği").click()
            page.get_by_text("Marka detayı", exact=True).wait_for()
            tap("Marka detayı")
            page.get_by_text("Fiyat değişimi", exact=True).wait_for()
            tap("Bu bütçeyle araç bul")
            page.get_by_text("Bütçe radarı", exact=True).wait_for()
            tap("Piyasa")
            page.get_by_placeholder("Marka veya model ara").fill("Clio")
            page.get_by_label("Takibe al").first.click()
            page.get_by_label("Takipten çıkar").first.wait_for()
            snap("search")
            tap("Radar")
            page.get_by_label("Araç bütçeniz", exact=True).fill("1500000")

            page.get_by_text("Bütçeye yakın", exact=True).wait_for()
            snap("radar")
            tap("Aile")
            page.get_by_text("Bütçeye yakın", exact=True).wait_for()
            tap("+100.000")
            page.get_by_text("1.600.000 TL", exact=True).first.wait_for()
            tap("Mevcut")
            tap("Tümü")
            page.get_by_text("Bütçeye yakın", exact=True).wait_for()
            page.locator('[aria-label$=" detayları"]').first.click()
            page.get_by_text("Şehir karşılaştırması", exact=True).wait_for()
            snap("price-sheet")
            page.get_by_label("Kapat", exact=True).last.click()
            page.get_by_text("Karşılaştır (", exact=False).first.click()
            page.get_by_text("En düşük fiyat", exact=True).wait_for()
            snap("comparison")
            page.get_by_label("Kapat", exact=True).last.click()
            tap("Daha uygun")
            tap("Ek bütçeyle")
            tap("Filtreler")
            tap("Vites")
            tap("Otomatik")
            tap("Uygula")
            page.get_by_text("Bütçeye yakın", exact=True).wait_for()
            snap("filtered")
            tap("+100.000")
            tap("Aramalarım (0)")
            page.get_by_label("Arama adı", exact=True).fill("Şehir aracım")
            tap("Aramayı kaydet")
            page.get_by_text("Şehir aracım", exact=True).wait_for()
            snap("saved-searches")
            page.get_by_label("Kapat", exact=True).last.click()
            tap("Masraf hesabı")
            page.get_by_label("Devir ve ekspertiz").fill("50000")
            page.get_by_label("Sigorta ve kasko").fill("100000")
            page.get_by_text("1.450.000 TL", exact=True).first.wait_for()
            snap("costs")
            tap("Kalan bütçeyle ara")
            assert page.get_by_label("Araç bütçeniz").input_value() == "1.450.000"
            page.reload()
            tap("Radar")
            tap("Aramalarım (1)")
            page.get_by_label("Şehir aracım aramasını aç").click()
            page.get_by_text("1.600.000 TL", exact=True).first.wait_for()
            page.get_by_text("Otomatik", exact=True).first.wait_for()
            tap("Mevcut")
            tap("Aramalarım (1)")
            page.get_by_label("Şehir aracım aramasını sil").click()
            tap("Sil")
            page.get_by_text("Şehir aracım", exact=True).wait_for(state="hidden")
            page.get_by_label("Kapat", exact=True).last.click()
            page.get_by_text("Aramalarım (0)", exact=True).wait_for()
            page.set_viewport_size({"width": 320, "height": 680})
            snap("compact")
            budget = page.get_by_label("Araç bütçeniz", exact=True)
            assert budget.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
            budget.fill("100000000")
            page.wait_for_timeout(150)
            assert budget.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
            budget.fill("1500000")
            assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
            page.set_viewport_size({"width": 390, "height": 844})
            page.reload()
            tap("Garaj")
            page.get_by_text("Analizler (2)", exact=True).wait_for()
            page.get_by_text("Takip listesi (1)", exact=True).wait_for()
            tap("Fiyat alarmı kur")
            page.get_by_label("Hedef fiyat", exact=True).fill("99000000")
            tap("Alarmı kaydet")
            page.get_by_text("Fiyat hedefi yakalandı", exact=False).first.wait_for()
            snap("alert")
            page.reload()
            page.get_by_label("Bildirimler, 1 okunmamış").click()
            page.get_by_text("Yeni", exact=True).wait_for()
            snap("inbox")
            tap("Tümünü okundu işaretle")
            offline_quotes = True
            tap("Garajı aç")
            page.get_by_text("Güncel fiyat alınamadı.", exact=True).wait_for()
            offline_quotes = False
            tap("Tekrar dene")
            page.get_by_text("Yenile", exact=True).wait_for()
            page.get_by_label("Bildirimler, 0 okunmamış").wait_for()
            page.get_by_label("Bildirimler, 0 okunmamış").click()
            tap("Geçmişi temizle")
            tap("Geçmişi sil")
            page.get_by_text("Henüz fiyat uyarısı yok.", exact=True).wait_for()
            page.get_by_text("1 fiyat alarmı", exact=True).wait_for()
            page.get_by_label("Kapat", exact=True).last.click()
            for box in page.get_by_role("checkbox").all():
                box.click()
            page.get_by_text("Karşılaştırma", exact=True).wait_for()
            assert not errors, errors
            print("Mobile flows passed")
        except Exception:
            snap("failure")
            print(errors, page.locator("body").inner_text()[:700])
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    run()

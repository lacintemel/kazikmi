# worker.py
import requests
from bs4 import BeautifulSoup
import psycopg2
import re
import logging
from tenacity import retry, stop_after_attempt, wait_fixed

logging.basicConfig(level=logging.INFO)

conn = psycopg2.connect(
    host="localhost",
    database="car_ai",
    user="postgres",
    password="1234"
)
cur = conn.cursor()

def clean_int(text):
    if not text:
        return None
    num = re.sub(r"[^\d]", "", text)
    return int(num) if num else None

@retry(stop=stop_after_attempt(3), wait=wait_fixed(2))
def get_html(url):
    headers = {"User-Agent": "Mozilla/5.0"}
    return requests.get(url, headers=headers, timeout=10).text

def detect_damage(text):
    text = text.lower()
    if "ağır hasar" in text:
        return 4
    if "değişen" in text:
        return 3
    if "boya" in text:
        return 2
    return 0

def process_listing(url):
    try:
        html = get_html(url)
        soup = BeautifulSoup(html, "html.parser")

        price = clean_int(soup.select_one(".classified-price-wrapper").text)
        title = soup.select_one("h1").text.strip()

        details = {}
        for li in soup.select(".classifiedInfoList li"):
            try:
                key = li.select_one("strong").text.strip()
                val = li.select_one("span").text.strip()
                details[key] = val
            except:
                continue

        data = {
            "ilan_id": url.split("/")[-2],
            "url": url,
            "price": price,
            "brand": title.split()[0],
            "model": title.split()[1] if len(title.split()) > 1 else None,
            "year": clean_int(details.get("Yıl")),
            "km": clean_int(details.get("Kilometre")),
            "fuel": details.get("Yakıt Tipi"),
            "transmission": details.get("Vites"),
            "city": details.get("İl / İlçe"),
            "damage_level": detect_damage(title)
        }

        if not data["price"] or not data["year"]:
            return

        cur.execute("""
        INSERT INTO listings (
            ilan_id, url, brand, model,
            year, km, fuel, transmission,
            price, city, damage_level
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (ilan_id) DO NOTHING
        """, (
            data["ilan_id"], data["url"], data["brand"], data["model"],
            data["year"], data["km"], data["fuel"], data["transmission"],
            data["price"], data["city"], data["damage_level"]
        ))

        conn.commit()
        logging.info(f"Kaydedildi: {url}")

    except Exception as e:
        logging.error(f"HATA: {url} → {e}")
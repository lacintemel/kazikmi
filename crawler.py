# crawler.py
import requests
from bs4 import BeautifulSoup
from queue import q
from worker import process_listing

def get_listing_links(page=1):
    url = f"https://www.market.example/vasita-otomobil?pagingOffset={(page-1)*20}"
    headers = {"User-Agent": "Mozilla/5.0"}

    html = requests.get(url, headers=headers).text
    soup = BeautifulSoup(html, "html.parser")

    links = []
    for a in soup.select("a.classifiedTitle"):
        href = a.get("href")
        if href:
            links.append("https://www.market.example" + href)

    return links

def run():
    for page in range(1, 5):
        links = get_listing_links(page)

        for url in links:
            q.enqueue(process_listing, url)
            print("Queue'ya eklendi:", url)

if __name__ == "__main__":
    run()
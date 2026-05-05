"""Quick manual test — run with: python data/test_scrape.py"""
import asyncio
import sys
import os

# Ensure the src directory is in the python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))

from kazikmi.ingestion.stealth_browser import StealthBrowser

async def main():
    browser = StealthBrowser()
    try:
        # Test 1: Can we load the homepage?
        print("Loading homepage...")
        html = await browser.fetch("https://www.market.example")
        print(f"✅ Homepage loaded: {len(html)} bytes")

        # Test 2: Can we load a search page?
        print("Loading search page...")
        html = await browser.fetch(
            "https://www.market.example/vasita-otomobil",
            wait_selector="a.classifiedTitle"
        )
        print(f"✅ Search page loaded: {len(html)} bytes")
        count = html.count("classifiedTitle")
        print(f"   Found {count} listing links")

        # Test 3: Check intercepted API data
        api_data = browser.get_intercepted_data()
        if api_data:
            print(f"✅ Intercepted {len(api_data)} API calls")
            for url in api_data:
                print(f"   → {url[:80]}")
        else:
            print("⚠️  No API calls intercepted (will use DOM parsing)")

    finally:
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())

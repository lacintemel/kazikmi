"""Check the application database without displaying credentials or changing data."""

import asyncio

from sqlalchemy import text
from sqlalchemy.engine import make_url

from kazikmi.config import get_settings
from kazikmi.db import dispose_engine, get_engine


async def check() -> int:
    try:
        url = make_url(get_settings().application_database_url)
        neon = (url.host or "").lower().endswith(".neon.tech")
        print(
            "Neon sunucusu yapılandırılmış"
            if neon
            else "Uygulama için Neon yapılandırılmamış"
        )
        async with asyncio.timeout(15), get_engine().connect() as connection:
            await connection.execute(text("SET TRANSACTION READ ONLY"))
            schema = (
                await connection.execute(
                    text("""
                SELECT to_regclass('analysis_events') IS NOT NULL
                   AND to_regclass('market_interactions') IS NOT NULL
            """)
                )
            ).scalar_one()
        print("PostgreSQL bağlantısı doğrulandı")
        print(
            "Analiz ve piyasa tabloları hazır" if schema else "Uygulama tabloları eksik"
        )
        return 0 if schema else 2
    except Exception as exc:
        print("Bağlantı doğrulanamadı", type(exc).__name__)
        return 1
    finally:
        await dispose_engine()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(check()))

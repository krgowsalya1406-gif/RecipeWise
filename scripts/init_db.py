"""Create tables and seed the recipe catalogue.  Usage:  python scripts/init_db.py [--create-database] [--reseed]"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import create_app
from app.config import Config
from app import seed


def main():
    if "--create-database" in sys.argv and Config.DB.get("engine") == "postgres":
        print("PostgreSQL: create the database with your host's tools (createdb); skipping --create-database.")
    elif "--create-database" in sys.argv:
        c = Config.DB
        import pymysql
        conn = pymysql.connect(host=c["host"], port=c["port"], user=c["user"], password=c["password"], charset="utf8mb4")
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{c['database']}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        conn.commit()
        conn.close()
        print(f"Database '{c['database']}' ready.")
    app = create_app()
    with app.app_context():
        n = seed.init_schema()
        print(f"Executed {n} schema statements.")
        print("Seed:", seed.seed_catalogue(force=False))


if __name__ == "__main__":
    main()

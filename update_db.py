import sqlite3

conn = sqlite3.connect("ruangrasa.db")
cursor = conn.cursor()

cursor.execute(
    """
    ALTER TABLE restaurants
    ADD COLUMN image TEXT
"""
)

cursor.execute(
    """
    ALTER TABLE menus
    ADD COLUMN image TEXT
"""
)

conn.commit()
conn.close()

print("Database updated.")
import mysql.connector
from werkzeug.security import generate_password_hash
from dotenv import load_dotenv
import os

load_dotenv(override=True)

conn = mysql.connector.connect(
    host="127.0.0.1",
    user="root",
    password=os.getenv("DB_PASSWORD"),
    database="gramvikas"
)

cursor = conn.cursor()

members = [
    ("Admin Member 1", "member1@gmail.com"),
    ("Admin Member 2", "member2@gmail.com"),
    ("Admin Member 3", "member3@gmail.com"),
    ("Admin Member 4", "member4@gmail.com"),
    ("Admin Member 5", "member5@gmail.com")
]

try:
    for name, email in members:

        password_hash = generate_password_hash(
            "GramVikas@2026"
        )

        cursor.execute("""
            INSERT INTO users
            (name, email, mobile, village, password_hash, role)
            VALUES (%s, %s, %s, %s, %s, 'admin')
        """, (
            name,
            email,
            "Not Provided",
            "GramVikas Admin",
            password_hash
        ))

    conn.commit()

    print("SUCCESS! Five Admin accounts created.")

except Exception as error:
    conn.rollback()
    print("ERROR:", error)

finally:
    cursor.close()
    conn.close()
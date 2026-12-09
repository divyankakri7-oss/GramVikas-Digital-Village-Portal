import os
import smtplib
from dotenv import load_dotenv

load_dotenv(override=True)

email = os.getenv("MAIL_USERNAME")
password = os.getenv("MAIL_PASSWORD")

print("Email configured:", bool(email))
print("Password configured:", bool(password))

try:
    print("Connecting to Gmail...")

    with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as smtp:

        print("Connection established.")

        

        smtp.ehlo()
        smtp.starttls()
        smtp.ehlo()

        print("TLS connection successful.")

        smtp.login(email, password)

        print("GMAIL LOGIN SUCCESSFUL!")

except Exception as error:
    print("EMAIL TEST ERROR:", repr(error))
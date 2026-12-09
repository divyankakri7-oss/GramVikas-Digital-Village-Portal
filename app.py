from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash
import os
import pickle
import uuid
import smtplib
from email.message import EmailMessage
import secrets
import time
import hashlib
import hmac
from flask import request
from urllib.parse import urlparse
from vercel.blob import sync as blob
# PDF REPORT IMPORTS
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from io import BytesIO

# FLASK PDF DOWNLOAD
from flask import send_file
from dotenv import load_dotenv
load_dotenv(override=True)

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")

if not app.secret_key:
    raise RuntimeError("FLASK_SECRET_KEY is missing.")

app.config["MAIL_USERNAME"] = os.getenv("MAIL_USERNAME")
app.config["MAIL_PASSWORD"] = os.getenv("MAIL_PASSWORD")
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024

# ==================================
# PRIVATE VERCEL BLOB UPLOAD
# ==================================

def upload_private_file(file, extension):

    content_types = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".pdf": "application/pdf"
    }

    file_content = file.read()

    result = blob.put_blob(
        pathname=f"complaints/{uuid.uuid4().hex}{extension}",
        body=file_content,
        access="private",
        content_type=content_types[extension]
    )

    return result.pathname

# ==================================
# DATABASE CONNECTION
# ==================================

def get_db_connection():

    db_password = os.getenv("DB_PASSWORD")
    db_host = os.getenv("DB_HOST", "127.0.0.1")
    db_port = int(os.getenv("DB_PORT", "3306"))
    db_user = os.getenv("DB_USER", "root")
    db_name = os.getenv("DB_NAME", "gramvikas")
    db_ssl_ca = os.getenv("DB_SSL_CA")

    if not db_password:
        raise RuntimeError("DB_PASSWORD is missing.")

    connection_config = {
        "host": db_host,
        "port": db_port,
        "user": db_user,
        "password": db_password,
        "database": db_name,
        "connection_timeout": 15
    }

    # SSL configuration for remote database
    if db_host != "127.0.0.1" and db_host != "localhost":

        if not db_ssl_ca:
            raise RuntimeError("DB_SSL_CA is missing.")

        if not os.path.isabs(db_ssl_ca):
            db_ssl_ca = os.path.join(
                app.root_path,
                db_ssl_ca
            )

        connection_config.update({
            "ssl_ca": db_ssl_ca,
            "ssl_verify_cert": True,
            "ssl_verify_identity": True
        })

    return mysql.connector.connect(**connection_config)


# ==================================
# HOME
# ==================================

# ==================================
# HOME - LATEST PUBLIC NOTICES
# ==================================

@app.route("/")
def home():

    conn = None
    cursor = None
    notices = []

    try:

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT *
            FROM notices
            WHERE status = 'Published'
            ORDER BY is_important DESC, notice_date DESC, id DESC
            LIMIT 6
        """)

        notices = cursor.fetchall()

    except Exception as error:

        print("HOMEPAGE NOTICE ERROR:", repr(error))

    finally:

        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()

    return render_template(
        "index.html",
        notices=notices
    )


# ==================================
# REGISTER
# ==================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        mobile = request.form.get("mobile", "").strip()
        village = request.form.get("village", "").strip()
        password = request.form.get("password", "")

        if not all([name, email, mobile, village, password]):
            flash("Please fill all fields.")
            return redirect(url_for("register"))

        if len(mobile) != 10 or not mobile.isdigit():
            flash("Enter valid 10 digit mobile number.")
            return redirect(url_for("register"))

        if len(password) < 8:
            flash("Password must contain at least 8 characters.")
            return redirect(url_for("register"))

        conn = None
        cursor = None

        try:

            conn = get_db_connection()
            cursor = conn.cursor()

            password_hash = generate_password_hash(password)

            cursor.execute("""
                INSERT INTO users
                (name, email, mobile, village, password_hash)
                VALUES (%s, %s, %s, %s, %s)
            """, (name, email, mobile, village, password_hash))

            conn.commit()

            flash("Registration successful! Please login.")
            return redirect(url_for("login"))

        except mysql.connector.Error as error:

            if conn:
                conn.rollback()

            if error.errno == 1062:
                flash("Email already registered.")
            else:
                print("REGISTER ERROR:", repr(error))
                flash("Registration failed.")

        finally:

            if cursor:
                cursor.close()

            if conn and conn.is_connected():
                conn.close()

    return render_template("register.html")


# ==================================
# CITIZEN LOGIN
# ==================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        conn = None
        cursor = None

        try:
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)

            cursor.execute(
                "SELECT * FROM users WHERE email = %s",
                (email,)
            )

            user = cursor.fetchone()

            if user and check_password_hash(
                user["password_hash"], password
            ):

                if user.get("role") == "admin":
                    flash("Please use Admin Login.")
                    return redirect(url_for("admin_login"))

                session.clear()
                session["user_id"] = user["id"]
                session["user_name"] = user["name"]

                flash("Citizen login successful!")
                return redirect(url_for("dashboard"))

            flash("Invalid email or password.")

        except Exception as error:
            print("LOGIN ERROR:", repr(error))
            flash("Unable to login.")

        finally:
            if cursor:
                cursor.close()

            if conn and conn.is_connected():
                conn.close()

    return render_template("login.html")


# ==================================
# FORGOT PASSWORD - SEND OTP
# ==================================

@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():

    print("FORGOT PASSWORD ROUTE STARTED", flush=True)

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()

        if not email:
            flash("Please enter your registered email.")
            return redirect(url_for("forgot_password"))

        conn = None
        cursor = None

        try:
            print("Checking email configuration...", flush=True)

            if not app.config.get("MAIL_USERNAME") or not app.config.get("MAIL_PASSWORD"):
                raise RuntimeError("Email configuration is missing.")

            print("Connecting to database...", flush=True)

            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)

            cursor.execute("""
                SELECT id, email
                FROM users
                WHERE email = %s AND role = 'citizen'
            """, (email,))

            user = cursor.fetchone()

            if not user:
                flash("If this email is registered, an OTP will be sent.")
                return redirect(url_for("forgot_password"))

            print("User found. Generating OTP...", flush=True)

            otp = str(secrets.randbelow(900000) + 100000)

            message = EmailMessage()
            message["Subject"] = "GramVikas Password Reset OTP"
            message["From"] = app.config["MAIL_USERNAME"]
            message["To"] = email

            message.set_content(
                f"Your GramVikas password reset OTP is {otp}.\n\n"
                "Your OTP is valid for 5 minutes.\n"
                "Do not share this OTP with anyone."
            )

            print("Connecting to Gmail SMTP...", flush=True)

            with smtplib.SMTP(
                "smtp.gmail.com", 587, timeout=30
            ) as smtp:

                smtp.ehlo()
                smtp.starttls()
                smtp.ehlo()

                smtp.login(
                    app.config["MAIL_USERNAME"],
                    app.config["MAIL_PASSWORD"]
                )

                smtp.send_message(message)

            print("OTP EMAIL SENT SUCCESSFULLY!", flush=True)

            session["reset_user_id"] = user["id"]

            session["reset_otp_hash"] = hashlib.sha256(
                otp.encode()
            ).hexdigest()

            session["reset_otp_expiry"] = time.time() + 300
            session["reset_attempts"] = 0

            flash("OTP sent to your registered email.")
            return redirect(url_for("verify_otp"))

        except Exception as error:

            print(
                "FORGOT PASSWORD ERROR:",
                repr(error),
                flush=True
            )

            flash("Unable to send OTP. Please check email configuration.")

        finally:

            if cursor:
                cursor.close()

            if conn and conn.is_connected():
                conn.close()

    return render_template("forgot_password.html")

# ==================================
# VERIFY OTP
# ==================================

@app.route("/verify-otp", methods=["GET", "POST"])
def verify_otp():

    if "reset_user_id" not in session:
        flash("Please request a new OTP.")
        return redirect(url_for("forgot_password"))

    if request.method == "POST":

        entered_otp = request.form.get("otp", "").strip()

        if time.time() > session.get("reset_otp_expiry", 0):
            session.clear()
            flash("OTP expired. Please request a new OTP.")
            return redirect(url_for("forgot_password"))

        if session.get("reset_attempts", 0) >= 5:
            session.clear()
            flash("Too many attempts. Please request a new OTP.")
            return redirect(url_for("forgot_password"))

        session["reset_attempts"] += 1

        entered_hash = hashlib.sha256(
            entered_otp.encode()
        ).hexdigest()

        if not hmac.compare_digest(
            entered_hash,
            session.get("reset_otp_hash", "")
        ):
            flash("Invalid OTP. Please try again.")
            return redirect(url_for("verify_otp"))

        session["otp_verified"] = True

        return redirect(url_for("reset_password"))

    return render_template("verify_otp.html")
# ==================================
# RESET PASSWORD
# ==================================

@app.route("/reset-password", methods=["GET", "POST"])
def reset_password():

    if not session.get("otp_verified") or "reset_user_id" not in session:
        flash("Please verify OTP first.")
        return redirect(url_for("forgot_password"))

    if time.time() > session.get("reset_otp_expiry", 0):
        session.clear()
        flash("OTP expired. Please request a new OTP.")
        return redirect(url_for("forgot_password"))

    if request.method == "POST":

        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        if len(new_password) < 8:
            flash("Password must contain at least 8 characters.")
            return redirect(url_for("reset_password"))

        if new_password != confirm_password:
            flash("Passwords do not match.")
            return redirect(url_for("reset_password"))

        conn = None
        cursor = None

        try:
            conn = get_db_connection()
            cursor = conn.cursor()

            password_hash = generate_password_hash(new_password)

            cursor.execute("""
                UPDATE users
                SET password_hash = %s
                WHERE id = %s AND role = 'citizen'
            """, (password_hash, session["reset_user_id"]))

            conn.commit()

            session.clear()
            flash("Password changed successfully! Please login.")
            return redirect(url_for("login"))

        except Exception as error:
            if conn:
                conn.rollback()

            print("RESET PASSWORD ERROR:", repr(error))
            flash("Unable to reset password. Please try again.")

        finally:
            if cursor:
                cursor.close()

            if conn and conn.is_connected():
                conn.close()

    return render_template("reset_password.html")
# ==================================
# CITIZEN DASHBOARD
# ==================================

@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        flash("Please login first.")
        return redirect(url_for("login"))

    conn = None
    cursor = None

    try:

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                COUNT(*) AS total,
                COALESCE(SUM(status = 'Pending'), 0) AS pending,
                COALESCE(SUM(status = 'In Progress'), 0) AS progress,
                COALESCE(SUM(status = 'Resolved'), 0) AS resolved
            FROM complaints
            WHERE user_id = %s
        """, (session["user_id"],))

        stats = cursor.fetchone()

        cursor.execute("""
            SELECT * FROM complaints
            WHERE user_id = %s
            ORDER BY created_at DESC
            LIMIT 5
        """, (session["user_id"],))

        complaints = cursor.fetchall()
        # CATEGORY-WISE COMPLAINT STATISTICS

        cursor.execute("""
             SELECT category, COUNT(*) AS total
             FROM complaints
            GROUP BY category
       """)

        category_stats = cursor.fetchall()

        return render_template(
            "dashboard.html",
            name=session["user_name"],
            stats=stats,
            complaints=complaints
        )

    except Exception as error:

        print("DASHBOARD ERROR:", repr(error))
        flash("Unable to load dashboard.")

        return render_template(
            "dashboard.html",
            name=session["user_name"],
            stats={
                "total": 0,
                "pending": 0,
                "progress": 0,
                "resolved": 0
            },
            complaints=[]
        )

    finally:

        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()
# ==================================
# CITIZEN PROFILE MANAGEMENT
# ==================================

@app.route("/profile", methods=["GET", "POST"])
def profile():

    if "user_id" not in session:
        flash("Please login first.")
        return redirect(url_for("login"))

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        if request.method == "POST":

            name = request.form.get("name", "").strip()
            mobile = request.form.get("mobile", "").strip()
            village = request.form.get("village", "").strip()

            if not name or not mobile or not village:
                flash("All fields are required.")
                return redirect(url_for("profile"))

            if not mobile.isdigit() or len(mobile) != 10:
                flash("Enter a valid 10-digit mobile number.")
                return redirect(url_for("profile"))

            cursor.execute("""
                UPDATE users
                SET name = %s, mobile = %s, village = %s
                WHERE id = %s AND role = 'citizen'
            """, (name, mobile, village, session["user_id"]))

            conn.commit()

            session["user_name"] = name

            flash("Profile updated successfully!")
            return redirect(url_for("profile"))

        cursor.execute("""
            SELECT name, email, mobile, village
            FROM users
            WHERE id = %s AND role = 'citizen'
        """, (session["user_id"],))

        user = cursor.fetchone()

        if not user:
            flash("Profile not found.")
            return redirect(url_for("dashboard"))

        return render_template("profile.html", user=user)

    except Exception as error:

        print("PROFILE ERROR:", repr(error))
        flash("Unable to update profile.")

    finally:

        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()

    return redirect(url_for("dashboard"))

# ==================================
# ADMIN LOGIN
# ==================================

@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        conn = None
        cursor = None

        try:
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)

            cursor.execute(
                "SELECT * FROM users WHERE email = %s",
                (email,)
            )

            user = cursor.fetchone()

            if user and check_password_hash(
                user["password_hash"], password
            ):

                if user.get("role") != "admin":
                    flash("Access denied. Admin account required.")
                    return redirect(url_for("admin_login"))

                session.clear()
                session["user_id"] = user["id"]
                session["user_name"] = user["name"]

                flash("Admin login successful!")
                return redirect(url_for("admin_dashboard"))

            flash("Invalid admin email or password.")

        except Exception as error:
            print("ADMIN LOGIN ERROR:", repr(error))
            flash("Unable to login.")

        finally:
            if cursor:
                cursor.close()

            if conn and conn.is_connected():
                conn.close()

    return render_template("admin_login.html")



# ==================================
# REGISTER NEW COMPLAINT
# ==================================

@app.route("/complaint/new", methods=["GET", "POST"])
def new_complaint():

    if "user_id" not in session:
        flash("Please login first.")
        return redirect(url_for("login"))

    if request.method == "POST":

        category = request.form.get("category", "").strip()
        subject = request.form.get("subject", "").strip()
        description = request.form.get("description", "").strip()
        village = request.form.get("village", "").strip()

        allowed_categories = [
            "Road Problem",
            "Water Supply",
            "Electricity",
            "Drainage",
            "Sanitation",
            "Street Light",
            "Other"
        ]

        if category not in allowed_categories:
            flash("Please select a valid category.")
            return redirect(url_for("new_complaint"))

        if not all([subject, description, village]):
            flash("Please fill all fields.")
            return redirect(url_for("new_complaint"))


        upload_fields = {
                    "complaint_photo": [".jpg", ".jpeg", ".png"],
                    "aadhaar_document": [".pdf", ".jpg", ".jpeg", ".png"],
                    "residence_certificate": [".pdf", ".jpg", ".jpeg", ".png"]
                }

        uploaded_files = {}
        saved_files = []

        def validate_file(file, allowed_extensions):

                    if not file or not file.filename:
                        return None

                    extension = os.path.splitext(file.filename)[1].lower()

                    if extension not in allowed_extensions:
                        raise ValueError("Invalid file extension.")

                    file.stream.seek(0, os.SEEK_END)
                    file_size = file.stream.tell()
                    file.stream.seek(0)

                    if file_size > 3 * 1024 * 1024:
                        raise ValueError("Each file must be under 3 MB.")

                    if file_size == 0:
                        raise ValueError("Empty files are not allowed.")

                    signature = file.stream.read(8)
                    file.stream.seek(0)

                    valid_signatures = {
                        ".jpg": signature.startswith(b"\xff\xd8\xff"),
                        ".jpeg": signature.startswith(b"\xff\xd8\xff"),
                        ".png": signature.startswith(b"\x89PNG\r\n\x1a\n"),
                        ".pdf": signature.startswith(b"%PDF")
                    }

                    if not valid_signatures.get(extension, False):
                        raise ValueError("File content does not match its extension.")

                    return extension

        try:

                    # Validate all files before saving any
                    for field, extensions in upload_fields.items():

                        file = request.files.get(field)

                        extension = validate_file(file, extensions)

                        if extension:
                            uploaded_files[field] = (file, extension)

        except ValueError as error:

                 flash(str(error))
                 return redirect(url_for("new_complaint"))

        # ==================================
        # AI PRIORITY PREDICTION
        # ==================================

        priority = None

        try:

            model_path = os.path.join(
                app.root_path,
                "priority_model.pkl"
            )

            with open(model_path, "rb") as file:

                priority_model = pickle.load(file)

            priority = priority_model.predict([description])[0]

            print("AI PRIORITY PREDICTED")

        except Exception:

            print("Priority prediction unavailable.")

        # ==================================
        # GENERATE COMPLAINT ID
        # ==================================

        complaint_id = "GV" + uuid.uuid4().hex[:10].upper()

        conn = None
        cursor = None

        try:

            # Create private folder


            # ==================================
            # SAVE FILES PRIVATELY
            # ==================================

            saved_names = {
    "complaint_photo": None,
    "aadhaar_document": None,
    "residence_certificate": None
}

            for field, (file, extension) in uploaded_files.items():

                pathname = upload_private_file(file, extension)

                saved_names[field] = pathname

            # ==================================
            # DATABASE INSERT
            # ==================================

            conn = get_db_connection()
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO complaints
                (
                    user_id,
                    complaint_id,
                    category,
                    subject,
                    description,
                    village,
                    status,
                    priority,
                    complaint_photo,
                    aadhaar_document,
                    residence_certificate
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (

                session["user_id"],
                complaint_id,
                category,
                subject,
                description,
                village,
                "Pending",
                priority,
                saved_names["complaint_photo"],
                saved_names["aadhaar_document"],
                saved_names["residence_certificate"]

            ))

            conn.commit()

            flash(
                "Complaint submitted successfully! ID: "
                + complaint_id
            )

            return redirect(url_for("my_complaints"))

        except Exception:

            if conn:
                conn.rollback()

            # Remove uploaded files if database save fails
                        # Remove uploaded Blob files if database save fails
            for pathname in saved_files:

                try:
                    blob.delete_blob(pathname)

                except Exception as cleanup_error:
                    print("BLOB CLEANUP ERROR:", cleanup_error)

            flash("Unable to submit complaint. Please try again.")

        finally:

            if cursor:
                cursor.close()

            if conn and conn.is_connected():
                conn.close()

    return render_template("complaint.html")
# ==================================
# MY COMPLAINTS
# ==================================

@app.route("/my-complaints")
def my_complaints():

    if "user_id" not in session:
        flash("Please login first.")
        return redirect(url_for("login"))

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT *
            FROM complaints
            WHERE user_id = %s
            ORDER BY created_at DESC
        """, (session["user_id"],))

        complaints = cursor.fetchall()

        return render_template(
            "my_complaints.html",
            complaints=complaints,
            name=session["user_name"]
        )

    except Exception as error:
        print("MY COMPLAINTS ERROR:", repr(error))
        flash("Unable to load complaints.")
        return redirect(url_for("dashboard"))

    finally:
        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()

# ==================================
# CITIZEN DOWNLOAD COMPLAINT PDF
# ==================================

@app.route("/citizen/download-report/<int:complaint_id>")
def citizen_download_complaint_report(complaint_id):

    if "user_id" not in session:
        flash("Please login first.")
        return redirect(url_for("login"))

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # FETCH ONLY LOGGED-IN CITIZEN'S COMPLAINT
        cursor.execute("""
            SELECT
                c.*,
                u.name AS citizen_name,
                u.email AS citizen_email,
                u.mobile AS citizen_mobile
            FROM complaints c
            JOIN users u ON c.user_id = u.id
            WHERE c.id = %s AND c.user_id = %s
        """, (complaint_id, session["user_id"]))

        complaint = cursor.fetchone()

        if not complaint:
            flash("Complaint not found.")
            return redirect(url_for("my_complaints"))

        # CREATE PDF
        buffer = BytesIO()

        pdf = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=40,
            leftMargin=40,
            topMargin=40,
            bottomMargin=40
        )

        styles = getSampleStyleSheet()
        elements = []

        elements.append(
            Paragraph("GramVikas - Complaint Report", styles["Title"])
        )

        elements.append(Spacer(1, 20))

        data = [
            ["Field", "Details"],
            ["Complaint ID", str(complaint["complaint_id"])],
            ["Citizen Name", str(complaint["citizen_name"])],
            ["Email", str(complaint["citizen_email"])],
            ["Mobile", str(complaint["citizen_mobile"])],
            ["Category", str(complaint["category"])],
            ["AI Priority", str(complaint.get("priority") or "Not Assigned")],
            ["Subject", Paragraph(str(complaint["subject"]), styles["Normal"])],
            ["Description", Paragraph(str(complaint["description"]), styles["Normal"])],
            ["Village", str(complaint["village"])],
            ["Current Status", str(complaint["status"])],
            ["Complaint Date", str(complaint["created_at"])],
            ["Admin Remarks", Paragraph(str(complaint.get("admin_remarks") or "No remarks"), styles["Normal"])]
        ]

        table = Table(data, colWidths=[130, 350])

        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#087454")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.7, colors.grey),
            ("BACKGROUND", (0, 1), (0, -1), colors.HexColor("#e8f5ef")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 9),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 9)
        ]))

        elements.append(table)

        pdf.build(elements)

        buffer.seek(0)

        return send_file(
            buffer,
            as_attachment=True,
            download_name=f"GramVikas_{complaint['complaint_id']}.pdf",
            mimetype="application/pdf"
        )

    except Exception as error:

        print("CITIZEN PDF ERROR:", repr(error))
        flash("Unable to generate complaint PDF.")
        return redirect(url_for("my_complaints"))

    finally:

        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()
# ==========================================
# CITIZEN COMPLAINT DETAILS
# ==========================================

@app.route("/my-complaints/<int:complaint_id>")
def citizen_complaint_details(complaint_id):

    if "user_id" not in session:
        flash("Please login first.")
        return redirect(url_for("login"))

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT *
            FROM complaints
            WHERE id = %s AND user_id = %s
        """, (complaint_id, session["user_id"]))

        complaint = cursor.fetchone()

        if complaint is None:
            flash("Complaint not found.")
            return redirect(url_for("my_complaints"))

        return render_template(
            "citizen_complaint_details.html",
            complaint=complaint
        )

    except Exception as error:
        print("CITIZEN COMPLAINT DETAILS ERROR:", repr(error))
        flash("Unable to load complaint details.")
        return redirect(url_for("my_complaints"))

    finally:
        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()


# ==================================
# TRACK COMPLAINT
# ==================================

@app.route("/track-complaint", methods=["GET", "POST"])
def track_complaint():

    if "user_id" not in session:
        flash("Please login first.")
        return redirect(url_for("login"))

    complaint = None

    if request.method == "POST":

        complaint_id = request.form.get(
            "complaint_id", ""
        ).strip().upper()

        conn = None
        cursor = None

        try:

            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)

            cursor.execute("""
                SELECT * FROM complaints
                WHERE complaint_id = %s AND user_id = %s
            """, (complaint_id, session["user_id"]))

            complaint = cursor.fetchone()

            if not complaint:
                flash("Complaint not found.")

        except Exception as error:

            print("TRACK ERROR:", repr(error))
            flash("Unable to track complaint.")

        finally:

            if cursor:
                cursor.close()

            if conn and conn.is_connected():
                conn.close()

    return render_template(
        "track_complaint.html",
        complaint=complaint
    )


# ==================================
# ADMIN LOGIN CHECK
# ==================================

def admin_required():

    if "user_id" not in session:
        return False

    conn = None
    cursor = None

    try:

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT role FROM users WHERE id = %s",
            (session["user_id"],)
        )

        user = cursor.fetchone()

        return bool(user and user["role"] == "admin")

    except Exception as error:

        print("ADMIN CHECK ERROR:", repr(error))
        return False

    finally:

        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()


# ==================================
# ADMIN DASHBOARD
# ==================================

@app.route("/admin")
def admin_dashboard():

    if not admin_required():
        flash("Admin access required.")
        return redirect(url_for("admin_login"))

    search = request.args.get("search", "").strip()
    category = request.args.get("category", "").strip()
    status = request.args.get("status", "").strip()
    priority = request.args.get("priority", "").strip()

    # DATE FILTER
    from_date = request.args.get("from_date", "").strip()
    to_date = request.args.get("to_date", "").strip()

    conn = None
    cursor = None

    try:

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # DASHBOARD STATISTICS
        cursor.execute("""
            SELECT
                COUNT(*) AS total,
                COALESCE(SUM(status = 'Pending'), 0) AS pending,
                COALESCE(SUM(status = 'In Progress'), 0) AS progress,
                COALESCE(SUM(status = 'Resolved'), 0) AS resolved
            FROM complaints
        """)

        stats = cursor.fetchone()

        # TOTAL CITIZENS
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM users
            WHERE role = 'citizen'
        """)

        citizens = cursor.fetchone()["total"]

        # CATEGORY-WISE STATISTICS
        cursor.execute("""
            SELECT category, COUNT(*) AS total
            FROM complaints
            GROUP BY category
        """)

        category_stats = cursor.fetchall()

        # STATUS-WISE STATISTICS
        cursor.execute("""
            SELECT status, COUNT(*) AS total
            FROM complaints
            GROUP BY status
        """)

        status_stats = cursor.fetchall()

        # SEARCH AND FILTER
        query = """
            SELECT
                complaints.*,
                users.name AS citizen_name,
                users.mobile AS citizen_mobile
            FROM complaints
            JOIN users ON complaints.user_id = users.id
            WHERE 1=1
        """

        params = []

        if search:
            query += """
                AND (
                    complaints.complaint_id LIKE %s
                    OR users.name LIKE %s
                    OR complaints.village LIKE %s
                )
            """

            search_value = "%" + search + "%"

            params.extend([
                search_value,
                search_value,
                search_value
            ])

        if category:
            query += " AND complaints.category = %s"
            params.append(category)

        if status:
            query += " AND complaints.status = %s"
            params.append(status)

        if priority:
            query += " AND complaints.priority = %s"
            params.append(priority)

        # FROM DATE FILTER
        if from_date:
            query += " AND DATE(complaints.created_at) >= %s"
            params.append(from_date)

        # TO DATE FILTER
        if to_date:
            query += " AND DATE(complaints.created_at) <= %s"
            params.append(to_date)

        query += " ORDER BY complaints.created_at DESC"

        cursor.execute(query, tuple(params))
        complaints = cursor.fetchall()

        return render_template(
            "admin_dashboard.html",
            stats=stats,
            complaints=complaints,
            citizens=citizens,
            search=search,
            selected_category=category,
            selected_status=status,
            selected_priority=priority,
            from_date=from_date,
            to_date=to_date,
            category_stats=category_stats,
            status_stats=status_stats
        )

    except Exception as error:

        print("ADMIN DASHBOARD ERROR:", repr(error))
        flash("Unable to load admin dashboard.")
        return redirect(url_for("dashboard"))

    finally:

        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()
# ==================================
# VIEW COMPLAINT DETAILS
# ==================================

@app.route("/admin/complaint/<int:complaint_id>")
def view_complaint(complaint_id):

    if not admin_required():
        flash("Admin access required.")
        return redirect(url_for("admin_login"))

    conn = None
    cursor = None

    try:

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                complaints.*,
                users.name AS citizen_name,
                users.email AS citizen_email,
                users.mobile AS citizen_mobile
            FROM complaints
            JOIN users ON complaints.user_id = users.id
            WHERE complaints.id = %s
        """, (complaint_id,))

        complaint = cursor.fetchone()

        if not complaint:
            flash("Complaint not found.")
            return redirect(url_for("admin_dashboard"))

        return render_template(
            "complaint_details.html",
            complaint=complaint
        )

    except Exception as error:

        print("COMPLAINT DETAILS ERROR:", repr(error))
        flash("Unable to load complaint details.")
        return redirect(url_for("admin_dashboard"))

    finally:

        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()

@app.route("/admin/complaint-file/<int:complaint_id>/<document_type>")
def view_complaint_file(complaint_id, document_type):

    # ADMIN AUTHENTICATION
    if not admin_required():
        flash("Admin access required.")
        return redirect(url_for("admin_login"))

    # ALLOWED DOCUMENT TYPES
    allowed_documents = {
        "photo": "complaint_photo",
        "aadhaar": "aadhaar_document",
        "residence": "residence_certificate"
    }

    if document_type not in allowed_documents:
        flash("Invalid document request.")
        return redirect(url_for("admin_dashboard"))

    conn = None
    cursor = None

    try:

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        column_name = allowed_documents[document_type]

        cursor.execute(
            f"SELECT {column_name} FROM complaints WHERE id = %s",
            (complaint_id,)
        )

        result = cursor.fetchone()

        if not result or not result[column_name]:
            flash("Document not found.")
            return redirect(url_for(
                "view_complaint",
                complaint_id=complaint_id
            ))

                # ==================================
        # FETCH PRIVATE FILE FROM VERCEL BLOB
        # ==================================

        blob_pathname = result[column_name]
        filename = os.path.basename(blob_pathname)

        if not blob_pathname.startswith("complaints/"):
            flash("Invalid file path.")
            return redirect(url_for(
                "view_complaint",
                complaint_id=complaint_id
            ))

        import mimetypes

        mime_type, _ = mimetypes.guess_type(filename)

        allowed_mime_types = [
            "application/pdf",
            "image/jpeg",
            "image/png"
        ]

        if mime_type not in allowed_mime_types:
            flash("Unsupported document format.")
            return redirect(url_for(
                "view_complaint",
                complaint_id=complaint_id
            ))

        blob_result = blob.get_blob(
            blob_pathname,
            access="private"
        )

        response = send_file(
            BytesIO(blob_result.body),
            mimetype=mime_type,
            as_attachment=False,
            download_name=filename,
            conditional=False,
            max_age=0
        )

        response.headers["Cache-Control"] = "no-store, private"
        response.headers["X-Content-Type-Options"] = "nosniff"

        return response

    except Exception as error:

        print("DOCUMENT VIEW ERROR:", repr(error))
        flash("Unable to open document.")

        return redirect(url_for(
            "view_complaint",
            complaint_id=complaint_id
        ))

    finally:

        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()
# ==================================
# UPDATE COMPLAINT STATUS + EMAIL
# ==================================

@app.route("/admin/update-status/<int:complaint_id>", methods=["POST"])
def update_complaint_status(complaint_id):

    if not admin_required():
        flash("Admin access required.")
        return redirect(url_for("admin_login"))

    status = request.form.get("status", "").strip()
    admin_remarks = request.form.get("admin_remarks", "").strip()

    allowed_statuses = ["Pending", "In Progress", "Resolved"]

    if status not in allowed_statuses:
        flash("Invalid complaint status.")
        return redirect(url_for("admin_dashboard"))

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # FETCH COMPLAINT AND CITIZEN EMAIL
        cursor.execute("""
            SELECT
                c.id,
                c.complaint_id,
                c.subject,
                c.status,
                u.name,
                u.email
            FROM complaints c
            JOIN users u ON c.user_id = u.id
            WHERE c.id = %s
        """, (complaint_id,))

        complaint = cursor.fetchone()

        if complaint is None:
            flash("Complaint ID does not exist.")
            return redirect(url_for("admin_dashboard"))

        old_status = complaint["status"]

        # UPDATE COMPLAINT
        cursor.execute("""
            UPDATE complaints
            SET status = %s,
                admin_remarks = %s
            WHERE id = %s
        """, (status, admin_remarks, complaint_id))

        conn.commit()

        flash("Complaint status updated successfully.")

        # SEND EMAIL ONLY IF STATUS CHANGED
        if old_status != status:

            try:
                if not app.config.get("MAIL_USERNAME") or not app.config.get("MAIL_PASSWORD"):
                    raise RuntimeError("Email configuration missing.")

                message = EmailMessage()

                message["Subject"] = "GramVikas Complaint Status Update"
                message["From"] = app.config["MAIL_USERNAME"]
                message["To"] = complaint["email"]

                message.set_content(
                    f"""Dear {complaint['name']},

Your complaint status has been updated.

Complaint ID: {complaint['complaint_id']}
Subject: {complaint['subject']}

Previous Status: {old_status}
New Status: {status}

Admin Remarks: {admin_remarks or 'No remarks added.'}

Please login to GramVikas to view your complaint details.

Regards,
GramVikas Administration Team
"""
                )

                with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as smtp:
                    smtp.ehlo()
                    smtp.starttls()
                    smtp.ehlo()

                    smtp.login(
                        app.config["MAIL_USERNAME"],
                        app.config["MAIL_PASSWORD"]
                    )

                    smtp.send_message(message)

                print("STATUS UPDATE EMAIL SENT SUCCESSFULLY!")

                flash("Email notification sent to citizen.")

            except Exception as email_error:

                print("STATUS EMAIL ERROR:", repr(email_error))

                flash("Status updated, but email notification could not be sent.")

    except Exception as error:

        if conn:
            conn.rollback()

        print("STATUS UPDATE ERROR:", repr(error))
        flash("Unable to update complaint.")

    finally:

        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()

    return redirect(url_for("admin_dashboard"))
# ==================================
# DOWNLOAD COMPLAINT PDF REPORT
# ==================================

@app.route("/admin/download-report/<int:complaint_id>")
def download_complaint_report(complaint_id):

    if not admin_required():
        flash("Admin access required.")
        return redirect(url_for("admin_login"))

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                c.*,
                u.name AS citizen_name,
                u.email AS citizen_email,
                u.mobile AS citizen_mobile
            FROM complaints c
            JOIN users u ON c.user_id = u.id
            WHERE c.id = %s
        """, (complaint_id,))

        complaint = cursor.fetchone()

        if not complaint:
            flash("Complaint not found.")
            return redirect(url_for("admin_dashboard"))

        # CREATE PDF IN MEMORY
        buffer = BytesIO()

        pdf = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=40,
            leftMargin=40,
            topMargin=40,
            bottomMargin=40
        )

        styles = getSampleStyleSheet()
        elements = []

        elements.append(
            Paragraph("GramVikas - Complaint Report", styles["Title"])
        )

        elements.append(Spacer(1, 20))

        data = [
            ["Field", "Details"],
            ["Complaint ID", complaint["complaint_id"]],
            ["Citizen Name", complaint["citizen_name"]],
            ["Email", complaint["citizen_email"]],
            ["Mobile", complaint["citizen_mobile"]],
            ["Category", complaint["category"]],
            ["Priority", complaint.get("priority") or "Not Assigned"],
            ["Subject", Paragraph(str(complaint["subject"]), styles["Normal"])],
            ["Description", Paragraph(str(complaint["description"]), styles["Normal"])],
            ["Village", complaint["village"]],
            ["Status", complaint["status"]],
            ["Created At", str(complaint["created_at"])],
            ["Admin Remarks", Paragraph(str(complaint.get("admin_remarks") or "No remarks"), styles["Normal"])]
        ]

        table = Table(data, colWidths=[130, 350])

        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#087454")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.7, colors.grey),
            ("BACKGROUND", (0, 1), (0, -1), colors.HexColor("#e8f5ef")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 9),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 9)
        ]))

        elements.append(table)

        pdf.build(elements)

        buffer.seek(0)

        return send_file(
            buffer,
            as_attachment=True,
            download_name=f"GramVikas_{complaint['complaint_id']}.pdf",
            mimetype="application/pdf"
        )

    except Exception as error:

        print("PDF REPORT ERROR:", repr(error))
        flash("Unable to generate complaint PDF.")
        return redirect(url_for("admin_dashboard"))

    finally:

        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()
# ==================================
# LOGOUT
# ==================================

@app.route("/logout")
def logout():

    session.clear()

    flash("You have been logged out.")

    return redirect(url_for("login"))


# ==================================
# DATABASE TEST
# ==================================



# ==================================
# AI COMPLAINT CATEGORY PREDICTION
# ==================================

@app.route("/predict-category", methods=["POST"])
def predict_category():

    print("AI PREDICTION ROUTE CALLED")

    if "user_id" not in session:
        return jsonify({
            "success": False,
            "message": "Please login first."
        }), 401

    try:
        data = request.get_json() or {}
        description = data.get("description", "").strip()

        if len(description) < 5:
            return jsonify({
                "success": False,
                "message": "Please enter a longer complaint description."
            }), 400

        model_path = os.path.join(
            app.root_path,
            "complaint_model.pkl"
        )

        with open(model_path, "rb") as file:
            model = pickle.load(file)

        prediction = model.predict([description])[0]

        print("AI PREDICTED CATEGORY:", prediction)

        return jsonify({
            "success": True,
            "category": prediction
        })

    except Exception as error:

        print("AI PREDICTION ERROR:", repr(error))

        return jsonify({
            "success": False,
            "message": "AI prediction is currently unavailable."
        }), 500

# ==========================================================
# GOVERNMENT SCHEMES DATABASE
# ==========================================================

SCHEMES = {

    # 1. PMAY-G
    "pmay-g": {
        "name": "Pradhan Mantri Awaas Yojana - Gramin",
        "hindi": "à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤†à¤µà¤¾à¤¸ à¤¯à¥‹à¤œà¤¨à¤¾ - à¤—à¥à¤°à¤¾à¤®à¥€à¤£",
        "category": "Housing / à¤†à¤µà¤¾à¤¸",
        "icon": "ðŸ ",

        "about_en": "PMAY-G is a government housing scheme that aims to provide pucca houses with basic amenities to eligible rural households living in kutcha or dilapidated houses.",
        "about_hi": "à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤†à¤µà¤¾à¤¸ à¤¯à¥‹à¤œà¤¨à¤¾ à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤•à¥à¤·à¥‡à¤¤à¥à¤°à¥‹à¤‚ à¤®à¥‡à¤‚ à¤•à¤šà¥à¤šà¥‡ à¤¯à¤¾ à¤œà¤°à¥à¤œà¤° à¤®à¤•à¤¾à¤¨à¥‹à¤‚ à¤®à¥‡à¤‚ à¤°à¤¹à¤¨à¥‡ à¤µà¤¾à¤²à¥‡ à¤ªà¤¾à¤¤à¥à¤° à¤ªà¤°à¤¿à¤µà¤¾à¤°à¥‹à¤‚ à¤•à¥‹ à¤¬à¥à¤¨à¤¿à¤¯à¤¾à¤¦à¥€ à¤¸à¥à¤µà¤¿à¤§à¤¾à¤“à¤‚ à¤•à¥‡ à¤¸à¤¾à¤¥ à¤ªà¤•à¥à¤•à¤¾ à¤®à¤•à¤¾à¤¨ à¤‰à¤ªà¤²à¤¬à¥à¤§ à¤•à¤°à¤¾à¤¨à¥‡ à¤•à¥€ à¤¸à¤°à¤•à¤¾à¤°à¥€ à¤¯à¥‹à¤œà¤¨à¤¾ à¤¹à¥ˆà¥¤",

        "benefits_en": [
            "Financial assistance for construction of pucca houses.",
            "Support for eligible rural households.",
            "Basic amenities in rural housing.",
            "Improvement in living conditions.",
            "Support for sanitation through convergence with other schemes."
        ],
        "benefits_hi": [
            "à¤ªà¤•à¥à¤•à¤¾ à¤®à¤•à¤¾à¤¨ à¤¬à¤¨à¤¾à¤¨à¥‡ à¤•à¥‡ à¤²à¤¿à¤ à¤†à¤°à¥à¤¥à¤¿à¤• à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤",
            "à¤ªà¤¾à¤¤à¥à¤° à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤ªà¤°à¤¿à¤µà¤¾à¤°à¥‹à¤‚ à¤•à¥‹ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤",
            "à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤†à¤µà¤¾à¤¸ à¤®à¥‡à¤‚ à¤¬à¥à¤¨à¤¿à¤¯à¤¾à¤¦à¥€ à¤¸à¥à¤µà¤¿à¤§à¤¾à¤à¤à¥¤",
            "à¤°à¤¹à¤¨à¥‡ à¤•à¥€ à¤¸à¥à¤¥à¤¿à¤¤à¤¿ à¤®à¥‡à¤‚ à¤¸à¥à¤§à¤¾à¤°à¥¤",
            "à¤…à¤¨à¥à¤¯ à¤¯à¥‹à¤œà¤¨à¤¾à¤“à¤‚ à¤•à¥‡ à¤®à¤¾à¤§à¥à¤¯à¤® à¤¸à¥‡ à¤¸à¥à¤µà¤šà¥à¤›à¤¤à¤¾ à¤¸à¥à¤µà¤¿à¤§à¤¾à¤“à¤‚ à¤®à¥‡à¤‚ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤"
        ],

        "eligibility_en": "Eligibility is determined through the official rural housing beneficiary selection process and applicable government guidelines.",
        "eligibility_hi": "à¤ªà¤¾à¤¤à¥à¤°à¤¤à¤¾ à¤†à¤§à¤¿à¤•à¤¾à¤°à¤¿à¤• à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤†à¤µà¤¾à¤¸ à¤²à¤¾à¤­à¤¾à¤°à¥à¤¥à¥€ à¤šà¤¯à¤¨ à¤ªà¥à¤°à¤•à¥à¤°à¤¿à¤¯à¤¾ à¤”à¤° à¤¸à¤°à¤•à¤¾à¤°à¥€ à¤¦à¤¿à¤¶à¤¾-à¤¨à¤¿à¤°à¥à¤¦à¥‡à¤¶à¥‹à¤‚ à¤•à¥‡ à¤…à¤¨à¥à¤¸à¤¾à¤° à¤¨à¤¿à¤°à¥à¤§à¤¾à¤°à¤¿à¤¤ à¤¹à¥‹à¤¤à¥€ à¤¹à¥ˆà¥¤",

        "documents_en": [
            "Aadhaar Card",
            "Identity proof",
            "Bank account details",
            "Address details",
            "Other documents required by authorities"
        ],
        "documents_hi": [
            "à¤†à¤§à¤¾à¤° à¤•à¤¾à¤°à¥à¤¡",
            "à¤ªà¤¹à¤šà¤¾à¤¨ à¤ªà¥à¤°à¤®à¤¾à¤£",
            "à¤¬à¥ˆà¤‚à¤• à¤–à¤¾à¤¤à¥‡ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤ªà¤¤à¥‡ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤…à¤§à¤¿à¤•à¤¾à¤°à¤¿à¤¯à¥‹à¤‚ à¤¦à¥à¤µà¤¾à¤°à¤¾ à¤®à¤¾à¤à¤—à¥‡ à¤—à¤ à¤…à¤¨à¥à¤¯ à¤¦à¤¸à¥à¤¤à¤¾à¤µà¥‡à¤œ"
        ],

        "apply_en": "Contact your Gram Panchayat or Block Development Office to check eligibility and application status.",
        "apply_hi": "à¤ªà¤¾à¤¤à¥à¤°à¤¤à¤¾ à¤”à¤° à¤†à¤µà¥‡à¤¦à¤¨ à¤•à¥€ à¤¸à¥à¤¥à¤¿à¤¤à¤¿ à¤œà¤¾à¤¨à¤¨à¥‡ à¤•à¥‡ à¤²à¤¿à¤ à¤…à¤ªà¤¨à¥€ à¤—à¥à¤°à¤¾à¤® à¤ªà¤‚à¤šà¤¾à¤¯à¤¤ à¤¯à¤¾ à¤ªà¥à¤°à¤–à¤‚à¤¡ à¤µà¤¿à¤•à¤¾à¤¸ à¤•à¤¾à¤°à¥à¤¯à¤¾à¤²à¤¯ à¤¸à¥‡ à¤¸à¤‚à¤ªà¤°à¥à¤• à¤•à¤°à¥‡à¤‚à¥¤",

        "website": "https://pmayg.nic.in/"
    },

    # 2. PM KISAN
    "pm-kisan": {
        "name": "PM Kisan Samman Nidhi",
        "hindi": "à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤•à¤¿à¤¸à¤¾à¤¨ à¤¸à¤®à¥à¤®à¤¾à¤¨ à¤¨à¤¿à¤§à¤¿",
        "category": "Agriculture / à¤•à¥ƒà¤·à¤¿",
        "icon": "ðŸŒ¾",

        "about_en": "PM-KISAN is a Central Sector Scheme that provides income support to eligible landholding farmer families through direct benefit transfer.",
        "about_hi": "à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤•à¤¿à¤¸à¤¾à¤¨ à¤¸à¤®à¥à¤®à¤¾à¤¨ à¤¨à¤¿à¤§à¤¿ à¤¯à¥‹à¤œà¤¨à¤¾ à¤ªà¤¾à¤¤à¥à¤° à¤­à¥‚à¤®à¤¿à¤§à¤¾à¤°à¤• à¤•à¤¿à¤¸à¤¾à¤¨ à¤ªà¤°à¤¿à¤µà¤¾à¤°à¥‹à¤‚ à¤•à¥‹ à¤ªà¥à¤°à¤¤à¥à¤¯à¤•à¥à¤· à¤²à¤¾à¤­ à¤¹à¤¸à¥à¤¤à¤¾à¤‚à¤¤à¤°à¤£ à¤•à¥‡ à¤®à¤¾à¤§à¥à¤¯à¤® à¤¸à¥‡ à¤†à¤°à¥à¤¥à¤¿à¤• à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾ à¤ªà¥à¤°à¤¦à¤¾à¤¨ à¤•à¤°à¤¤à¥€ à¤¹à¥ˆà¥¤",

        "benefits_en": [
            "Annual financial assistance of â‚¹6,000 to eligible farmer families.",
            "Payment in three equal instalments.",
            "Direct transfer to the beneficiary bank account.",
            "Support for agricultural and household needs.",
            "Online beneficiary status checking facility."
        ],
        "benefits_hi": [
            "à¤ªà¤¾à¤¤à¥à¤° à¤•à¤¿à¤¸à¤¾à¤¨ à¤ªà¤°à¤¿à¤µà¤¾à¤°à¥‹à¤‚ à¤•à¥‹ à¤ªà¥à¤°à¤¤à¤¿à¤µà¤°à¥à¤· â‚¹6,000 à¤•à¥€ à¤†à¤°à¥à¤¥à¤¿à¤• à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤",
            "à¤¤à¥€à¤¨ à¤¸à¤®à¤¾à¤¨ à¤•à¤¿à¤¸à¥à¤¤à¥‹à¤‚ à¤®à¥‡à¤‚ à¤­à¥à¤—à¤¤à¤¾à¤¨à¥¤",
            "à¤²à¤¾à¤­à¤¾à¤°à¥à¤¥à¥€ à¤•à¥‡ à¤¬à¥ˆà¤‚à¤• à¤–à¤¾à¤¤à¥‡ à¤®à¥‡à¤‚ à¤¸à¥€à¤§à¥‡ à¤°à¤¾à¤¶à¤¿ à¤­à¥‡à¤œà¤¨à¤¾à¥¤",
            "à¤•à¥ƒà¤·à¤¿ à¤”à¤° à¤˜à¤°à¥‡à¤²à¥‚ à¤†à¤µà¤¶à¥à¤¯à¤•à¤¤à¤¾à¤“à¤‚ à¤®à¥‡à¤‚ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤",
            "à¤‘à¤¨à¤²à¤¾à¤‡à¤¨ à¤²à¤¾à¤­à¤¾à¤°à¥à¤¥à¥€ à¤¸à¥à¤¥à¤¿à¤¤à¤¿ à¤œà¤¾à¤à¤šà¤¨à¥‡ à¤•à¥€ à¤¸à¥à¤µà¤¿à¤§à¤¾à¥¤"
        ],

        "eligibility_en": "Eligible landholding farmer families are covered subject to scheme conditions and exclusion criteria.",
        "eligibility_hi": "à¤¯à¥‹à¤œà¤¨à¤¾ à¤•à¥€ à¤¶à¤°à¥à¤¤à¥‹à¤‚ à¤”à¤° à¤…à¤ªà¤µà¤°à¥à¤œà¤¨ à¤®à¤¾à¤¨à¤¦à¤‚à¤¡à¥‹à¤‚ à¤•à¥‡ à¤…à¤§à¥€à¤¨ à¤ªà¤¾à¤¤à¥à¤° à¤­à¥‚à¤®à¤¿à¤§à¤¾à¤°à¤• à¤•à¤¿à¤¸à¤¾à¤¨ à¤ªà¤°à¤¿à¤µà¤¾à¤° à¤‡à¤¸à¤®à¥‡à¤‚ à¤¶à¤¾à¤®à¤¿à¤² à¤¹à¥‹à¤¤à¥‡ à¤¹à¥ˆà¤‚à¥¤",

        "documents_en": [
            "Aadhaar Card",
            "Land ownership records",
            "Bank account details",
            "Mobile number",
            "Other required verification details"
        ],
        "documents_hi": [
            "à¤†à¤§à¤¾à¤° à¤•à¤¾à¤°à¥à¤¡",
            "à¤­à¥‚à¤®à¤¿ à¤¸à¥à¤µà¤¾à¤®à¤¿à¤¤à¥à¤µ à¤°à¤¿à¤•à¥‰à¤°à¥à¤¡",
            "à¤¬à¥ˆà¤‚à¤• à¤–à¤¾à¤¤à¥‡ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤®à¥‹à¤¬à¤¾à¤‡à¤² à¤¨à¤‚à¤¬à¤°",
            "à¤…à¤¨à¥à¤¯ à¤†à¤µà¤¶à¥à¤¯à¤• à¤¸à¤¤à¥à¤¯à¤¾à¤ªà¤¨ à¤µà¤¿à¤µà¤°à¤£"
        ],

        "apply_en": "Visit the official PM-KISAN portal or contact your local agriculture office or Common Service Centre.",
        "apply_hi": "à¤†à¤§à¤¿à¤•à¤¾à¤°à¤¿à¤• PM-KISAN à¤ªà¥‹à¤°à¥à¤Ÿà¤² à¤ªà¤° à¤œà¤¾à¤à¤ à¤¯à¤¾ à¤¸à¥à¤¥à¤¾à¤¨à¥€à¤¯ à¤•à¥ƒà¤·à¤¿ à¤•à¤¾à¤°à¥à¤¯à¤¾à¤²à¤¯ à¤…à¤¥à¤µà¤¾ à¤•à¥‰à¤®à¤¨ à¤¸à¤°à¥à¤µà¤¿à¤¸ à¤¸à¥‡à¤‚à¤Ÿà¤° à¤¸à¥‡ à¤¸à¤‚à¤ªà¤°à¥à¤• à¤•à¤°à¥‡à¤‚à¥¤",

        "website": "https://pmkisan.gov.in/"
    },

    # 3. JAL JEEVAN MISSION
    "jal-jeevan": {
        "name": "Jal Jeevan Mission",
        "hindi": "à¤œà¤² à¤œà¥€à¤µà¤¨ à¤®à¤¿à¤¶à¤¨",
        "category": "Water Supply / à¤ªà¥‡à¤¯à¤œà¤²",
        "icon": "ðŸ’§",

        "about_en": "Jal Jeevan Mission aims to provide safe and adequate drinking water through household tap connections in rural India.",
        "about_hi": "à¤œà¤² à¤œà¥€à¤µà¤¨ à¤®à¤¿à¤¶à¤¨ à¤•à¤¾ à¤‰à¤¦à¥à¤¦à¥‡à¤¶à¥à¤¯ à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤­à¤¾à¤°à¤¤ à¤•à¥‡ à¤ªà¥à¤°à¤¤à¥à¤¯à¥‡à¤• à¤ªà¤¾à¤¤à¥à¤° à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤ªà¤°à¤¿à¤µà¤¾à¤° à¤¤à¤• à¤˜à¤°à¥‡à¤²à¥‚ à¤¨à¤² à¤•à¤¨à¥‡à¤•à¥à¤¶à¤¨ à¤•à¥‡ à¤®à¤¾à¤§à¥à¤¯à¤® à¤¸à¥‡ à¤¸à¥à¤°à¤•à¥à¤·à¤¿à¤¤ à¤”à¤° à¤ªà¤°à¥à¤¯à¤¾à¤ªà¥à¤¤ à¤ªà¥‡à¤¯à¤œà¤² à¤ªà¤¹à¥à¤à¤šà¤¾à¤¨à¤¾ à¤¹à¥ˆà¥¤",

        "benefits_en": [
            "Household tap water connections.",
            "Access to safe drinking water.",
            "Improved rural sanitation and hygiene.",
            "Reduced effort in collecting water.",
            "Community participation in water management."
        ],
        "benefits_hi": [
            "à¤˜à¤°à¥‡à¤²à¥‚ à¤¨à¤² à¤œà¤² à¤•à¤¨à¥‡à¤•à¥à¤¶à¤¨à¥¤",
            "à¤¸à¥à¤°à¤•à¥à¤·à¤¿à¤¤ à¤ªà¥‡à¤¯à¤œà¤² à¤•à¥€ à¤‰à¤ªà¤²à¤¬à¥à¤§à¤¤à¤¾à¥¤",
            "à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤¸à¥à¤µà¤šà¥à¤›à¤¤à¤¾ à¤”à¤° à¤¸à¥à¤µà¤¾à¤¸à¥à¤¥à¥à¤¯ à¤®à¥‡à¤‚ à¤¸à¥à¤§à¤¾à¤°à¥¤",
            "à¤ªà¤¾à¤¨à¥€ à¤²à¤¾à¤¨à¥‡ à¤®à¥‡à¤‚ à¤²à¤—à¤¨à¥‡ à¤µà¤¾à¤²à¥‡ à¤¶à¥à¤°à¤® à¤®à¥‡à¤‚ à¤•à¤®à¥€à¥¤",
            "à¤œà¤² à¤ªà¥à¤°à¤¬à¤‚à¤§à¤¨ à¤®à¥‡à¤‚ à¤¸à¤¾à¤®à¥à¤¦à¤¾à¤¯à¤¿à¤• à¤­à¤¾à¤—à¥€à¤¦à¤¾à¤°à¥€à¥¤"
        ],

        "eligibility_en": "Rural households covered under the mission and local implementation plans can receive tap water connections.",
        "eligibility_hi": "à¤®à¤¿à¤¶à¤¨ à¤”à¤° à¤¸à¥à¤¥à¤¾à¤¨à¥€à¤¯ à¤•à¤¾à¤°à¥à¤¯à¤¾à¤¨à¥à¤µà¤¯à¤¨ à¤¯à¥‹à¤œà¤¨à¤¾à¤“à¤‚ à¤•à¥‡ à¤…à¤‚à¤¤à¤°à¥à¤—à¤¤ à¤†à¤¨à¥‡ à¤µà¤¾à¤²à¥‡ à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤ªà¤°à¤¿à¤µà¤¾à¤° à¤¨à¤² à¤œà¤² à¤•à¤¨à¥‡à¤•à¥à¤¶à¤¨ à¤ªà¥à¤°à¤¾à¤ªà¥à¤¤ à¤•à¤° à¤¸à¤•à¤¤à¥‡ à¤¹à¥ˆà¤‚à¥¤",

        "documents_en": [
            "Household details",
            "Address proof",
            "Aadhaar or identity details, if required",
            "Local household registration details"
        ],
        "documents_hi": [
            "à¤ªà¤°à¤¿à¤µà¤¾à¤° à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤ªà¤¤à¥‡ à¤•à¤¾ à¤ªà¥à¤°à¤®à¤¾à¤£",
            "à¤†à¤µà¤¶à¥à¤¯à¤•à¤¤à¤¾à¤¨à¥à¤¸à¤¾à¤° à¤†à¤§à¤¾à¤° à¤¯à¤¾ à¤ªà¤¹à¤šà¤¾à¤¨ à¤µà¤¿à¤µà¤°à¤£",
            "à¤¸à¥à¤¥à¤¾à¤¨à¥€à¤¯ à¤ªà¤°à¤¿à¤µà¤¾à¤° à¤ªà¤‚à¤œà¥€à¤•à¤°à¤£ à¤µà¤¿à¤µà¤°à¤£"
        ],

        "apply_en": "Contact your Gram Panchayat or local Jal Jeevan Mission implementation office.",
        "apply_hi": "à¤…à¤ªà¤¨à¥€ à¤—à¥à¤°à¤¾à¤® à¤ªà¤‚à¤šà¤¾à¤¯à¤¤ à¤¯à¤¾ à¤¸à¥à¤¥à¤¾à¤¨à¥€à¤¯ à¤œà¤² à¤œà¥€à¤µà¤¨ à¤®à¤¿à¤¶à¤¨ à¤•à¤¾à¤°à¥à¤¯à¤¾à¤¨à¥à¤µà¤¯à¤¨ à¤•à¤¾à¤°à¥à¤¯à¤¾à¤²à¤¯ à¤¸à¥‡ à¤¸à¤‚à¤ªà¤°à¥à¤• à¤•à¤°à¥‡à¤‚à¥¤",

        "website": "https://jaljeevanmission.gov.in/"
    },

    # 4. PMGSY
    "pmgsy": {
        "name": "Pradhan Mantri Gram Sadak Yojana",
        "hindi": "à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤—à¥à¤°à¤¾à¤® à¤¸à¤¡à¤¼à¤• à¤¯à¥‹à¤œà¤¨à¤¾",
        "category": "Rural Infrastructure / à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤¸à¤¡à¤¼à¤•",
        "icon": "ðŸ›£ï¸",

        "about_en": "PMGSY aims to provide all-weather road connectivity to eligible unconnected rural habitations.",
        "about_hi": "à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤—à¥à¤°à¤¾à¤® à¤¸à¤¡à¤¼à¤• à¤¯à¥‹à¤œà¤¨à¤¾ à¤•à¤¾ à¤‰à¤¦à¥à¤¦à¥‡à¤¶à¥à¤¯ à¤ªà¤¾à¤¤à¥à¤° à¤…à¤¸à¤‚à¤¬à¤¦à¥à¤§ à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤¬à¤¸à¥à¤¤à¤¿à¤¯à¥‹à¤‚ à¤•à¥‹ à¤¹à¤° à¤®à¥Œà¤¸à¤® à¤®à¥‡à¤‚ à¤‰à¤ªà¤¯à¥‹à¤—à¥€ à¤¸à¤¡à¤¼à¤• à¤¸à¤‚à¤ªà¤°à¥à¤• à¤‰à¤ªà¤²à¤¬à¥à¤§ à¤•à¤°à¤¾à¤¨à¤¾ à¤¹à¥ˆà¥¤",

        "benefits_en": [
            "Improved rural road connectivity.",
            "Better access to schools and hospitals.",
            "Improved transportation facilities.",
            "Support for rural economic development.",
            "Better connectivity to markets."
        ],
        "benefits_hi": [
            "à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤¸à¤¡à¤¼à¤• à¤¸à¤‚à¤ªà¤°à¥à¤• à¤®à¥‡à¤‚ à¤¸à¥à¤§à¤¾à¤°à¥¤",
            "à¤¸à¥à¤•à¥‚à¤² à¤”à¤° à¤…à¤¸à¥à¤ªà¤¤à¤¾à¤² à¤¤à¤• à¤¬à¥‡à¤¹à¤¤à¤° à¤ªà¤¹à¥à¤à¤šà¥¤",
            "à¤ªà¤°à¤¿à¤µà¤¹à¤¨ à¤¸à¥à¤µà¤¿à¤§à¤¾à¤“à¤‚ à¤®à¥‡à¤‚ à¤¸à¥à¤§à¤¾à¤°à¥¤",
            "à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤†à¤°à¥à¤¥à¤¿à¤• à¤µà¤¿à¤•à¤¾à¤¸ à¤®à¥‡à¤‚ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤",
            "à¤¬à¤¾à¤œà¤¾à¤°à¥‹à¤‚ à¤¤à¤• à¤¬à¥‡à¤¹à¤¤à¤° à¤¸à¤‚à¤ªà¤°à¥à¤•à¥¤"
        ],

        "eligibility_en": "Rural habitations are selected according to population criteria, connectivity needs and applicable government guidelines.",
        "eligibility_hi": "à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤¬à¤¸à¥à¤¤à¤¿à¤¯à¥‹à¤‚ à¤•à¤¾ à¤šà¤¯à¤¨ à¤œà¤¨à¤¸à¤‚à¤–à¥à¤¯à¤¾ à¤®à¤¾à¤¨à¤¦à¤‚à¤¡, à¤¸à¤‚à¤ªà¤°à¥à¤• à¤†à¤µà¤¶à¥à¤¯à¤•à¤¤à¤¾à¤“à¤‚ à¤”à¤° à¤¸à¤°à¤•à¤¾à¤°à¥€ à¤¦à¤¿à¤¶à¤¾-à¤¨à¤¿à¤°à¥à¤¦à¥‡à¤¶à¥‹à¤‚ à¤•à¥‡ à¤…à¤¨à¥à¤¸à¤¾à¤° à¤•à¤¿à¤¯à¤¾ à¤œà¤¾à¤¤à¤¾ à¤¹à¥ˆà¥¤",

        "documents_en": [
            "Village details",
            "Location information",
            "Population details",
            "Local infrastructure records"
        ],
        "documents_hi": [
            "à¤—à¤¾à¤à¤µ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤¸à¥à¤¥à¤¾à¤¨ à¤•à¥€ à¤œà¤¾à¤¨à¤•à¤¾à¤°à¥€",
            "à¤œà¤¨à¤¸à¤‚à¤–à¥à¤¯à¤¾ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤¸à¥à¤¥à¤¾à¤¨à¥€à¤¯ à¤¬à¥à¤¨à¤¿à¤¯à¤¾à¤¦à¥€ à¤¢à¤¾à¤à¤šà¥‡ à¤•à¥‡ à¤°à¤¿à¤•à¥‰à¤°à¥à¤¡"
        ],

        "apply_en": "Contact the district rural development or PMGSY implementation office to submit connectivity-related information.",
        "apply_hi": "à¤¸à¤¡à¤¼à¤• à¤¸à¤‚à¤ªà¤°à¥à¤• à¤¸à¥‡ à¤¸à¤‚à¤¬à¤‚à¤§à¤¿à¤¤ à¤œà¤¾à¤¨à¤•à¤¾à¤°à¥€ à¤¦à¥‡à¤¨à¥‡ à¤•à¥‡ à¤²à¤¿à¤ à¤œà¤¿à¤²à¤¾ à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤µà¤¿à¤•à¤¾à¤¸ à¤¯à¤¾ PMGSY à¤•à¤¾à¤°à¥à¤¯à¤¾à¤¨à¥à¤µà¤¯à¤¨ à¤•à¤¾à¤°à¥à¤¯à¤¾à¤²à¤¯ à¤¸à¥‡ à¤¸à¤‚à¤ªà¤°à¥à¤• à¤•à¤°à¥‡à¤‚à¥¤",

        "website": "https://pmgsy.nic.in/"
    },

    # 5. SWACHH BHARAT MISSION
    "sbm": {
        "name": "Swachh Bharat Mission - Gramin",
        "hindi": "à¤¸à¥à¤µà¤šà¥à¤› à¤­à¤¾à¤°à¤¤ à¤®à¤¿à¤¶à¤¨ - à¤—à¥à¤°à¤¾à¤®à¥€à¤£",
        "category": "Sanitation / à¤¸à¥à¤µà¤šà¥à¤›à¤¤à¤¾",
        "icon": "ðŸš½",

        "about_en": "Swachh Bharat Mission-Gramin focuses on rural sanitation, ending open defecation and improving solid and liquid waste management.",
        "about_hi": "à¤¸à¥à¤µà¤šà¥à¤› à¤­à¤¾à¤°à¤¤ à¤®à¤¿à¤¶à¤¨ à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤•à¥à¤·à¥‡à¤¤à¥à¤°à¥‹à¤‚ à¤®à¥‡à¤‚ à¤¸à¥à¤µà¤šà¥à¤›à¤¤à¤¾ à¤¬à¤¢à¤¼à¤¾à¤¨à¥‡, à¤–à¥à¤²à¥‡ à¤®à¥‡à¤‚ à¤¶à¥Œà¤š à¤•à¥‹ à¤¸à¤®à¤¾à¤ªà¥à¤¤ à¤•à¤°à¤¨à¥‡ à¤”à¤° à¤ à¥‹à¤¸ à¤à¤µà¤‚ à¤¤à¤°à¤² à¤•à¤šà¤°à¤¾ à¤ªà¥à¤°à¤¬à¤‚à¤§à¤¨ à¤®à¥‡à¤‚ à¤¸à¥à¤§à¤¾à¤° à¤ªà¤° à¤•à¥‡à¤‚à¤¦à¥à¤°à¤¿à¤¤ à¤¹à¥ˆà¥¤",

        "benefits_en": [
            "Support for eligible household toilets.",
            "Improved sanitation facilities.",
            "Awareness about hygiene.",
            "Better waste management.",
            "Cleaner and healthier villages."
        ],
        "benefits_hi": [
            "à¤ªà¤¾à¤¤à¥à¤° à¤ªà¤°à¤¿à¤µà¤¾à¤°à¥‹à¤‚ à¤•à¥‡ à¤²à¤¿à¤ à¤¶à¥Œà¤šà¤¾à¤²à¤¯ à¤¨à¤¿à¤°à¥à¤®à¤¾à¤£ à¤®à¥‡à¤‚ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤",
            "à¤¸à¥à¤µà¤šà¥à¤›à¤¤à¤¾ à¤¸à¥à¤µà¤¿à¤§à¤¾à¤“à¤‚ à¤®à¥‡à¤‚ à¤¸à¥à¤§à¤¾à¤°à¥¤",
            "à¤¸à¥à¤µà¤¾à¤¸à¥à¤¥à¥à¤¯ à¤”à¤° à¤¸à¥à¤µà¤šà¥à¤›à¤¤à¤¾ à¤•à¥‡ à¤ªà¥à¤°à¤¤à¤¿ à¤œà¤¾à¤—à¤°à¥‚à¤•à¤¤à¤¾à¥¤",
            "à¤¬à¥‡à¤¹à¤¤à¤° à¤•à¤šà¤°à¤¾ à¤ªà¥à¤°à¤¬à¤‚à¤§à¤¨à¥¤",
            "à¤¸à¥à¤µà¤šà¥à¤› à¤”à¤° à¤¸à¥à¤µà¤¸à¥à¤¥ à¤—à¤¾à¤à¤µà¥¤"
        ],

        "eligibility_en": "Assistance is provided according to the applicable scheme guidelines and local eligibility verification.",
        "eligibility_hi": "à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾ à¤¯à¥‹à¤œà¤¨à¤¾ à¤•à¥‡ à¤²à¤¾à¤—à¥‚ à¤¦à¤¿à¤¶à¤¾-à¤¨à¤¿à¤°à¥à¤¦à¥‡à¤¶à¥‹à¤‚ à¤”à¤° à¤¸à¥à¤¥à¤¾à¤¨à¥€à¤¯ à¤ªà¤¾à¤¤à¥à¤°à¤¤à¤¾ à¤¸à¤¤à¥à¤¯à¤¾à¤ªà¤¨ à¤•à¥‡ à¤…à¤¨à¥à¤¸à¤¾à¤° à¤ªà¥à¤°à¤¦à¤¾à¤¨ à¤•à¥€ à¤œà¤¾à¤¤à¥€ à¤¹à¥ˆà¥¤",

        "documents_en": [
            "Aadhaar Card",
            "Address details",
            "Bank account details, if required",
            "Household information"
        ],
        "documents_hi": [
            "à¤†à¤§à¤¾à¤° à¤•à¤¾à¤°à¥à¤¡",
            "à¤ªà¤¤à¥‡ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤†à¤µà¤¶à¥à¤¯à¤•à¤¤à¤¾à¤¨à¥à¤¸à¤¾à¤° à¤¬à¥ˆà¤‚à¤• à¤–à¤¾à¤¤à¥‡ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤ªà¤°à¤¿à¤µà¤¾à¤° à¤•à¥€ à¤œà¤¾à¤¨à¤•à¤¾à¤°à¥€"
        ],

        "apply_en": "Contact your Gram Panchayat or Block Development Office for information about sanitation assistance.",
        "apply_hi": "à¤¸à¥à¤µà¤šà¥à¤›à¤¤à¤¾ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾ à¤•à¥€ à¤œà¤¾à¤¨à¤•à¤¾à¤°à¥€ à¤•à¥‡ à¤²à¤¿à¤ à¤…à¤ªà¤¨à¥€ à¤—à¥à¤°à¤¾à¤® à¤ªà¤‚à¤šà¤¾à¤¯à¤¤ à¤¯à¤¾ à¤ªà¥à¤°à¤–à¤‚à¤¡ à¤µà¤¿à¤•à¤¾à¤¸ à¤•à¤¾à¤°à¥à¤¯à¤¾à¤²à¤¯ à¤¸à¥‡ à¤¸à¤‚à¤ªà¤°à¥à¤• à¤•à¤°à¥‡à¤‚à¥¤",

        "website": "https://swachhbharatmission.ddws.gov.in/"
    },

    # 6. UJJWALA YOJANA
    "ujjwala": {
        "name": "Pradhan Mantri Ujjwala Yojana",
        "hindi": "à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤‰à¤œà¥à¤œà¥à¤µà¤²à¤¾ à¤¯à¥‹à¤œà¤¨à¤¾",
        "category": "Energy / à¤Šà¤°à¥à¤œà¤¾",
        "icon": "ðŸ”¥",

        "about_en": "PMUY aims to provide deposit-free LPG connections to eligible adult women from poor households.",
        "about_hi": "à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤‰à¤œà¥à¤œà¥à¤µà¤²à¤¾ à¤¯à¥‹à¤œà¤¨à¤¾ à¤•à¤¾ à¤‰à¤¦à¥à¤¦à¥‡à¤¶à¥à¤¯ à¤—à¤°à¥€à¤¬ à¤ªà¤°à¤¿à¤µà¤¾à¤°à¥‹à¤‚ à¤•à¥€ à¤ªà¤¾à¤¤à¥à¤° à¤µà¤¯à¤¸à¥à¤• à¤®à¤¹à¤¿à¤²à¤¾à¤“à¤‚ à¤•à¥‹ à¤œà¤®à¤¾ à¤°à¤¾à¤¶à¤¿ à¤•à¥‡ à¤¬à¤¿à¤¨à¤¾ LPG à¤•à¤¨à¥‡à¤•à¥à¤¶à¤¨ à¤‰à¤ªà¤²à¤¬à¥à¤§ à¤•à¤°à¤¾à¤¨à¤¾ à¤¹à¥ˆà¥¤",

        "benefits_en": [
            "LPG connection for eligible women.",
            "Reduced dependence on traditional cooking fuels.",
            "Cleaner cooking environment.",
            "Improved household health and convenience.",
            "Applicable assistance according to government rules."
        ],
        "benefits_hi": [
            "à¤ªà¤¾à¤¤à¥à¤° à¤®à¤¹à¤¿à¤²à¤¾à¤“à¤‚ à¤•à¥‹ LPG à¤•à¤¨à¥‡à¤•à¥à¤¶à¤¨à¥¤",
            "à¤ªà¤¾à¤°à¤‚à¤ªà¤°à¤¿à¤• à¤ˆà¤‚à¤§à¤¨ à¤ªà¤° à¤¨à¤¿à¤°à¥à¤­à¤°à¤¤à¤¾ à¤®à¥‡à¤‚ à¤•à¤®à¥€à¥¤",
            "à¤¸à¥à¤µà¤šà¥à¤› à¤–à¤¾à¤¨à¤¾ à¤ªà¤•à¤¾à¤¨à¥‡ à¤•à¤¾ à¤µà¤¾à¤¤à¤¾à¤µà¤°à¤£à¥¤",
            "à¤ªà¤°à¤¿à¤µà¤¾à¤° à¤•à¥‡ à¤¸à¥à¤µà¤¾à¤¸à¥à¤¥à¥à¤¯ à¤”à¤° à¤¸à¥à¤µà¤¿à¤§à¤¾ à¤®à¥‡à¤‚ à¤¸à¥à¤§à¤¾à¤°à¥¤",
            "à¤¸à¤°à¤•à¤¾à¤°à¥€ à¤¨à¤¿à¤¯à¤®à¥‹à¤‚ à¤•à¥‡ à¤…à¤¨à¥à¤¸à¤¾à¤° à¤²à¤¾à¤—à¥‚ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤"
        ],

        "eligibility_en": "Eligible adult women from poor households who meet the applicable PMUY criteria can apply.",
        "eligibility_hi": "à¤¯à¥‹à¤œà¤¨à¤¾ à¤•à¥‡ à¤²à¤¾à¤—à¥‚ à¤®à¤¾à¤¨à¤¦à¤‚à¤¡à¥‹à¤‚ à¤•à¥‹ à¤ªà¥‚à¤°à¤¾ à¤•à¤°à¤¨à¥‡ à¤µà¤¾à¤²à¥€ à¤—à¤°à¥€à¤¬ à¤ªà¤°à¤¿à¤µà¤¾à¤°à¥‹à¤‚ à¤•à¥€ à¤ªà¤¾à¤¤à¥à¤° à¤µà¤¯à¤¸à¥à¤• à¤®à¤¹à¤¿à¤²à¤¾à¤à¤ à¤†à¤µà¥‡à¤¦à¤¨ à¤•à¤° à¤¸à¤•à¤¤à¥€ à¤¹à¥ˆà¤‚à¥¤",

        "documents_en": [
            "Aadhaar Card",
            "Ration card or family composition document",
            "Bank account details",
            "Address proof",
            "Declaration of eligibility, where required"
        ],
        "documents_hi": [
            "à¤†à¤§à¤¾à¤° à¤•à¤¾à¤°à¥à¤¡",
            "à¤°à¤¾à¤¶à¤¨ à¤•à¤¾à¤°à¥à¤¡ à¤¯à¤¾ à¤ªà¤°à¤¿à¤µà¤¾à¤° à¤µà¤¿à¤µà¤°à¤£ à¤¦à¤¸à¥à¤¤à¤¾à¤µà¥‡à¤œ",
            "à¤¬à¥ˆà¤‚à¤• à¤–à¤¾à¤¤à¥‡ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤ªà¤¤à¥‡ à¤•à¤¾ à¤ªà¥à¤°à¤®à¤¾à¤£",
            "à¤†à¤µà¤¶à¥à¤¯à¤•à¤¤à¤¾à¤¨à¥à¤¸à¤¾à¤° à¤ªà¤¾à¤¤à¥à¤°à¤¤à¤¾ à¤˜à¥‹à¤·à¤£à¤¾"
        ],

        "apply_en": "Apply through an LPG distributor or the official PMUY portal.",
        "apply_hi": "LPG à¤µà¤¿à¤¤à¤°à¤• à¤¯à¤¾ à¤†à¤§à¤¿à¤•à¤¾à¤°à¤¿à¤• PMUY à¤ªà¥‹à¤°à¥à¤Ÿà¤² à¤•à¥‡ à¤®à¤¾à¤§à¥à¤¯à¤® à¤¸à¥‡ à¤†à¤µà¥‡à¤¦à¤¨ à¤•à¤°à¥‡à¤‚à¥¤",

        "website": "https://www.pmuy.gov.in/"
    },

    # 7. VB-G RAM G
    "vb-gramg": {
        "name": "VB-G RAM G Act, 2025",
        "hindi": "à¤µà¤¿à¤•à¤¸à¤¿à¤¤ à¤­à¤¾à¤°à¤¤ - à¤°à¥‹à¤œà¤—à¤¾à¤° à¤”à¤° à¤†à¤œà¥€à¤µà¤¿à¤•à¤¾ à¤®à¤¿à¤¶à¤¨ (à¤—à¥à¤°à¤¾à¤®à¥€à¤£)",
        "category": "Rural Employment / à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤°à¥‹à¤œà¤—à¤¾à¤°",
        "icon": "ðŸ‘·",

        "about_en": "The Viksit Bharat-Guarantee for Rozgar and Ajeevika Mission (Gramin) Act, 2025 establishes a rural employment framework focused on livelihood security and creation of useful rural assets. Implementation details and applicable provisions are governed by official government notifications.",
        "about_hi": "à¤µà¤¿à¤•à¤¸à¤¿à¤¤ à¤­à¤¾à¤°à¤¤ - à¤°à¥‹à¤œà¤—à¤¾à¤° à¤”à¤° à¤†à¤œà¥€à¤µà¤¿à¤•à¤¾ à¤®à¤¿à¤¶à¤¨ (à¤—à¥à¤°à¤¾à¤®à¥€à¤£) à¤…à¤§à¤¿à¤¨à¤¿à¤¯à¤®, 2025 à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤°à¥‹à¤œà¤—à¤¾à¤° à¤¸à¥à¤°à¤•à¥à¤·à¤¾ à¤”à¤° à¤‰à¤ªà¤¯à¥‹à¤—à¥€ à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤ªà¤°à¤¿à¤¸à¤‚à¤ªà¤¤à¥à¤¤à¤¿à¤¯à¥‹à¤‚ à¤•à¥‡ à¤¨à¤¿à¤°à¥à¤®à¤¾à¤£ à¤ªà¤° à¤•à¥‡à¤‚à¤¦à¥à¤°à¤¿à¤¤ à¤°à¥‹à¤œà¤—à¤¾à¤° à¤¢à¤¾à¤à¤šà¤¾ à¤¸à¥à¤¥à¤¾à¤ªà¤¿à¤¤ à¤•à¤°à¤¤à¤¾ à¤¹à¥ˆà¥¤ à¤‡à¤¸à¤•à¥‡ à¤²à¤¾à¤—à¥‚ à¤ªà¥à¤°à¤¾à¤µà¤§à¤¾à¤¨ à¤†à¤§à¤¿à¤•à¤¾à¤°à¤¿à¤• à¤¸à¤°à¤•à¤¾à¤°à¥€ à¤…à¤§à¤¿à¤¸à¥‚à¤šà¤¨à¤¾à¤“à¤‚ à¤•à¥‡ à¤…à¤¨à¥à¤¸à¤¾à¤° à¤¨à¤¿à¤°à¥à¤§à¤¾à¤°à¤¿à¤¤ à¤¹à¥‹à¤¤à¥‡ à¤¹à¥ˆà¤‚à¥¤",

        "benefits_en": [
            "Rural livelihood support under applicable provisions.",
            "Employment opportunities for eligible rural households.",
            "Creation of useful village assets.",
            "Support for rural infrastructure development.",
            "Focus on sustainable rural development."
        ],
        "benefits_hi": [
            "à¤²à¤¾à¤—à¥‚ à¤ªà¥à¤°à¤¾à¤µà¤§à¤¾à¤¨à¥‹à¤‚ à¤•à¥‡ à¤…à¤‚à¤¤à¤°à¥à¤—à¤¤ à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤†à¤œà¥€à¤µà¤¿à¤•à¤¾ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤",
            "à¤ªà¤¾à¤¤à¥à¤° à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤ªà¤°à¤¿à¤µà¤¾à¤°à¥‹à¤‚ à¤•à¥‡ à¤²à¤¿à¤ à¤°à¥‹à¤œà¤—à¤¾à¤° à¤•à¥‡ à¤…à¤µà¤¸à¤°à¥¤",
            "à¤‰à¤ªà¤¯à¥‹à¤—à¥€ à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤ªà¤°à¤¿à¤¸à¤‚à¤ªà¤¤à¥à¤¤à¤¿à¤¯à¥‹à¤‚ à¤•à¤¾ à¤¨à¤¿à¤°à¥à¤®à¤¾à¤£à¥¤",
            "à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤¬à¥à¤¨à¤¿à¤¯à¤¾à¤¦à¥€ à¤¢à¤¾à¤à¤šà¥‡ à¤•à¥‡ à¤µà¤¿à¤•à¤¾à¤¸ à¤®à¥‡à¤‚ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤",
            "à¤¸à¤¤à¤¤ à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤µà¤¿à¤•à¤¾à¤¸ à¤ªà¤° à¤§à¥à¤¯à¤¾à¤¨à¥¤"
        ],

        "eligibility_en": "Eligibility and employment provisions are governed by the Act, official notifications and applicable implementation guidelines.",
        "eligibility_hi": "à¤ªà¤¾à¤¤à¥à¤°à¤¤à¤¾ à¤”à¤° à¤°à¥‹à¤œà¤—à¤¾à¤° à¤¸à¤‚à¤¬à¤‚à¤§à¥€ à¤ªà¥à¤°à¤¾à¤µà¤§à¤¾à¤¨ à¤…à¤§à¤¿à¤¨à¤¿à¤¯à¤®, à¤†à¤§à¤¿à¤•à¤¾à¤°à¤¿à¤• à¤…à¤§à¤¿à¤¸à¥‚à¤šà¤¨à¤¾à¤“à¤‚ à¤”à¤° à¤²à¤¾à¤—à¥‚ à¤•à¤¾à¤°à¥à¤¯à¤¾à¤¨à¥à¤µà¤¯à¤¨ à¤¦à¤¿à¤¶à¤¾-à¤¨à¤¿à¤°à¥à¤¦à¥‡à¤¶à¥‹à¤‚ à¤•à¥‡ à¤…à¤¨à¥à¤¸à¤¾à¤° à¤¨à¤¿à¤°à¥à¤§à¤¾à¤°à¤¿à¤¤ à¤¹à¥‹à¤¤à¥‡ à¤¹à¥ˆà¤‚à¥¤",

        "documents_en": [
            "Job card or applicable registration details",
            "Aadhaar Card, where required",
            "Bank account details",
            "Residence details",
            "Other documents required by local authorities"
        ],
        "documents_hi": [
            "à¤œà¥‰à¤¬ à¤•à¤¾à¤°à¥à¤¡ à¤¯à¤¾ à¤²à¤¾à¤—à¥‚ à¤ªà¤‚à¤œà¥€à¤•à¤°à¤£ à¤µà¤¿à¤µà¤°à¤£",
            "à¤†à¤µà¤¶à¥à¤¯à¤•à¤¤à¤¾à¤¨à¥à¤¸à¤¾à¤° à¤†à¤§à¤¾à¤° à¤•à¤¾à¤°à¥à¤¡",
            "à¤¬à¥ˆà¤‚à¤• à¤–à¤¾à¤¤à¥‡ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤¨à¤¿à¤µà¤¾à¤¸ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤¸à¥à¤¥à¤¾à¤¨à¥€à¤¯ à¤…à¤§à¤¿à¤•à¤¾à¤°à¤¿à¤¯à¥‹à¤‚ à¤¦à¥à¤µà¤¾à¤°à¤¾ à¤®à¤¾à¤à¤—à¥‡ à¤—à¤ à¤…à¤¨à¥à¤¯ à¤¦à¤¸à¥à¤¤à¤¾à¤µà¥‡à¤œ"
        ],

        "apply_en": "Contact your Gram Panchayat or Block Development Office for current registration and implementation information.",
        "apply_hi": "à¤µà¤°à¥à¤¤à¤®à¤¾à¤¨ à¤ªà¤‚à¤œà¥€à¤•à¤°à¤£ à¤”à¤° à¤•à¤¾à¤°à¥à¤¯à¤¾à¤¨à¥à¤µà¤¯à¤¨ à¤•à¥€ à¤œà¤¾à¤¨à¤•à¤¾à¤°à¥€ à¤•à¥‡ à¤²à¤¿à¤ à¤…à¤ªà¤¨à¥€ à¤—à¥à¤°à¤¾à¤® à¤ªà¤‚à¤šà¤¾à¤¯à¤¤ à¤¯à¤¾ à¤ªà¥à¤°à¤–à¤‚à¤¡ à¤µà¤¿à¤•à¤¾à¤¸ à¤•à¤¾à¤°à¥à¤¯à¤¾à¤²à¤¯ à¤¸à¥‡ à¤¸à¤‚à¤ªà¤°à¥à¤• à¤•à¤°à¥‡à¤‚à¥¤",

        "website": "https://rural.gov.in/"
    },

    # 8. AYUSHMAN BHARAT
    "ayushman": {
        "name": "Ayushman Bharat - PM Jan Arogya Yojana",
        "hindi": "à¤†à¤¯à¥à¤·à¥à¤®à¤¾à¤¨ à¤­à¤¾à¤°à¤¤ - à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤œà¤¨ à¤†à¤°à¥‹à¤—à¥à¤¯ à¤¯à¥‹à¤œà¤¨à¤¾",
        "category": "Healthcare / à¤¸à¥à¤µà¤¾à¤¸à¥à¤¥à¥à¤¯",
        "icon": "ðŸ¥",

        "about_en": "AB-PMJAY provides health assurance to eligible families for specified hospitalization services at empanelled public and private hospitals.",
        "about_hi": "à¤†à¤¯à¥à¤·à¥à¤®à¤¾à¤¨ à¤­à¤¾à¤°à¤¤ à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤œà¤¨ à¤†à¤°à¥‹à¤—à¥à¤¯ à¤¯à¥‹à¤œà¤¨à¤¾ à¤ªà¤¾à¤¤à¥à¤° à¤ªà¤°à¤¿à¤µà¤¾à¤°à¥‹à¤‚ à¤•à¥‹ à¤¸à¥‚à¤šà¥€à¤¬à¤¦à¥à¤§ à¤¸à¤°à¤•à¤¾à¤°à¥€ à¤”à¤° à¤¨à¤¿à¤œà¥€ à¤…à¤¸à¥à¤ªà¤¤à¤¾à¤²à¥‹à¤‚ à¤®à¥‡à¤‚ à¤¨à¤¿à¤°à¥à¤§à¤¾à¤°à¤¿à¤¤ à¤…à¤¸à¥à¤ªà¤¤à¤¾à¤² à¤‰à¤ªà¤šà¤¾à¤° à¤•à¥‡ à¤²à¤¿à¤ à¤¸à¥à¤µà¤¾à¤¸à¥à¤¥à¥à¤¯ à¤¸à¥à¤°à¤•à¥à¤·à¤¾ à¤ªà¥à¤°à¤¦à¤¾à¤¨ à¤•à¤°à¤¤à¥€ à¤¹à¥ˆà¥¤",

        "benefits_en": [
            "Health cover of up to â‚¹5 lakh per eligible family per year under PM-JAY.",
            "Cashless treatment at empanelled hospitals.",
            "Coverage for eligible hospitalization services.",
            "Access to public and private empanelled hospitals.",
            "Portability of eligible benefits across India."
        ],
        "benefits_hi": [
            "PM-JAY à¤•à¥‡ à¤…à¤‚à¤¤à¤°à¥à¤—à¤¤ à¤ªà¤¾à¤¤à¥à¤° à¤ªà¤°à¤¿à¤µà¤¾à¤° à¤•à¥‹ à¤ªà¥à¤°à¤¤à¤¿à¤µà¤°à¥à¤· â‚¹5 à¤²à¤¾à¤– à¤¤à¤• à¤•à¤¾ à¤¸à¥à¤µà¤¾à¤¸à¥à¤¥à¥à¤¯ à¤•à¤µà¤°à¥¤",
            "à¤¸à¥‚à¤šà¥€à¤¬à¤¦à¥à¤§ à¤…à¤¸à¥à¤ªà¤¤à¤¾à¤²à¥‹à¤‚ à¤®à¥‡à¤‚ à¤•à¥ˆà¤¶à¤²à¥‡à¤¸ à¤‡à¤²à¤¾à¤œà¥¤",
            "à¤ªà¤¾à¤¤à¥à¤° à¤…à¤¸à¥à¤ªà¤¤à¤¾à¤² à¤‰à¤ªà¤šà¤¾à¤° à¤¸à¥‡à¤µà¤¾à¤“à¤‚ à¤•à¤¾ à¤•à¤µà¤°à¥‡à¤œà¥¤",
            "à¤¸à¤°à¤•à¤¾à¤°à¥€ à¤”à¤° à¤¨à¤¿à¤œà¥€ à¤¸à¥‚à¤šà¥€à¤¬à¤¦à¥à¤§ à¤…à¤¸à¥à¤ªà¤¤à¤¾à¤²à¥‹à¤‚ à¤¤à¤• à¤ªà¤¹à¥à¤à¤šà¥¤",
            "à¤ªà¥‚à¤°à¥‡ à¤­à¤¾à¤°à¤¤ à¤®à¥‡à¤‚ à¤ªà¤¾à¤¤à¥à¤° à¤²à¤¾à¤­à¥‹à¤‚ à¤•à¥€ à¤¸à¥à¤µà¤¿à¤§à¤¾à¥¤"
        ],

        "eligibility_en": "Eligibility is determined through the official beneficiary identification database and applicable government guidelines.",
        "eligibility_hi": "à¤ªà¤¾à¤¤à¥à¤°à¤¤à¤¾ à¤†à¤§à¤¿à¤•à¤¾à¤°à¤¿à¤• à¤²à¤¾à¤­à¤¾à¤°à¥à¤¥à¥€ à¤ªà¤¹à¤šà¤¾à¤¨ à¤¡à¥‡à¤Ÿà¤¾à¤¬à¥‡à¤¸ à¤”à¤° à¤¸à¤°à¤•à¤¾à¤°à¥€ à¤¦à¤¿à¤¶à¤¾-à¤¨à¤¿à¤°à¥à¤¦à¥‡à¤¶à¥‹à¤‚ à¤•à¥‡ à¤…à¤¨à¥à¤¸à¤¾à¤° à¤¨à¤¿à¤°à¥à¤§à¤¾à¤°à¤¿à¤¤ à¤¹à¥‹à¤¤à¥€ à¤¹à¥ˆà¥¤",

        "documents_en": [
            "Aadhaar Card or accepted identity proof",
            "Ration card or family details, where required",
            "Mobile number",
            "Beneficiary identification details"
        ],
        "documents_hi": [
            "à¤†à¤§à¤¾à¤° à¤•à¤¾à¤°à¥à¤¡ à¤¯à¤¾ à¤®à¤¾à¤¨à¥à¤¯ à¤ªà¤¹à¤šà¤¾à¤¨ à¤ªà¥à¤°à¤®à¤¾à¤£",
            "à¤†à¤µà¤¶à¥à¤¯à¤•à¤¤à¤¾à¤¨à¥à¤¸à¤¾à¤° à¤°à¤¾à¤¶à¤¨ à¤•à¤¾à¤°à¥à¤¡ à¤¯à¤¾ à¤ªà¤°à¤¿à¤µà¤¾à¤° à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤®à¥‹à¤¬à¤¾à¤‡à¤² à¤¨à¤‚à¤¬à¤°",
            "à¤²à¤¾à¤­à¤¾à¤°à¥à¤¥à¥€ à¤ªà¤¹à¤šà¤¾à¤¨ à¤µà¤¿à¤µà¤°à¤£"
        ],

        "apply_en": "Check eligibility on the official PM-JAY portal or visit an authorized Common Service Centre or Ayushman help desk.",
        "apply_hi": "à¤†à¤§à¤¿à¤•à¤¾à¤°à¤¿à¤• PM-JAY à¤ªà¥‹à¤°à¥à¤Ÿà¤² à¤ªà¤° à¤ªà¤¾à¤¤à¥à¤°à¤¤à¤¾ à¤œà¤¾à¤à¤šà¥‡à¤‚ à¤¯à¤¾ à¤…à¤§à¤¿à¤•à¥ƒà¤¤ à¤•à¥‰à¤®à¤¨ à¤¸à¤°à¥à¤µà¤¿à¤¸ à¤¸à¥‡à¤‚à¤Ÿà¤° à¤…à¤¥à¤µà¤¾ à¤†à¤¯à¥à¤·à¥à¤®à¤¾à¤¨ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾ à¤•à¥‡à¤‚à¤¦à¥à¤° à¤ªà¤° à¤œà¤¾à¤à¤à¥¤",

        "website": "https://pmjay.gov.in/"
    },

    # 9. PM FASAL BIMA
    "pmfby": {
        "name": "Pradhan Mantri Fasal Bima Yojana",
        "hindi": "à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤«à¤¸à¤² à¤¬à¥€à¤®à¤¾ à¤¯à¥‹à¤œà¤¨à¤¾",
        "category": "Agriculture / à¤•à¥ƒà¤·à¤¿",
        "icon": "ðŸŒ±",

        "about_en": "PMFBY provides crop insurance support to farmers against specified crop losses caused by notified natural risks and other covered events.",
        "about_hi": "à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤«à¤¸à¤² à¤¬à¥€à¤®à¤¾ à¤¯à¥‹à¤œà¤¨à¤¾ à¤…à¤§à¤¿à¤¸à¥‚à¤šà¤¿à¤¤ à¤ªà¥à¤°à¤¾à¤•à¥ƒà¤¤à¤¿à¤• à¤œà¥‹à¤–à¤¿à¤®à¥‹à¤‚ à¤”à¤° à¤…à¤¨à¥à¤¯ à¤¶à¤¾à¤®à¤¿à¤² à¤˜à¤Ÿà¤¨à¤¾à¤“à¤‚ à¤•à¥‡ à¤•à¤¾à¤°à¤£ à¤¹à¥‹à¤¨à¥‡ à¤µà¤¾à¤²à¥‡ à¤¨à¤¿à¤°à¥à¤§à¤¾à¤°à¤¿à¤¤ à¤«à¤¸à¤² à¤¨à¥à¤•à¤¸à¤¾à¤¨ à¤•à¥‡ à¤µà¤¿à¤°à¥à¤¦à¥à¤§ à¤•à¤¿à¤¸à¤¾à¤¨à¥‹à¤‚ à¤•à¥‹ à¤¬à¥€à¤®à¤¾ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾ à¤ªà¥à¤°à¤¦à¤¾à¤¨ à¤•à¤°à¤¤à¥€ à¤¹à¥ˆà¥¤",

        "benefits_en": [
            "Financial protection against covered crop losses.",
            "Insurance support for notified crops.",
            "Protection against specified natural risks.",
            "Support for eligible farmers.",
            "Online application and claim information."
        ],
        "benefits_hi": [
            "à¤¬à¥€à¤®à¤¿à¤¤ à¤«à¤¸à¤² à¤¨à¥à¤•à¤¸à¤¾à¤¨ à¤•à¥‡ à¤µà¤¿à¤°à¥à¤¦à¥à¤§ à¤†à¤°à¥à¤¥à¤¿à¤• à¤¸à¥à¤°à¤•à¥à¤·à¤¾à¥¤",
            "à¤…à¤§à¤¿à¤¸à¥‚à¤šà¤¿à¤¤ à¤«à¤¸à¤²à¥‹à¤‚ à¤•à¥‡ à¤²à¤¿à¤ à¤¬à¥€à¤®à¤¾ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤",
            "à¤¨à¤¿à¤°à¥à¤§à¤¾à¤°à¤¿à¤¤ à¤ªà¥à¤°à¤¾à¤•à¥ƒà¤¤à¤¿à¤• à¤œà¥‹à¤–à¤¿à¤®à¥‹à¤‚ à¤¸à¥‡ à¤¸à¥à¤°à¤•à¥à¤·à¤¾à¥¤",
            "à¤ªà¤¾à¤¤à¥à¤° à¤•à¤¿à¤¸à¤¾à¤¨à¥‹à¤‚ à¤•à¥‡ à¤²à¤¿à¤ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤",
            "à¤‘à¤¨à¤²à¤¾à¤‡à¤¨ à¤†à¤µà¥‡à¤¦à¤¨ à¤”à¤° à¤¦à¤¾à¤µà¤¾ à¤¸à¤‚à¤¬à¤‚à¤§à¥€ à¤œà¤¾à¤¨à¤•à¤¾à¤°à¥€à¥¤"
        ],

        "eligibility_en": "Farmers growing notified crops in notified areas may apply subject to applicable season and scheme guidelines.",
        "eligibility_hi": "à¤…à¤§à¤¿à¤¸à¥‚à¤šà¤¿à¤¤ à¤•à¥à¤·à¥‡à¤¤à¥à¤°à¥‹à¤‚ à¤®à¥‡à¤‚ à¤…à¤§à¤¿à¤¸à¥‚à¤šà¤¿à¤¤ à¤«à¤¸à¤² à¤‰à¤—à¤¾à¤¨à¥‡ à¤µà¤¾à¤²à¥‡ à¤•à¤¿à¤¸à¤¾à¤¨ à¤²à¤¾à¤—à¥‚ à¤®à¥Œà¤¸à¤® à¤”à¤° à¤¯à¥‹à¤œà¤¨à¤¾ à¤¦à¤¿à¤¶à¤¾-à¤¨à¤¿à¤°à¥à¤¦à¥‡à¤¶à¥‹à¤‚ à¤•à¥‡ à¤…à¤¨à¥à¤¸à¤¾à¤° à¤†à¤µà¥‡à¤¦à¤¨ à¤•à¤° à¤¸à¤•à¤¤à¥‡ à¤¹à¥ˆà¤‚à¥¤",

        "documents_en": [
            "Aadhaar Card",
            "Bank account details",
            "Land records or cultivation proof",
            "Sowing details",
            "Other required crop information"
        ],
        "documents_hi": [
            "à¤†à¤§à¤¾à¤° à¤•à¤¾à¤°à¥à¤¡",
            "à¤¬à¥ˆà¤‚à¤• à¤–à¤¾à¤¤à¥‡ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤­à¥‚à¤®à¤¿ à¤°à¤¿à¤•à¥‰à¤°à¥à¤¡ à¤¯à¤¾ à¤–à¥‡à¤¤à¥€ à¤•à¤¾ à¤ªà¥à¤°à¤®à¤¾à¤£",
            "à¤¬à¥à¤µà¤¾à¤ˆ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤«à¤¸à¤² à¤¸à¥‡ à¤¸à¤‚à¤¬à¤‚à¤§à¤¿à¤¤ à¤…à¤¨à¥à¤¯ à¤†à¤µà¤¶à¥à¤¯à¤• à¤œà¤¾à¤¨à¤•à¤¾à¤°à¥€"
        ],

        "apply_en": "Apply through the official PMFBY portal, authorized insurance company, bank or Common Service Centre during the applicable enrollment period.",
        "apply_hi": "à¤²à¤¾à¤—à¥‚ à¤ªà¤‚à¤œà¥€à¤•à¤°à¤£ à¤…à¤µà¤§à¤¿ à¤•à¥‡ à¤¦à¥Œà¤°à¤¾à¤¨ à¤†à¤§à¤¿à¤•à¤¾à¤°à¤¿à¤• PMFBY à¤ªà¥‹à¤°à¥à¤Ÿà¤², à¤…à¤§à¤¿à¤•à¥ƒà¤¤ à¤¬à¥€à¤®à¤¾ à¤•à¤‚à¤ªà¤¨à¥€, à¤¬à¥ˆà¤‚à¤• à¤¯à¤¾ à¤•à¥‰à¤®à¤¨ à¤¸à¤°à¥à¤µà¤¿à¤¸ à¤¸à¥‡à¤‚à¤Ÿà¤° à¤•à¥‡ à¤®à¤¾à¤§à¥à¤¯à¤® à¤¸à¥‡ à¤†à¤µà¥‡à¤¦à¤¨ à¤•à¤°à¥‡à¤‚à¥¤",

        "website": "https://pmfby.gov.in/"
    },

    # 10. PM KRISHI SINCHAYEE
    "pmksy": {
        "name": "Pradhan Mantri Krishi Sinchayee Yojana",
        "hindi": "à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤•à¥ƒà¤·à¤¿ à¤¸à¤¿à¤‚à¤šà¤¾à¤ˆ à¤¯à¥‹à¤œà¤¨à¤¾",
        "category": "Irrigation / à¤¸à¤¿à¤‚à¤šà¤¾à¤ˆ",
        "icon": "ðŸšœ",

        "about_en": "PMKSY aims to improve irrigation access, promote water-use efficiency and support better water management in agriculture.",
        "about_hi": "à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤•à¥ƒà¤·à¤¿ à¤¸à¤¿à¤‚à¤šà¤¾à¤ˆ à¤¯à¥‹à¤œà¤¨à¤¾ à¤•à¤¾ à¤‰à¤¦à¥à¤¦à¥‡à¤¶à¥à¤¯ à¤¸à¤¿à¤‚à¤šà¤¾à¤ˆ à¤•à¥€ à¤ªà¤¹à¥à¤à¤š à¤¬à¤¢à¤¼à¤¾à¤¨à¤¾, à¤œà¤² à¤‰à¤ªà¤¯à¥‹à¤— à¤¦à¤•à¥à¤·à¤¤à¤¾ à¤•à¥‹ à¤ªà¥à¤°à¥‹à¤¤à¥à¤¸à¤¾à¤¹à¤¿à¤¤ à¤•à¤°à¤¨à¤¾ à¤”à¤° à¤•à¥ƒà¤·à¤¿ à¤®à¥‡à¤‚ à¤¬à¥‡à¤¹à¤¤à¤° à¤œà¤² à¤ªà¥à¤°à¤¬à¤‚à¤§à¤¨ à¤•à¥‹ à¤¬à¤¢à¤¼à¤¾à¤µà¤¾ à¤¦à¥‡à¤¨à¤¾ à¤¹à¥ˆà¥¤",

        "benefits_en": [
            "Improved irrigation facilities.",
            "Promotion of water-saving irrigation methods.",
            "Support for micro-irrigation.",
            "Better water-use efficiency.",
            "Improved agricultural productivity."
        ],
        "benefits_hi": [
            "à¤¸à¤¿à¤‚à¤šà¤¾à¤ˆ à¤¸à¥à¤µà¤¿à¤§à¤¾à¤“à¤‚ à¤®à¥‡à¤‚ à¤¸à¥à¤§à¤¾à¤°à¥¤",
            "à¤œà¤² à¤¬à¤šà¤¾à¤¨à¥‡ à¤µà¤¾à¤²à¥€ à¤¸à¤¿à¤‚à¤šà¤¾à¤ˆ à¤µà¤¿à¤§à¤¿à¤¯à¥‹à¤‚ à¤•à¥‹ à¤¬à¤¢à¤¼à¤¾à¤µà¤¾à¥¤",
            "à¤¸à¥‚à¤•à¥à¤·à¥à¤® à¤¸à¤¿à¤‚à¤šà¤¾à¤ˆ à¤•à¥‡ à¤²à¤¿à¤ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤",
            "à¤œà¤² à¤‰à¤ªà¤¯à¥‹à¤— à¤¦à¤•à¥à¤·à¤¤à¤¾ à¤®à¥‡à¤‚ à¤¸à¥à¤§à¤¾à¤°à¥¤",
            "à¤•à¥ƒà¤·à¤¿ à¤‰à¤¤à¥à¤ªà¤¾à¤¦à¤•à¤¤à¤¾ à¤®à¥‡à¤‚ à¤µà¥ƒà¤¦à¥à¤§à¤¿à¥¤"
        ],

        "eligibility_en": "Farmers and other eligible beneficiaries can receive support under applicable components and state-level guidelines.",
        "eligibility_hi": "à¤•à¤¿à¤¸à¤¾à¤¨ à¤”à¤° à¤…à¤¨à¥à¤¯ à¤ªà¤¾à¤¤à¥à¤° à¤²à¤¾à¤­à¤¾à¤°à¥à¤¥à¥€ à¤²à¤¾à¤—à¥‚ à¤˜à¤Ÿà¤•à¥‹à¤‚ à¤¤à¤¥à¤¾ à¤°à¤¾à¤œà¥à¤¯ à¤¸à¥à¤¤à¤°à¥€à¤¯ à¤¦à¤¿à¤¶à¤¾-à¤¨à¤¿à¤°à¥à¤¦à¥‡à¤¶à¥‹à¤‚ à¤•à¥‡ à¤…à¤¨à¥à¤¸à¤¾à¤° à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾ à¤ªà¥à¤°à¤¾à¤ªà¥à¤¤ à¤•à¤° à¤¸à¤•à¤¤à¥‡ à¤¹à¥ˆà¤‚à¥¤",

        "documents_en": [
            "Aadhaar Card",
            "Land records",
            "Bank account details",
            "Farmer registration details",
            "Other documents required by the department"
        ],
        "documents_hi": [
            "à¤†à¤§à¤¾à¤° à¤•à¤¾à¤°à¥à¤¡",
            "à¤­à¥‚à¤®à¤¿ à¤°à¤¿à¤•à¥‰à¤°à¥à¤¡",
            "à¤¬à¥ˆà¤‚à¤• à¤–à¤¾à¤¤à¥‡ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤•à¤¿à¤¸à¤¾à¤¨ à¤ªà¤‚à¤œà¥€à¤•à¤°à¤£ à¤µà¤¿à¤µà¤°à¤£",
            "à¤µà¤¿à¤­à¤¾à¤— à¤¦à¥à¤µà¤¾à¤°à¤¾ à¤®à¤¾à¤à¤—à¥‡ à¤—à¤ à¤…à¤¨à¥à¤¯ à¤¦à¤¸à¥à¤¤à¤¾à¤µà¥‡à¤œ"
        ],

        "apply_en": "Contact the agriculture or irrigation department or check the official PMKSY portal for available components.",
        "apply_hi": "à¤‰à¤ªà¤²à¤¬à¥à¤§ à¤˜à¤Ÿà¤•à¥‹à¤‚ à¤•à¥€ à¤œà¤¾à¤¨à¤•à¤¾à¤°à¥€ à¤•à¥‡ à¤²à¤¿à¤ à¤•à¥ƒà¤·à¤¿ à¤¯à¤¾ à¤¸à¤¿à¤‚à¤šà¤¾à¤ˆ à¤µà¤¿à¤­à¤¾à¤— à¤¸à¥‡ à¤¸à¤‚à¤ªà¤°à¥à¤• à¤•à¤°à¥‡à¤‚ à¤…à¤¥à¤µà¤¾ à¤†à¤§à¤¿à¤•à¤¾à¤°à¤¿à¤• PMKSY à¤ªà¥‹à¤°à¥à¤Ÿà¤² à¤¦à¥‡à¤–à¥‡à¤‚à¥¤",

        "website": "https://pmksy.gov.in/"
    },

    # 11. LAKHPATI DIDI
    "lakhpati-didi": {
        "name": "Lakhpati Didi Initiative",
        "hindi": "à¤²à¤–à¤ªà¤¤à¤¿ à¤¦à¥€à¤¦à¥€ à¤ªà¤¹à¤²",
        "category": "Women Empowerment / à¤®à¤¹à¤¿à¤²à¤¾ à¤¸à¤¶à¤•à¥à¤¤à¤¿à¤•à¤°à¤£",
        "icon": "ðŸ‘©â€ðŸŒ¾",

        "about_en": "The Lakhpati Didi initiative supports women associated with Self Help Groups in developing sustainable livelihood activities and increasing their annual household income.",
        "about_hi": "à¤²à¤–à¤ªà¤¤à¤¿ à¤¦à¥€à¤¦à¥€ à¤ªà¤¹à¤² à¤¸à¥à¤µà¤¯à¤‚ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾ à¤¸à¤®à¥‚à¤¹à¥‹à¤‚ à¤¸à¥‡ à¤œà¥à¤¡à¤¼à¥€ à¤®à¤¹à¤¿à¤²à¤¾à¤“à¤‚ à¤•à¥‹ à¤Ÿà¤¿à¤•à¤¾à¤Š à¤†à¤œà¥€à¤µà¤¿à¤•à¤¾ à¤—à¤¤à¤¿à¤µà¤¿à¤§à¤¿à¤¯à¤¾à¤ à¤µà¤¿à¤•à¤¸à¤¿à¤¤ à¤•à¤°à¤¨à¥‡ à¤”à¤° à¤‰à¤¨à¤•à¥€ à¤µà¤¾à¤°à¥à¤·à¤¿à¤• à¤˜à¤°à¥‡à¤²à¥‚ à¤†à¤¯ à¤¬à¤¢à¤¼à¤¾à¤¨à¥‡ à¤®à¥‡à¤‚ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾ à¤•à¤°à¤¤à¥€ à¤¹à¥ˆà¥¤",

        "benefits_en": [
            "Livelihood development support.",
            "Skill development and training.",
            "Support for women-led enterprises.",
            "Financial literacy and business guidance.",
            "Improved income opportunities."
        ],
        "benefits_hi": [
            "à¤†à¤œà¥€à¤µà¤¿à¤•à¤¾ à¤µà¤¿à¤•à¤¾à¤¸ à¤®à¥‡à¤‚ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤",
            "à¤•à¥Œà¤¶à¤² à¤µà¤¿à¤•à¤¾à¤¸ à¤”à¤° à¤ªà¥à¤°à¤¶à¤¿à¤•à¥à¤·à¤£à¥¤",
            "à¤®à¤¹à¤¿à¤²à¤¾ à¤¸à¤‚à¤šà¤¾à¤²à¤¿à¤¤ à¤‰à¤¦à¥à¤¯à¤®à¥‹à¤‚ à¤•à¥‹ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤",
            "à¤µà¤¿à¤¤à¥à¤¤à¥€à¤¯ à¤¸à¤¾à¤•à¥à¤·à¤°à¤¤à¤¾ à¤”à¤° à¤µà¥à¤¯à¤µà¤¸à¤¾à¤¯ à¤®à¤¾à¤°à¥à¤—à¤¦à¤°à¥à¤¶à¤¨à¥¤",
            "à¤†à¤¯ à¤•à¥‡ à¤¬à¥‡à¤¹à¤¤à¤° à¤…à¤µà¤¸à¤°à¥¤"
        ],

        "eligibility_en": "Women associated with eligible Self Help Groups can participate according to the initiative's guidelines and local implementation arrangements.",
        "eligibility_hi": "à¤ªà¤¾à¤¤à¥à¤° à¤¸à¥à¤µà¤¯à¤‚ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾ à¤¸à¤®à¥‚à¤¹à¥‹à¤‚ à¤¸à¥‡ à¤œà¥à¤¡à¤¼à¥€ à¤®à¤¹à¤¿à¤²à¤¾à¤à¤ à¤ªà¤¹à¤² à¤•à¥‡ à¤¦à¤¿à¤¶à¤¾-à¤¨à¤¿à¤°à¥à¤¦à¥‡à¤¶à¥‹à¤‚ à¤”à¤° à¤¸à¥à¤¥à¤¾à¤¨à¥€à¤¯ à¤•à¤¾à¤°à¥à¤¯à¤¾à¤¨à¥à¤µà¤¯à¤¨ à¤µà¥à¤¯à¤µà¤¸à¥à¤¥à¤¾ à¤•à¥‡ à¤…à¤¨à¥à¤¸à¤¾à¤° à¤­à¤¾à¤— à¤²à¥‡ à¤¸à¤•à¤¤à¥€ à¤¹à¥ˆà¤‚à¥¤",

        "documents_en": [
            "Aadhaar Card",
            "Self Help Group membership details",
            "Bank account details",
            "Mobile number",
            "Other required group records"
        ],
        "documents_hi": [
            "à¤†à¤§à¤¾à¤° à¤•à¤¾à¤°à¥à¤¡",
            "à¤¸à¥à¤µà¤¯à¤‚ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾ à¤¸à¤®à¥‚à¤¹ à¤•à¥€ à¤¸à¤¦à¤¸à¥à¤¯à¤¤à¤¾ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤¬à¥ˆà¤‚à¤• à¤–à¤¾à¤¤à¥‡ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤®à¥‹à¤¬à¤¾à¤‡à¤² à¤¨à¤‚à¤¬à¤°",
            "à¤¸à¤®à¥‚à¤¹ à¤¸à¥‡ à¤¸à¤‚à¤¬à¤‚à¤§à¤¿à¤¤ à¤…à¤¨à¥à¤¯ à¤†à¤µà¤¶à¥à¤¯à¤• à¤°à¤¿à¤•à¥‰à¤°à¥à¤¡"
        ],

        "apply_en": "Contact your local Self Help Group, Village Organization or Block Mission Management Unit.",
        "apply_hi": "à¤…à¤ªà¤¨à¥‡ à¤¸à¥à¤¥à¤¾à¤¨à¥€à¤¯ à¤¸à¥à¤µà¤¯à¤‚ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾ à¤¸à¤®à¥‚à¤¹, à¤—à¥à¤°à¤¾à¤® à¤¸à¤‚à¤—à¤ à¤¨ à¤¯à¤¾ à¤ªà¥à¤°à¤–à¤‚à¤¡ à¤®à¤¿à¤¶à¤¨ à¤ªà¥à¤°à¤¬à¤‚à¤§à¤¨ à¤‡à¤•à¤¾à¤ˆ à¤¸à¥‡ à¤¸à¤‚à¤ªà¤°à¥à¤• à¤•à¤°à¥‡à¤‚à¥¤",

        "website": "https://nrlm.gov.in/"
    },

    # 12. PM SURYA GHAR
    "surya-ghar": {
        "name": "PM Surya Ghar: Muft Bijli Yojana",
        "hindi": "à¤ªà¥€à¤à¤® à¤¸à¥‚à¤°à¥à¤¯ à¤˜à¤°: à¤®à¥à¤«à¥à¤¤ à¤¬à¤¿à¤œà¤²à¥€ à¤¯à¥‹à¤œà¤¨à¤¾",
        "category": "Renewable Energy / à¤¨à¤µà¥€à¤•à¤°à¤£à¥€à¤¯ à¤Šà¤°à¥à¤œà¤¾",
        "icon": "â˜€ï¸",

        "about_en": "PM Surya Ghar aims to promote rooftop solar installations in residential households and encourage clean energy generation.",
        "about_hi": "à¤ªà¥€à¤à¤® à¤¸à¥‚à¤°à¥à¤¯ à¤˜à¤° à¤¯à¥‹à¤œà¤¨à¤¾ à¤•à¤¾ à¤‰à¤¦à¥à¤¦à¥‡à¤¶à¥à¤¯ à¤†à¤µà¤¾à¤¸à¥€à¤¯ à¤˜à¤°à¥‹à¤‚ à¤®à¥‡à¤‚ à¤°à¥‚à¤«à¤Ÿà¥‰à¤ª à¤¸à¥‹à¤²à¤° à¤²à¤—à¤¾à¤¨à¥‡ à¤•à¥‹ à¤¬à¤¢à¤¼à¤¾à¤µà¤¾ à¤¦à¥‡à¤¨à¤¾ à¤”à¤° à¤¸à¥à¤µà¤šà¥à¤› à¤Šà¤°à¥à¤œà¤¾ à¤‰à¤¤à¥à¤ªà¤¾à¤¦à¤¨ à¤•à¥‹ à¤ªà¥à¤°à¥‹à¤¤à¥à¤¸à¤¾à¤¹à¤¿à¤¤ à¤•à¤°à¤¨à¤¾ à¤¹à¥ˆà¥¤",

        "benefits_en": [
            "Central financial assistance for eligible rooftop solar systems.",
            "Reduced household electricity bills.",
            "Promotion of renewable energy.",
            "Encouragement of clean electricity generation.",
            "Online application and vendor selection facility."
        ],
        "benefits_hi": [
            "à¤ªà¤¾à¤¤à¥à¤° à¤°à¥‚à¤«à¤Ÿà¥‰à¤ª à¤¸à¥‹à¤²à¤° à¤¸à¤¿à¤¸à¥à¤Ÿà¤® à¤•à¥‡ à¤²à¤¿à¤ à¤•à¥‡à¤‚à¤¦à¥à¤°à¥€à¤¯ à¤µà¤¿à¤¤à¥à¤¤à¥€à¤¯ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤",
            "à¤˜à¤°à¥‡à¤²à¥‚ à¤¬à¤¿à¤œà¤²à¥€ à¤¬à¤¿à¤² à¤®à¥‡à¤‚ à¤•à¤®à¥€à¥¤",
            "à¤¨à¤µà¥€à¤•à¤°à¤£à¥€à¤¯ à¤Šà¤°à¥à¤œà¤¾ à¤•à¥‹ à¤¬à¤¢à¤¼à¤¾à¤µà¤¾à¥¤",
            "à¤¸à¥à¤µà¤šà¥à¤› à¤¬à¤¿à¤œà¤²à¥€ à¤‰à¤¤à¥à¤ªà¤¾à¤¦à¤¨ à¤•à¥‹ à¤ªà¥à¤°à¥‹à¤¤à¥à¤¸à¤¾à¤¹à¤¨à¥¤",
            "à¤‘à¤¨à¤²à¤¾à¤‡à¤¨ à¤†à¤µà¥‡à¤¦à¤¨ à¤”à¤° à¤µà¤¿à¤•à¥à¤°à¥‡à¤¤à¤¾ à¤šà¤¯à¤¨ à¤•à¥€ à¤¸à¥à¤µà¤¿à¤§à¤¾à¥¤"
        ],

        "eligibility_en": "Residential electricity consumers can apply subject to scheme conditions, technical requirements and applicable guidelines.",
        "eligibility_hi": "à¤†à¤µà¤¾à¤¸à¥€à¤¯ à¤¬à¤¿à¤œà¤²à¥€ à¤‰à¤ªà¤­à¥‹à¤•à¥à¤¤à¤¾ à¤¯à¥‹à¤œà¤¨à¤¾ à¤•à¥€ à¤¶à¤°à¥à¤¤à¥‹à¤‚, à¤¤à¤•à¤¨à¥€à¤•à¥€ à¤†à¤µà¤¶à¥à¤¯à¤•à¤¤à¤¾à¤“à¤‚ à¤”à¤° à¤²à¤¾à¤—à¥‚ à¤¦à¤¿à¤¶à¤¾-à¤¨à¤¿à¤°à¥à¤¦à¥‡à¤¶à¥‹à¤‚ à¤•à¥‡ à¤…à¤§à¥€à¤¨ à¤†à¤µà¥‡à¤¦à¤¨ à¤•à¤° à¤¸à¤•à¤¤à¥‡ à¤¹à¥ˆà¤‚à¥¤",

        "documents_en": [
            "Electricity consumer number",
            "Aadhaar Card",
            "Mobile number",
            "Bank account details",
            "Other details required on the portal"
        ],
        "documents_hi": [
            "à¤¬à¤¿à¤œà¤²à¥€ à¤‰à¤ªà¤­à¥‹à¤•à¥à¤¤à¤¾ à¤¸à¤‚à¤–à¥à¤¯à¤¾",
            "à¤†à¤§à¤¾à¤° à¤•à¤¾à¤°à¥à¤¡",
            "à¤®à¥‹à¤¬à¤¾à¤‡à¤² à¤¨à¤‚à¤¬à¤°",
            "à¤¬à¥ˆà¤‚à¤• à¤–à¤¾à¤¤à¥‡ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤ªà¥‹à¤°à¥à¤Ÿà¤² à¤ªà¤° à¤®à¤¾à¤à¤—à¥€ à¤—à¤ˆ à¤…à¤¨à¥à¤¯ à¤œà¤¾à¤¨à¤•à¤¾à¤°à¥€"
        ],

        "apply_en": "Register through the official PM Surya Ghar portal and follow the rooftop solar application process.",
        "apply_hi": "à¤†à¤§à¤¿à¤•à¤¾à¤°à¤¿à¤• à¤ªà¥€à¤à¤® à¤¸à¥‚à¤°à¥à¤¯ à¤˜à¤° à¤ªà¥‹à¤°à¥à¤Ÿà¤² à¤ªà¤° à¤ªà¤‚à¤œà¥€à¤•à¤°à¤£ à¤•à¤°à¥‡à¤‚ à¤”à¤° à¤°à¥‚à¤«à¤Ÿà¥‰à¤ª à¤¸à¥‹à¤²à¤° à¤†à¤µà¥‡à¤¦à¤¨ à¤ªà¥à¤°à¤•à¥à¤°à¤¿à¤¯à¤¾ à¤ªà¥‚à¤°à¥€ à¤•à¤°à¥‡à¤‚à¥¤",

        "website": "https://pmsuryaghar.gov.in/"
    },

    # 13. JAN DHAN
    "jan-dhan": {
        "name": "Pradhan Mantri Jan Dhan Yojana",
        "hindi": "à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤œà¤¨ à¤§à¤¨ à¤¯à¥‹à¤œà¤¨à¤¾",
        "category": "Financial Inclusion / à¤µà¤¿à¤¤à¥à¤¤à¥€à¤¯ à¤¸à¤®à¤¾à¤µà¥‡à¤¶à¤¨",
        "icon": "ðŸ¦",

        "about_en": "PMJDY is a financial inclusion programme that aims to provide access to basic banking services to individuals, especially those who are financially underserved.",
        "about_hi": "à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤œà¤¨ à¤§à¤¨ à¤¯à¥‹à¤œà¤¨à¤¾ à¤à¤• à¤µà¤¿à¤¤à¥à¤¤à¥€à¤¯ à¤¸à¤®à¤¾à¤µà¥‡à¤¶à¤¨ à¤•à¤¾à¤°à¥à¤¯à¤•à¥à¤°à¤® à¤¹à¥ˆ à¤œà¤¿à¤¸à¤•à¤¾ à¤‰à¤¦à¥à¤¦à¥‡à¤¶à¥à¤¯ à¤µà¤¿à¤¶à¥‡à¤· à¤°à¥‚à¤ª à¤¸à¥‡ à¤µà¤¿à¤¤à¥à¤¤à¥€à¤¯ à¤¸à¥‡à¤µà¤¾à¤“à¤‚ à¤¸à¥‡ à¤µà¤‚à¤šà¤¿à¤¤ à¤²à¥‹à¤—à¥‹à¤‚ à¤•à¥‹ à¤¬à¥à¤¨à¤¿à¤¯à¤¾à¤¦à¥€ à¤¬à¥ˆà¤‚à¤•à¤¿à¤‚à¤— à¤¸à¥à¤µà¤¿à¤§à¤¾à¤à¤ à¤‰à¤ªà¤²à¤¬à¥à¤§ à¤•à¤°à¤¾à¤¨à¤¾ à¤¹à¥ˆà¥¤",

        "benefits_en": [
            "Access to basic savings bank accounts.",
            "No minimum balance requirement for eligible basic accounts.",
            "Access to eligible banking services.",
            "Direct Benefit Transfer facility.",
            "Access to applicable insurance and overdraft benefits subject to conditions."
        ],
        "benefits_hi": [
            "à¤¬à¥à¤¨à¤¿à¤¯à¤¾à¤¦à¥€ à¤¬à¤šà¤¤ à¤¬à¥ˆà¤‚à¤• à¤–à¤¾à¤¤à¥‡ à¤•à¥€ à¤¸à¥à¤µà¤¿à¤§à¤¾à¥¤",
            "à¤ªà¤¾à¤¤à¥à¤° à¤®à¥‚à¤² à¤–à¤¾à¤¤à¥‹à¤‚ à¤®à¥‡à¤‚ à¤¨à¥à¤¯à¥‚à¤¨à¤¤à¤® à¤¶à¥‡à¤· à¤°à¤¾à¤¶à¤¿ à¤•à¥€ à¤…à¤¨à¤¿à¤µà¤¾à¤°à¥à¤¯à¤¤à¤¾ à¤¨à¤¹à¥€à¤‚à¥¤",
            "à¤ªà¤¾à¤¤à¥à¤° à¤¬à¥ˆà¤‚à¤•à¤¿à¤‚à¤— à¤¸à¥‡à¤µà¤¾à¤“à¤‚ à¤¤à¤• à¤ªà¤¹à¥à¤à¤šà¥¤",
            "à¤ªà¥à¤°à¤¤à¥à¤¯à¤•à¥à¤· à¤²à¤¾à¤­ à¤¹à¤¸à¥à¤¤à¤¾à¤‚à¤¤à¤°à¤£ à¤•à¥€ à¤¸à¥à¤µà¤¿à¤§à¤¾à¥¤",
            "à¤¶à¤°à¥à¤¤à¥‹à¤‚ à¤•à¥‡ à¤…à¤§à¥€à¤¨ à¤²à¤¾à¤—à¥‚ à¤¬à¥€à¤®à¤¾ à¤”à¤° à¤“à¤µà¤°à¤¡à¥à¤°à¤¾à¤«à¥à¤Ÿ à¤²à¤¾à¤­à¥¤"
        ],

        "eligibility_en": "Individuals without a bank account can approach a participating bank and open an eligible account according to KYC rules.",
        "eligibility_hi": "à¤¬à¥ˆà¤‚à¤• à¤–à¤¾à¤¤à¤¾ à¤¨ à¤°à¤–à¤¨à¥‡ à¤µà¤¾à¤²à¥‡ à¤µà¥à¤¯à¤•à¥à¤¤à¤¿ KYC à¤¨à¤¿à¤¯à¤®à¥‹à¤‚ à¤•à¥‡ à¤…à¤¨à¥à¤¸à¤¾à¤° à¤­à¤¾à¤— à¤²à¥‡à¤¨à¥‡ à¤µà¤¾à¤²à¥‡ à¤¬à¥ˆà¤‚à¤• à¤®à¥‡à¤‚ à¤ªà¤¾à¤¤à¥à¤° à¤–à¤¾à¤¤à¤¾ à¤–à¥‹à¤² à¤¸à¤•à¤¤à¥‡ à¤¹à¥ˆà¤‚à¥¤",

        "documents_en": [
            "Aadhaar Card or accepted identity document",
            "Address details",
            "Photograph, if required",
            "Other KYC documents requested by the bank"
        ],
        "documents_hi": [
            "à¤†à¤§à¤¾à¤° à¤•à¤¾à¤°à¥à¤¡ à¤¯à¤¾ à¤®à¤¾à¤¨à¥à¤¯ à¤ªà¤¹à¤šà¤¾à¤¨ à¤¦à¤¸à¥à¤¤à¤¾à¤µà¥‡à¤œ",
            "à¤ªà¤¤à¥‡ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤†à¤µà¤¶à¥à¤¯à¤•à¤¤à¤¾à¤¨à¥à¤¸à¤¾à¤° à¤«à¥‹à¤Ÿà¥‹",
            "à¤¬à¥ˆà¤‚à¤• à¤¦à¥à¤µà¤¾à¤°à¤¾ à¤®à¤¾à¤à¤—à¥‡ à¤—à¤ à¤…à¤¨à¥à¤¯ KYC à¤¦à¤¸à¥à¤¤à¤¾à¤µà¥‡à¤œ"
        ],

        "apply_en": "Visit a participating bank branch or authorized banking correspondent to open a Jan Dhan account.",
        "apply_hi": "à¤œà¤¨ à¤§à¤¨ à¤–à¤¾à¤¤à¤¾ à¤–à¥‹à¤²à¤¨à¥‡ à¤•à¥‡ à¤²à¤¿à¤ à¤­à¤¾à¤— à¤²à¥‡à¤¨à¥‡ à¤µà¤¾à¤²à¥€ à¤¬à¥ˆà¤‚à¤• à¤¶à¤¾à¤–à¤¾ à¤¯à¤¾ à¤…à¤§à¤¿à¤•à¥ƒà¤¤ à¤¬à¥ˆà¤‚à¤•à¤¿à¤‚à¤— à¤ªà¥à¤°à¤¤à¤¿à¤¨à¤¿à¤§à¤¿ à¤¸à¥‡ à¤¸à¤‚à¤ªà¤°à¥à¤• à¤•à¤°à¥‡à¤‚à¥¤",

        "website": "https://pmjdy.gov.in/"
    },

    # 14. PM VISHWAKARMA
    "vishwakarma": {
        "name": "PM Vishwakarma Yojana",
        "hindi": "à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤µà¤¿à¤¶à¥à¤µà¤•à¤°à¥à¤®à¤¾ à¤¯à¥‹à¤œà¤¨à¤¾",
        "category": "Skill Development / à¤•à¥Œà¤¶à¤² à¤µà¤¿à¤•à¤¾à¤¸",
        "icon": "ðŸ› ï¸",

        "about_en": "PM Vishwakarma supports traditional artisans and craftspeople through skill training, toolkit incentives, credit support and other scheme benefits.",
        "about_hi": "à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤µà¤¿à¤¶à¥à¤µà¤•à¤°à¥à¤®à¤¾ à¤¯à¥‹à¤œà¤¨à¤¾ à¤ªà¤¾à¤°à¤‚à¤ªà¤°à¤¿à¤• à¤•à¤¾à¤°à¥€à¤—à¤°à¥‹à¤‚ à¤”à¤° à¤¶à¤¿à¤²à¥à¤ªà¤•à¤¾à¤°à¥‹à¤‚ à¤•à¥‹ à¤•à¥Œà¤¶à¤² à¤ªà¥à¤°à¤¶à¤¿à¤•à¥à¤·à¤£, à¤Ÿà¥‚à¤²à¤•à¤¿à¤Ÿ à¤ªà¥à¤°à¥‹à¤¤à¥à¤¸à¤¾à¤¹à¤¨, à¤‹à¤£ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾ à¤”à¤° à¤…à¤¨à¥à¤¯ à¤¯à¥‹à¤œà¤¨à¤¾ à¤²à¤¾à¤­ à¤ªà¥à¤°à¤¦à¤¾à¤¨ à¤•à¤°à¤¤à¥€ à¤¹à¥ˆà¥¤",

        "benefits_en": [
            "Skill training and assessment.",
            "Toolkit incentive subject to scheme rules.",
            "Credit support at concessional terms.",
            "Digital transaction incentives, where applicable.",
            "Marketing and market linkage support."
        ],
        "benefits_hi": [
            "à¤•à¥Œà¤¶à¤² à¤ªà¥à¤°à¤¶à¤¿à¤•à¥à¤·à¤£ à¤”à¤° à¤®à¥‚à¤²à¥à¤¯à¤¾à¤‚à¤•à¤¨à¥¤",
            "à¤¯à¥‹à¤œà¤¨à¤¾ à¤¨à¤¿à¤¯à¤®à¥‹à¤‚ à¤•à¥‡ à¤…à¤¨à¥à¤¸à¤¾à¤° à¤Ÿà¥‚à¤²à¤•à¤¿à¤Ÿ à¤ªà¥à¤°à¥‹à¤¤à¥à¤¸à¤¾à¤¹à¤¨à¥¤",
            "à¤°à¤¿à¤¯à¤¾à¤¯à¤¤à¥€ à¤¶à¤°à¥à¤¤à¥‹à¤‚ à¤ªà¤° à¤‹à¤£ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤",
            "à¤²à¤¾à¤—à¥‚ à¤¹à¥‹à¤¨à¥‡ à¤ªà¤° à¤¡à¤¿à¤œà¤¿à¤Ÿà¤² à¤²à¥‡à¤¨à¤¦à¥‡à¤¨ à¤ªà¥à¤°à¥‹à¤¤à¥à¤¸à¤¾à¤¹à¤¨à¥¤",
            "à¤µà¤¿à¤ªà¤£à¤¨ à¤”à¤° à¤¬à¤¾à¤œà¤¾à¤° à¤¸à¤‚à¤ªà¤°à¥à¤• à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾à¥¤"
        ],

        "eligibility_en": "Traditional artisans and craftspeople working in notified family-based trades may apply subject to age, trade and other scheme conditions.",
        "eligibility_hi": "à¤…à¤§à¤¿à¤¸à¥‚à¤šà¤¿à¤¤ à¤ªà¤¾à¤°à¤‚à¤ªà¤°à¤¿à¤• à¤ªà¤¾à¤°à¤¿à¤µà¤¾à¤°à¤¿à¤• à¤µà¥à¤¯à¤µà¤¸à¤¾à¤¯à¥‹à¤‚ à¤®à¥‡à¤‚ à¤•à¤¾à¤°à¥à¤¯à¤°à¤¤ à¤•à¤¾à¤°à¥€à¤—à¤° à¤”à¤° à¤¶à¤¿à¤²à¥à¤ªà¤•à¤¾à¤° à¤†à¤¯à¥, à¤µà¥à¤¯à¤µà¤¸à¤¾à¤¯ à¤”à¤° à¤…à¤¨à¥à¤¯ à¤¯à¥‹à¤œà¤¨à¤¾ à¤¶à¤°à¥à¤¤à¥‹à¤‚ à¤•à¥‡ à¤…à¤§à¥€à¤¨ à¤†à¤µà¥‡à¤¦à¤¨ à¤•à¤° à¤¸à¤•à¤¤à¥‡ à¤¹à¥ˆà¤‚à¥¤",

        "documents_en": [
            "Aadhaar Card",
            "Mobile number",
            "Bank account details",
            "Trade or occupation details",
            "Other documents required during verification"
        ],
        "documents_hi": [
            "à¤†à¤§à¤¾à¤° à¤•à¤¾à¤°à¥à¤¡",
            "à¤®à¥‹à¤¬à¤¾à¤‡à¤² à¤¨à¤‚à¤¬à¤°",
            "à¤¬à¥ˆà¤‚à¤• à¤–à¤¾à¤¤à¥‡ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤µà¥à¤¯à¤µà¤¸à¤¾à¤¯ à¤¯à¤¾ à¤•à¤¾à¤°à¥à¤¯ à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£",
            "à¤¸à¤¤à¥à¤¯à¤¾à¤ªà¤¨ à¤•à¥‡ à¤¦à¥Œà¤°à¤¾à¤¨ à¤®à¤¾à¤à¤—à¥‡ à¤—à¤ à¤…à¤¨à¥à¤¯ à¤¦à¤¸à¥à¤¤à¤¾à¤µà¥‡à¤œ"
        ],

        "apply_en": "Register through an authorized Common Service Centre and complete the required verification process.",
        "apply_hi": "à¤…à¤§à¤¿à¤•à¥ƒà¤¤ à¤•à¥‰à¤®à¤¨ à¤¸à¤°à¥à¤µà¤¿à¤¸ à¤¸à¥‡à¤‚à¤Ÿà¤° à¤•à¥‡ à¤®à¤¾à¤§à¥à¤¯à¤® à¤¸à¥‡ à¤ªà¤‚à¤œà¥€à¤•à¤°à¤£ à¤•à¤°à¥‡à¤‚ à¤”à¤° à¤†à¤µà¤¶à¥à¤¯à¤• à¤¸à¤¤à¥à¤¯à¤¾à¤ªà¤¨ à¤ªà¥à¤°à¤•à¥à¤°à¤¿à¤¯à¤¾ à¤ªà¥‚à¤°à¥€ à¤•à¤°à¥‡à¤‚à¥¤",

        "website": "https://pmvishwakarma.gov.in/"
    },

    # 15. BETI BACHAO BETI PADHAO
    "beti-bachao": {
        "name": "Beti Bachao Beti Padhao",
        "hindi": "à¤¬à¥‡à¤Ÿà¥€ à¤¬à¤šà¤¾à¤“ à¤¬à¥‡à¤Ÿà¥€ à¤ªà¤¢à¤¼à¤¾à¤“",
        "category": "Women & Child Development / à¤®à¤¹à¤¿à¤²à¤¾ à¤à¤µà¤‚ à¤¬à¤¾à¤² à¤µà¤¿à¤•à¤¾à¤¸",
        "icon": "ðŸ‘§",

        "about_en": "Beti Bachao Beti Padhao is a government initiative focused on improving the value, protection, education and opportunities of the girl child.",
        "about_hi": "à¤¬à¥‡à¤Ÿà¥€ à¤¬à¤šà¤¾à¤“ à¤¬à¥‡à¤Ÿà¥€ à¤ªà¤¢à¤¼à¤¾à¤“ à¤¬à¤¾à¤²à¤¿à¤•à¤¾à¤“à¤‚ à¤•à¥‡ à¤¸à¤‚à¤°à¤•à¥à¤·à¤£, à¤¶à¤¿à¤•à¥à¤·à¤¾, à¤®à¤¹à¤¤à¥à¤µ à¤”à¤° à¤…à¤µà¤¸à¤°à¥‹à¤‚ à¤•à¥‹ à¤¬à¤¢à¤¼à¤¾à¤µà¤¾ à¤¦à¥‡à¤¨à¥‡ à¤ªà¤° à¤•à¥‡à¤‚à¤¦à¥à¤°à¤¿à¤¤ à¤¸à¤°à¤•à¤¾à¤°à¥€ à¤ªà¤¹à¤² à¤¹à¥ˆà¥¤",

        "benefits_en": [
            "Awareness about the importance of the girl child.",
            "Promotion of girls' education.",
            "Support for gender equality.",
            "Community awareness and participation.",
            "Encouragement of a positive environment for girls."
        ],
        "benefits_hi": [
            "à¤¬à¤¾à¤²à¤¿à¤•à¤¾à¤“à¤‚ à¤•à¥‡ à¤®à¤¹à¤¤à¥à¤µ à¤•à¥‡ à¤ªà¥à¤°à¤¤à¤¿ à¤œà¤¾à¤—à¤°à¥‚à¤•à¤¤à¤¾à¥¤",
            "à¤¬à¤¾à¤²à¤¿à¤•à¤¾à¤“à¤‚ à¤•à¥€ à¤¶à¤¿à¤•à¥à¤·à¤¾ à¤•à¥‹ à¤¬à¤¢à¤¼à¤¾à¤µà¤¾à¥¤",
            "à¤²à¥ˆà¤‚à¤—à¤¿à¤• à¤¸à¤®à¤¾à¤¨à¤¤à¤¾ à¤•à¥‹ à¤ªà¥à¤°à¥‹à¤¤à¥à¤¸à¤¾à¤¹à¤¨à¥¤",
            "à¤¸à¤¾à¤®à¥à¤¦à¤¾à¤¯à¤¿à¤• à¤œà¤¾à¤—à¤°à¥‚à¤•à¤¤à¤¾ à¤”à¤° à¤­à¤¾à¤—à¥€à¤¦à¤¾à¤°à¥€à¥¤",
            "à¤¬à¤¾à¤²à¤¿à¤•à¤¾à¤“à¤‚ à¤•à¥‡ à¤²à¤¿à¤ à¤¸à¤•à¤¾à¤°à¤¾à¤¤à¥à¤®à¤• à¤µà¤¾à¤¤à¤¾à¤µà¤°à¤£ à¤•à¥‹ à¤¬à¤¢à¤¼à¤¾à¤µà¤¾à¥¤"
        ],

        "eligibility_en": "The initiative is implemented through awareness and coordinated activities for communities, families and institutions. It is not a direct cash-benefit scheme.",
        "eligibility_hi": "à¤¯à¤¹ à¤ªà¤¹à¤² à¤¸à¤®à¥à¤¦à¤¾à¤¯à¥‹à¤‚, à¤ªà¤°à¤¿à¤µà¤¾à¤°à¥‹à¤‚ à¤”à¤° à¤¸à¤‚à¤¸à¥à¤¥à¤¾à¤¨à¥‹à¤‚ à¤•à¥‡ à¤²à¤¿à¤ à¤œà¤¾à¤—à¤°à¥‚à¤•à¤¤à¤¾ à¤à¤µà¤‚ à¤¸à¤®à¤¨à¥à¤µà¤¿à¤¤ à¤—à¤¤à¤¿à¤µà¤¿à¤§à¤¿à¤¯à¥‹à¤‚ à¤•à¥‡ à¤®à¤¾à¤§à¥à¤¯à¤® à¤¸à¥‡ à¤²à¤¾à¤—à¥‚ à¤•à¥€ à¤œà¤¾à¤¤à¥€ à¤¹à¥ˆà¥¤ à¤¯à¤¹ à¤ªà¥à¤°à¤¤à¥à¤¯à¤•à¥à¤· à¤¨à¤•à¤¦ à¤²à¤¾à¤­ à¤µà¤¾à¤²à¥€ à¤¯à¥‹à¤œà¤¨à¤¾ à¤¨à¤¹à¥€à¤‚ à¤¹à¥ˆà¥¤",

        "documents_en": [
            "No standard individual application is required for the awareness initiative.",
            "School or institutional records may be required for related services.",
            "Other documents depend on the specific service."
        ],
        "documents_hi": [
            "à¤œà¤¾à¤—à¤°à¥‚à¤•à¤¤à¤¾ à¤ªà¤¹à¤² à¤•à¥‡ à¤²à¤¿à¤ à¤¸à¤¾à¤®à¤¾à¤¨à¥à¤¯à¤¤à¤ƒ à¤µà¥à¤¯à¤•à¥à¤¤à¤¿à¤—à¤¤ à¤†à¤µà¥‡à¤¦à¤¨ à¤†à¤µà¤¶à¥à¤¯à¤• à¤¨à¤¹à¥€à¤‚ à¤¹à¥ˆà¥¤",
            "à¤¸à¤‚à¤¬à¤‚à¤§à¤¿à¤¤ à¤¸à¥‡à¤µà¤¾à¤“à¤‚ à¤•à¥‡ à¤²à¤¿à¤ à¤¸à¥à¤•à¥‚à¤² à¤¯à¤¾ à¤¸à¤‚à¤¸à¥à¤¥à¤¾à¤¨ à¤•à¥‡ à¤°à¤¿à¤•à¥‰à¤°à¥à¤¡ à¤†à¤µà¤¶à¥à¤¯à¤• à¤¹à¥‹ à¤¸à¤•à¤¤à¥‡ à¤¹à¥ˆà¤‚à¥¤",
            "à¤…à¤¨à¥à¤¯ à¤¦à¤¸à¥à¤¤à¤¾à¤µà¥‡à¤œ à¤¸à¤‚à¤¬à¤‚à¤§à¤¿à¤¤ à¤¸à¥‡à¤µà¤¾ à¤ªà¤° à¤¨à¤¿à¤°à¥à¤­à¤° à¤•à¤°à¤¤à¥‡ à¤¹à¥ˆà¤‚à¥¤"
        ],

        "apply_en": "Contact the local Women and Child Development Department, Anganwadi Centre or District Administration for information about related services.",
        "apply_hi": "à¤¸à¤‚à¤¬à¤‚à¤§à¤¿à¤¤ à¤¸à¥‡à¤µà¤¾à¤“à¤‚ à¤•à¥€ à¤œà¤¾à¤¨à¤•à¤¾à¤°à¥€ à¤•à¥‡ à¤²à¤¿à¤ à¤¸à¥à¤¥à¤¾à¤¨à¥€à¤¯ à¤®à¤¹à¤¿à¤²à¤¾ à¤à¤µà¤‚ à¤¬à¤¾à¤² à¤µà¤¿à¤•à¤¾à¤¸ à¤µà¤¿à¤­à¤¾à¤—, à¤†à¤‚à¤—à¤¨à¤µà¤¾à¤¡à¤¼à¥€ à¤•à¥‡à¤‚à¤¦à¥à¤° à¤¯à¤¾ à¤œà¤¿à¤²à¤¾ à¤ªà¥à¤°à¤¶à¤¾à¤¸à¤¨ à¤¸à¥‡ à¤¸à¤‚à¤ªà¤°à¥à¤• à¤•à¤°à¥‡à¤‚à¥¤",

        "website": "https://wcd.gov.in/"
    }

}


# ==========================================================
# SCHEME DETAIL PAGE ROUTE
# ==========================================================

@app.route("/scheme/<scheme_id>")
def scheme_detail(scheme_id):

    scheme = SCHEMES.get(scheme_id)

    if not scheme:
        return "Scheme Not Found", 404

    return render_template(
        "scheme_detail.html",
        scheme=scheme
    )

# ==================================
# AI SCHEME RECOMMENDATION
# ==================================

@app.route("/recommend-scheme", methods=["GET", "POST"])
def recommend_scheme():

    if request.method == "POST":

        age = int(request.form.get("age", 0))
        occupation = request.form.get("occupation", "").lower()
        income = int(request.form.get("income", 0))
        state = request.form.get("state", "").strip()
        category = request.form.get("category", "").lower()

        recommended = []

        # FARMER SCHEMES
        if occupation == "farmer":
            recommended.extend([
                "pm-kisan",
                "pmfby",
                "pmksy"
            ])

        # WOMEN SCHEMES
        if occupation == "woman":
            recommended.extend([
                "lakhpati-didi",
                "ujjwala",
                "beti-bachao"
            ])

        # STUDENT / YOUTH
        if occupation == "student":
            recommended.extend([
                "jan-dhan",
                "pmay-g"
            ])

        # LOW INCOME HOUSEHOLDS
        if income <= 200000:
            recommended.extend([
                "pmay-g",
                "ayushman",
                "ujjwala",
                "jan-dhan"
            ])

        # REMOVE DUPLICATES
        recommended = list(dict.fromkeys(recommended))

        # FETCH SCHEME DETAILS
        results = []

        for scheme_id in recommended:
            scheme = SCHEMES.get(scheme_id)

            if scheme:
                results.append({
                    "id": scheme_id,
                    "name": scheme["name"],
                    "about": scheme["about_en"],
                    "icon": scheme["icon"]
                })

        return render_template(
            "recommend_scheme.html",
            results=results,
            searched=True
        )

    return render_template(
        "recommend_scheme.html",
        results=[],
        searched=False
    )

# =============================
# GRAMVIKAS HOMEPAGE HELP DESK CHATBOT
# =====================================

@app.route("/assistant-reply", methods=["POST"])
def assistant_reply():

    data = request.get_json(silent=True) or {}
    message = data.get("message", "").lower().strip()

    if not message:
        return {"reply": "à¤•à¥ƒà¤ªà¤¯à¤¾ à¤…à¤ªà¤¨à¤¾ à¤¸à¤µà¤¾à¤² à¤²à¤¿à¤–à¥‡à¤‚à¥¤"}

    if any(w in message for w in ["hello", "hi", "hey", "à¤¨à¤®à¤¸à¥à¤¤à¥‡", "à¤¨à¤®à¤¸à¥à¤•à¤¾à¤°"]):
        reply = "à¤¨à¤®à¤¸à¥à¤•à¤¾à¤°! GramVikas Digital Help Desk à¤®à¥‡à¤‚ à¤†à¤ªà¤•à¤¾ à¤¸à¥à¤µà¤¾à¤—à¤¤ à¤¹à¥ˆà¥¤ à¤®à¥ˆà¤‚ à¤†à¤ªà¤•à¥€ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾ à¤•à¥‡ à¤²à¤¿à¤ à¤¯à¤¹à¤¾à¤ à¤¹à¥‚à¤à¥¤"

    elif any(w in message for w in ["à¤†à¤µà¤¾à¤¸", "à¤˜à¤°", "à¤®à¤•à¤¾à¤¨", "pmay", "housing"]):
        reply = "ðŸ  à¤ªà¥à¤°à¤§à¤¾à¤¨à¤®à¤‚à¤¤à¥à¤°à¥€ à¤†à¤µà¤¾à¤¸ à¤¯à¥‹à¤œà¤¨à¤¾ (à¤—à¥à¤°à¤¾à¤®à¥€à¤£) à¤•à¤¾ à¤‰à¤¦à¥à¤¦à¥‡à¤¶à¥à¤¯ à¤ªà¤¾à¤¤à¥à¤° à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤ªà¤°à¤¿à¤µà¤¾à¤°à¥‹à¤‚ à¤•à¥‹ à¤ªà¤•à¥à¤•à¤¾ à¤˜à¤° à¤‰à¤ªà¤²à¤¬à¥à¤§ à¤•à¤°à¤¾à¤¨à¥‡ à¤®à¥‡à¤‚ à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾ à¤•à¤°à¤¨à¤¾ à¤¹à¥ˆà¥¤ à¤…à¤§à¤¿à¤• à¤œà¤¾à¤¨à¤•à¤¾à¤°à¥€ à¤•à¥‡ à¤²à¤¿à¤ Government Schemes à¤¸à¥‡à¤•à¥à¤¶à¤¨ à¤¦à¥‡à¤–à¥‡à¤‚à¥¤"

    elif any(w in message for w in ["à¤•à¤¿à¤¸à¤¾à¤¨", "à¤–à¥‡à¤¤à¥€", "à¤«à¤¸à¤²", "pm kisan", "pm-kisan"]):
        reply = "ðŸŒ¾ PM-KISAN à¤¯à¥‹à¤œà¤¨à¤¾ à¤•à¥‡ à¤¤à¤¹à¤¤ à¤ªà¤¾à¤¤à¥à¤° à¤•à¤¿à¤¸à¤¾à¤¨ à¤ªà¤°à¤¿à¤µà¤¾à¤°à¥‹à¤‚ à¤•à¥‹ à¤¨à¤¿à¤°à¥à¤§à¤¾à¤°à¤¿à¤¤ à¤¨à¤¿à¤¯à¤®à¥‹à¤‚ à¤•à¥‡ à¤…à¤¨à¥à¤¸à¤¾à¤° à¤†à¤°à¥à¤¥à¤¿à¤• à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾ à¤¦à¥€ à¤œà¤¾à¤¤à¥€ à¤¹à¥ˆà¥¤ à¤…à¤§à¤¿à¤• à¤œà¤¾à¤¨à¤•à¤¾à¤°à¥€ à¤•à¥‡ à¤²à¤¿à¤ Government Schemes à¤¸à¥‡à¤•à¥à¤¶à¤¨ à¤¦à¥‡à¤–à¥‡à¤‚à¥¤"

    elif any(w in message for w in ["à¤ªà¤¾à¤¨à¥€", "à¤œà¤²", "à¤¨à¤²", "water"]):
        reply = "ðŸ’§ à¤œà¤² à¤œà¥€à¤µà¤¨ à¤®à¤¿à¤¶à¤¨ à¤•à¤¾ à¤‰à¤¦à¥à¤¦à¥‡à¤¶à¥à¤¯ à¤—à¥à¤°à¤¾à¤®à¥€à¤£ à¤˜à¤°à¥‹à¤‚ à¤¤à¤• à¤¨à¤² à¤¸à¥‡ à¤¸à¥à¤°à¤•à¥à¤·à¤¿à¤¤ à¤ªà¥‡à¤¯à¤œà¤² à¤‰à¤ªà¤²à¤¬à¥à¤§ à¤•à¤°à¤¾à¤¨à¤¾ à¤¹à¥ˆà¥¤ à¤ªà¤¾à¤¨à¥€ à¤•à¥€ à¤¸à¤®à¤¸à¥à¤¯à¤¾ à¤•à¥‡ à¤²à¤¿à¤ GramVikas à¤ªà¤° à¤¶à¤¿à¤•à¤¾à¤¯à¤¤ à¤¦à¤°à¥à¤œ à¤•à¤°à¥‡à¤‚à¥¤"

    elif any(w in message for w in ["à¤¸à¤¡à¤¼à¤•", "à¤°à¤¾à¤¸à¥à¤¤à¤¾", "à¤°à¥‹à¤¡", "road"]):
        reply = "ðŸ›£ï¸ à¤¸à¤¡à¤¼à¤• à¤•à¥€ à¤¸à¤®à¤¸à¥à¤¯à¤¾ à¤•à¥‡ à¤²à¤¿à¤ GramVikas à¤•à¥‡ Complaint Registration à¤¸à¥‡à¤•à¥à¤¶à¤¨ à¤®à¥‡à¤‚ à¤¶à¤¿à¤•à¤¾à¤¯à¤¤ à¤¦à¤°à¥à¤œ à¤•à¤°à¥‡à¤‚à¥¤"

    elif any(w in message for w in ["à¤¬à¤¿à¤œà¤²à¥€", "à¤²à¤¾à¤‡à¤Ÿ", "electricity"]):
        reply = "ðŸ’¡ à¤¬à¤¿à¤œà¤²à¥€ à¤•à¥€ à¤¸à¤®à¤¸à¥à¤¯à¤¾ à¤•à¥‡ à¤²à¤¿à¤ à¤¸à¤‚à¤¬à¤‚à¤§à¤¿à¤¤ à¤¬à¤¿à¤œà¤²à¥€ à¤µà¤¿à¤­à¤¾à¤— à¤®à¥‡à¤‚ à¤¶à¤¿à¤•à¤¾à¤¯à¤¤ à¤•à¤°à¥‡à¤‚à¥¤ à¤†à¤ª GramVikas à¤ªà¤° à¤­à¥€ à¤¶à¤¿à¤•à¤¾à¤¯à¤¤ à¤¦à¤°à¥à¤œ à¤•à¤° à¤¸à¤•à¤¤à¥‡ à¤¹à¥ˆà¤‚à¥¤"

    elif any(w in message for w in ["à¤¶à¤¿à¤•à¤¾à¤¯à¤¤", "complaint", "à¤¸à¤®à¤¸à¥à¤¯à¤¾", "à¤¦à¤°à¥à¤œ"]):
        reply = "ðŸ“ à¤¶à¤¿à¤•à¤¾à¤¯à¤¤ à¤¦à¤°à¥à¤œ à¤•à¤°à¤¨à¥‡ à¤•à¥‡ à¤²à¤¿à¤ Citizen Account à¤®à¥‡à¤‚ Login à¤•à¤°à¥‡à¤‚ à¤”à¤° Register Complaint à¤¸à¥‡à¤•à¥à¤¶à¤¨ à¤®à¥‡à¤‚ à¤…à¤ªà¤¨à¥€ à¤¸à¤®à¤¸à¥à¤¯à¤¾ Submit à¤•à¤°à¥‡à¤‚à¥¤"

    elif any(w in message for w in ["à¤Ÿà¥à¤°à¥ˆà¤•", "à¤¸à¥à¤¥à¤¿à¤¤à¤¿", "à¤¸à¥à¤Ÿà¥‡à¤Ÿà¤¸", "track", "status"]):
        reply = "ðŸ“‹ à¤…à¤ªà¤¨à¥€ à¤¶à¤¿à¤•à¤¾à¤¯à¤¤ à¤•à¥€ à¤¸à¥à¤¥à¤¿à¤¤à¤¿ à¤œà¤¾à¤¨à¤¨à¥‡ à¤•à¥‡ à¤²à¤¿à¤ Complaint Tracking à¤¸à¥‡à¤•à¥à¤¶à¤¨ à¤–à¥‹à¤²à¥‡à¤‚ à¤”à¤° Complaint ID à¤¦à¤°à¥à¤œ à¤•à¤°à¥‡à¤‚à¥¤"

    elif any(w in message for w in ["à¤¯à¥‹à¤œà¤¨à¤¾", "scheme", "yojana"]):
        reply = "ðŸ›ï¸ GramVikas à¤ªà¤° PMAY-G, PM-KISAN, Jal Jeevan Mission, Ujjwala Yojana à¤”à¤° à¤…à¤¨à¥à¤¯ à¤¸à¤°à¤•à¤¾à¤°à¥€ à¤¯à¥‹à¤œà¤¨à¤¾à¤“à¤‚ à¤•à¥€ à¤œà¤¾à¤¨à¤•à¤¾à¤°à¥€ à¤‰à¤ªà¤²à¤¬à¥à¤§ à¤¹à¥ˆà¥¤ Government Schemes à¤¸à¥‡à¤•à¥à¤¶à¤¨ à¤¦à¥‡à¤–à¥‡à¤‚à¥¤"

    else:
        reply = "à¤®à¤¾à¤« à¤•à¥€à¤œà¤¿à¤, à¤®à¥ˆà¤‚ à¤†à¤ªà¤•à¤¾ à¤¸à¤µà¤¾à¤² à¤¸à¤®à¤ à¤¨à¤¹à¥€à¤‚ à¤ªà¤¾à¤¯à¤¾à¥¤ à¤†à¤ª à¤†à¤µà¤¾à¤¸ à¤¯à¥‹à¤œà¤¨à¤¾, à¤•à¤¿à¤¸à¤¾à¤¨ à¤¯à¥‹à¤œà¤¨à¤¾, à¤ªà¤¾à¤¨à¥€, à¤¸à¤¡à¤¼à¤• à¤¯à¤¾ à¤¶à¤¿à¤•à¤¾à¤¯à¤¤ à¤¸à¥‡ à¤¸à¤‚à¤¬à¤‚à¤§à¤¿à¤¤ à¤¸à¤µà¤¾à¤² à¤ªà¥‚à¤› à¤¸à¤•à¤¤à¥‡ à¤¹à¥ˆà¤‚à¥¤"

    return {"reply": reply}
# ==========================================
# ADMIN NOTICE MANAGEMENT
# ==========================================

ALLOWED_NOTICE_CATEGORIES = [
    "Government Scheme",
    "Public Notice",
    "Government Announcement",
    "Village Development",
    "Important Update"
]


# ==========================================
# VIEW AND ADD NOTICES
# ==========================================

@app.route("/admin/notices", methods=["GET", "POST"])
def admin_notices():

    if not admin_required():
        flash("Admin access required.")
        return redirect(url_for("admin_login"))

    conn = None
    cursor = None

    if request.method == "POST":

        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "").strip()
        notice_type = request.form.get("notice_type", "").strip()
        scheme_name = request.form.get("scheme_name", "").strip()
        official_link = request.form.get("official_link", "").strip()
        notice_date = request.form.get("notice_date", "").strip()
        status = request.form.get("status", "").strip()
        is_important = 1 if request.form.get("is_important") == "1" else 0

        if not title or not description or not notice_date:
            flash("Please fill all required fields.")
            return redirect(url_for("admin_notices"))

        if category not in ALLOWED_NOTICE_CATEGORIES:
            flash("Invalid notice category.")
            return redirect(url_for("admin_notices"))

        if notice_type not in ["Normal", "New Scheme"]:
            flash("Invalid notice type.")
            return redirect(url_for("admin_notices"))

        if status not in ["Draft", "Published"]:
            flash("Invalid publication status.")
            return redirect(url_for("admin_notices"))

        if notice_type == "New Scheme" and (not scheme_name or not official_link):
            flash("New Scheme requires scheme name and official link.")
            return redirect(url_for("admin_notices"))

        if official_link:
            parsed_url = urlparse(official_link)

            if parsed_url.scheme not in ["http", "https"] or not parsed_url.netloc:
                flash("Please enter a valid HTTP or HTTPS official link.")
                return redirect(url_for("admin_notices"))

        try:

            conn = get_db_connection()
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO notices
                (
                    title,
                    description,
                    category,
                    notice_type,
                    scheme_name,
                    official_link,
                    notice_date,
                    is_important,
                    status
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                title,
                description,
                category,
                notice_type,
                scheme_name or None,
                official_link or None,
                notice_date,
                is_important,
                status
            ))

            conn.commit()

            flash("Notice added successfully!")

        except Exception as error:

            if conn:
                conn.rollback()

            print("ADD NOTICE ERROR:", repr(error))
            flash("Unable to add notice.")

        finally:

            if cursor:
                cursor.close()

            if conn and conn.is_connected():
                conn.close()

        return redirect(url_for("admin_notices"))

    # FETCH EXISTING NOTICES

    try:

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT *
            FROM notices
            ORDER BY created_at DESC
        """)

        notices = cursor.fetchall()

        return render_template(
            "admin_notices.html",
            notices=notices
        )

    except Exception as error:

        print("FETCH NOTICES ERROR:", repr(error))
        flash("Unable to load notices.")

        return redirect(url_for("admin_dashboard"))

    finally:

        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()


# ==========================================
# EDIT NOTICE
# ==========================================

@app.route("/admin/notices/edit/<int:notice_id>", methods=["GET", "POST"])
def edit_notice(notice_id):

    if not admin_required():
        flash("Admin access required.")
        return redirect(url_for("admin_login"))

    conn = None
    cursor = None

    try:

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        if request.method == "POST":

            title = request.form.get("title", "").strip()
            description = request.form.get("description", "").strip()
            category = request.form.get("category", "").strip()
            notice_type = request.form.get("notice_type", "").strip()
            scheme_name = request.form.get("scheme_name", "").strip()
            official_link = request.form.get("official_link", "").strip()
            notice_date = request.form.get("notice_date", "").strip()
            status = request.form.get("status", "").strip()
            is_important = 1 if request.form.get("is_important") == "1" else 0

            if not title or not description or not notice_date:
                flash("Please fill all required fields.")
                return redirect(url_for("edit_notice", notice_id=notice_id))

            if category not in ALLOWED_NOTICE_CATEGORIES:
                flash("Invalid notice category.")
                return redirect(url_for("edit_notice", notice_id=notice_id))

            if notice_type not in ["Normal", "New Scheme"]:
                flash("Invalid notice type.")
                return redirect(url_for("edit_notice", notice_id=notice_id))

            if status not in ["Draft", "Published"]:
                flash("Invalid publication status.")
                return redirect(url_for("edit_notice", notice_id=notice_id))

            if notice_type == "New Scheme" and (not scheme_name or not official_link):
                flash("New Scheme requires scheme name and official link.")
                return redirect(url_for("edit_notice", notice_id=notice_id))

            if official_link:
                parsed_url = urlparse(official_link)

                if parsed_url.scheme not in ["http", "https"] or not parsed_url.netloc:
                    flash("Please enter a valid HTTP or HTTPS official link.")
                    return redirect(url_for("edit_notice", notice_id=notice_id))

            cursor.execute("""
                UPDATE notices
                SET
                    title = %s,
                    description = %s,
                    category = %s,
                    notice_type = %s,
                    scheme_name = %s,
                    official_link = %s,
                    notice_date = %s,
                    is_important = %s,
                    status = %s
                WHERE id = %s
            """, (
                title,
                description,
                category,
                notice_type,
                scheme_name or None,
                official_link or None,
                notice_date,
                is_important,
                status,
                notice_id
            ))

            conn.commit()

            flash("Notice updated successfully!")
            return redirect(url_for("admin_notices"))

        cursor.execute(
            "SELECT * FROM notices WHERE id = %s",
            (notice_id,)
        )

        notice = cursor.fetchone()

        if not notice:
            flash("Notice not found.")
            return redirect(url_for("admin_notices"))

        return render_template(
            "edit_notice.html",
            notice=notice
        )

    except Exception as error:

        if conn:
            conn.rollback()

        print("EDIT NOTICE ERROR:", repr(error))
        flash("Unable to edit notice.")

        return redirect(url_for("admin_notices"))

    finally:

        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()


# ==========================================
# DELETE NOTICE
# ==========================================

@app.route("/admin/notices/delete/<int:notice_id>", methods=["POST"])
def delete_notice(notice_id):

    if not admin_required():
        flash("Admin access required.")
        return redirect(url_for("admin_login"))

    conn = None
    cursor = None

    try:

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            "DELETE FROM notices WHERE id = %s",
            (notice_id,)
        )

        conn.commit()

        if cursor.rowcount == 0:
            flash("Notice not found.")
        else:
            flash("Notice deleted successfully.")

    except Exception as error:

        if conn:
            conn.rollback()

        print("DELETE NOTICE ERROR:", repr(error))
        flash("Unable to delete notice.")

    finally:

        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()

    return redirect(url_for("admin_notices"))
# ==========================================================
# RUN FLASK APPLICATION
# ==========================================================

if __name__ == "__main__":

    from dotenv import load_dotenv
    load_dotenv()

    print("\n====================================")
    print("       GRAMVIKAS APPLICATION")
    print("====================================")

    print("Total Government Schemes:", len(SCHEMES))
    print("Scheme IDs:", list(SCHEMES.keys()))

    print("====================================")
    print("Server: http://127.0.0.1:5002")
    print("====================================\n")

    app.run(
        host="127.0.0.1",
        port=5002,
        debug=True,
        use_reloader=False
    )

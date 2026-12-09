# 🌱 GramVikas – Digital Village Portal

**GramVikas** is a web-based Digital Village Support and Grievance Management System designed to help citizens access village-related services, register complaints, track their status, and get information about government schemes.

The platform provides a centralized system for citizens and village administrators to improve communication, transparency, and public service management.

## 🚀 Key Features

### 1. User Management
- Citizen Registration and Login
- Admin Login
- Citizen Profile Management
- Password Change
- Forgot Password using Email OTP

### 2. Complaint Management
- Online Complaint Registration
- Unique Complaint ID Generation
- Complaint Tracking
- My Complaints Section
- Admin Complaint Management
- Complaint Status Updates
- Admin Remarks

### 3. AI-Based Features
- AI-Based Complaint Category Prediction
- AI-Based Complaint Priority Detection
- AI-Based Government Scheme Recommendation

### 4. Admin Dashboard
- Total Complaints Overview
- Pending, In Progress and Resolved Complaints
- Complaint Search and Category Filters
- Priority Filters
- Date Filters
- Dashboard Charts and Visual Analytics

### 5. Government Scheme Information
- Government Scheme Information Section
- Scheme Recommendations
- Scheme Details and Official Links

### 6. Public Notice Management
- Add Notices
- Edit Notices
- Delete Notices
- Publish and Manage Notices
- Display Published Notices on Homepage

### 7. Additional Features
- GramVikas Digital Help Desk Chatbot
- Email Notifications
- Complaint PDF Reports
- Document Upload Support
- Responsive Homepage Navigation

## 🛠️ Technologies Used

| Technology | Purpose |
|---|---|
| Python | Backend Programming |
| Flask | Web Framework |
| HTML5 | Webpage Structure |
| CSS3 | Styling |
| JavaScript | Frontend Interactivity |
| MySQL | Database Management |
| Scikit-learn | Machine Learning |
| NumPy | Numerical Operations |
| Pandas | Data Processing |
| Joblib / Pickle | ML Model Storage |
| ReportLab | PDF Generation |
| SMTP | Email Notifications |
| Git & GitHub | Version Control |

## 📂 Project Structure

```text
GramVikas/
│
├── app.py
├── requirements.txt
├── README.md
├── .gitignore
├── .python-version
│
├── templates/
│   ├── HTML Templates
│
├── static/
│   ├── style.css
│   ├── JavaScript Files
│   └── Images
│
├── complaint_model.pkl
├── priority_model.pkl
│
└── Dataset Files
```

*Note: The structure above is a simplified overview. Add or adjust filenames according to the actual repository.*

## ⚙️ Installation and Setup

### Step 1: Clone the Repository

```bash
git clone https://github.com/divyankakri7-oss/GramVikas-Digital-Village-Portal.git
```

### Step 2: Open Project Folder

```bash
cd GramVikas-Digital-Village-Portal
```

### Step 3: Create Virtual Environment

```bash
py -m venv venv
```

### Step 4: Activate Virtual Environment

Windows:

```bash
venv\Scripts\activate
```

### Step 5: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 6: Configure Environment Variables

Create a `.env` file in the project root directory.

Configure the required variables:

```env
FLASK_SECRET_KEY=your_secret_key

DB_HOST=your_database_host
DB_PORT=your_database_port
DB_USER=your_database_user
DB_PASSWORD=your_database_password
DB_NAME=your_database_name

MAIL_USERNAME=your_email
MAIL_PASSWORD=your_email_app_password
```

Never upload your `.env` file or actual credentials to GitHub.

### Step 7: Database Setup

- Create a MySQL-compatible database.
- Create the required database tables.
- Configure the database credentials in `.env`.
- Ensure the database is accessible before running the application.

### Step 8: Run the Application

```bash
py app.py
```

Open your browser and visit:

```text
http://127.0.0.1:5002
```

## 🔐 Security

- Passwords are stored using password hashing.
- Environment variables are used for sensitive configuration.
- Admin routes require authentication.
- Uploaded documents are handled through protected routes.
- Real citizen information and identity documents should not be used in public demonstrations.

## 🎯 Project Objectives

- Provide a digital platform for village-level complaint management.
- Improve communication between citizens and administrators.
- Use machine learning for complaint classification and priority detection.
- Help citizens discover relevant government schemes.
- Provide transparent complaint tracking.
- Digitize public notices and village updates.

## 🔮 Future Scope

- Integration with official government service platforms.
- Multilingual support improvements.
- Advanced AI-based citizen assistance.
- Mobile application development.
- Secure cloud-based document storage.
- Additional village development services.

## 👩‍💻 Developer

**Divyanka Kumari**

B.Tech – Computer Science and Engineering (Internet of Things)

Bakhtiyarpur College of Engineering

GitHub: https://github.com/divyankakri7-oss

LinkedIn: https://linkedin.com/in/divyanka-kumari-44914a383

## 📌 Project Status

Academic Minor Project – Under Development

---

**GramVikas – Towards a Smarter and Digitally Connected Village.**

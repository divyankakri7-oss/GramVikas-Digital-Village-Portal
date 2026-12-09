# 11. MODULE DESCRIPTION

GramVikas is divided into different modules to provide organized services to citizens and administrators.

## 11.1 User Authentication Module

This module manages user registration, login, and authentication.

Features:
- Citizen Registration.
- Citizen Login.
- Admin Login.
- Forgot Password using Email OTP.
- Password Change.
- Secure Password Hashing.

## 11.2 Citizen Dashboard Module

The Citizen Dashboard provides citizens with access to the main features of the application.

Features:
- View dashboard information.
- Register new complaints.
- View previously submitted complaints.
- Track complaint status.
- Access government schemes.
- View public notices.
- Manage profile information.

## 11.3 Complaint Management Module

This module allows citizens to submit complaints related to village-level problems.

Features:
- Complaint Registration.
- Unique Complaint ID Generation.
- Complaint Description.
- Village Information.
- Supporting Document Upload.
- Complaint Status Tracking.

## 11.4 AI-Based Complaint Prediction Module

This module uses machine learning models to assist in complaint processing.

It includes two main functions:

**Complaint Category Prediction:**

The system analyzes complaint information and predicts an appropriate complaint category using a trained machine learning model.

**Complaint Priority Detection:**

The system uses a machine learning model to predict complaint priority levels such as High, Medium, and Low.

These predictions assist administrators in organizing and reviewing complaints.

## 11.5 Admin Dashboard Module

The Admin Dashboard provides administrative controls for managing complaints and monitoring system activity.

Features:
- View total complaints.
- View pending complaints.
- View in-progress complaints.
- View resolved complaints.
- Search complaints.
- Apply category and priority filters.
- Filter complaints by date.
- View dashboard charts and analytics.

## 11.6 Complaint Status Management Module

This module allows administrators to manage complaint progress.

Features:
- Review submitted complaints.
- Update complaint status.
- Add administrative remarks.
- Notify citizens about status updates through email.

## 11.7 Government Scheme Module

This module provides information about government schemes.

Features:
- Display government scheme information.
- Show scheme details.
- Provide official links where available.
- Generate rule-based scheme recommendations according to available user information.

## 11.8 Public Notice Management Module

This module allows administrators to publish and manage village announcements.

Features:
- Add new notices.
- Edit existing notices.
- Delete notices.
- Publish notices.
- Save notices as drafts.
- Display published notices on the homepage.

## 11.9 Digital Help Desk Chatbot Module

The GramVikas Help Desk Chatbot provides basic assistance to users.

It helps citizens with common questions related to:
- Complaint registration.
- Complaint tracking.
- Government schemes.
- Village administration.

## 11.10 PDF Report Module

This module generates complaint reports in PDF format.

The generated reports help administrators maintain and review complaint information.

# 12. IMPLEMENTATION

## 12.1 Frontend Implementation

The frontend is developed using HTML5, CSS3, and JavaScript.

HTML provides the webpage structure, CSS manages the visual design, and JavaScript provides interactive functionality.

## 12.2 Backend Implementation

Python and Flask are used to develop the backend.

Flask manages:
- Application routes.
- User authentication.
- Form submissions.
- Complaint processing.
- Database operations.
- Email notifications.
- PDF report generation.

## 12.3 Database Implementation

MySQL is used to store application information.

The main database tables are:
- Users.
- Complaints.
- Notices.

Database operations are performed through MySQL Connector.

## 12.4 Machine Learning Implementation

Machine learning models are integrated into the Flask application.

The trained models are stored as serialized files and loaded when required.

They are used for:
- Complaint category prediction.
- Complaint priority detection.

## 12.5 Email Notification Implementation

The application uses SMTP to send email notifications.

Citizens can receive email notifications when administrators update their complaint status.

## 12.6 PDF Generation Implementation

The ReportLab library is used to generate complaint reports in PDF format.

## 12.7 Application Execution

The Flask application runs locally through the Python application server.

Users can access the application through a web browser using the configured local address.
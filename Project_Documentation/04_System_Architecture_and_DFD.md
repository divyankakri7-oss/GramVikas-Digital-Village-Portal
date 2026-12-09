# 7. SYSTEM ARCHITECTURE

## 7.1 Overview

GramVikas follows a web-based client-server architecture. Citizens and administrators access the application through a web browser. The Flask backend processes user requests, communicates with the MySQL database, and provides the required responses.

Machine learning models are integrated into the backend to predict complaint categories and priorities.

## 7.2 Architecture Components

**1. Presentation Layer**
- HTML
- CSS
- JavaScript
- Citizen Dashboard
- Admin Dashboard

**2. Application Layer**
- Python
- Flask
- Authentication
- Complaint Management
- Machine Learning Models
- Email Notifications
- PDF Generation

**3. Database Layer**
- MySQL Database
- Users Table
- Complaints Table
- Notices Table

## 7.3 System Architecture Diagram

```text
          CITIZENS                 ADMIN
              |                      |
              |                      |
              +----------+-----------+
                         |
                         v
                  WEB BROWSER
                         |
                         v
                FLASK APPLICATION
                         |
          +--------------+--------------+
          |              |              |
          v              v              v
      AUTHENTICATION  COMPLAINT      NOTICE
                      MANAGEMENT    MANAGEMENT
          |              |              |
          +--------------+--------------+
                         |
             +-----------+-----------+
             |                       |
             v                       v
       MACHINE LEARNING         MYSQL DATABASE
          MODULES
             |
             v
       AI PREDICTIONS
```

# 8. DATA FLOW DIAGRAM (DFD)

## 8.1 DFD Level 0 – Context Diagram

The Level 0 DFD represents GramVikas as a single system and shows its interaction with external users.

```text
       +-----------+
       |  CITIZEN  |
       +-----------+
             |
             | Registration, Login,
             | Complaints, Queries
             v
      +----------------+
      |                |
      |   GRAMVIKAS    |
      |     SYSTEM     |
      |                |
      +----------------+
             |
             | Complaint Status,
             | Scheme Information,
             | Notices, Responses
             v
       +-----------+


       +-----------+
       |   ADMIN   |
       +-----------+
             |
             | Login, Status Updates,
             | Remarks, Notices
             v
      +----------------+
      |   GRAMVIKAS    |
      |     SYSTEM     |
      +----------------+
             |
             | Complaint Reports,
             | Dashboard Information
             v
       +-----------+
       |   ADMIN   |
       +-----------+
```

## 8.2 DFD Level 1

The Level 1 DFD describes the major processes of the GramVikas system.

```text
 CITIZEN
    |
    v
+--------------------+
| 1.0 USER           |
| AUTHENTICATION     |
+--------------------+
    |
    v
+--------------------+
| 2.0 COMPLAINT      |
| MANAGEMENT         |
+--------------------+
    |
    v
+--------------------+
| 3.0 AI PREDICTION  |
| CATEGORY & PRIORITY|
+--------------------+
    |
    v
+--------------------+
| 4.0 STATUS         |
| TRACKING           |
+--------------------+
    |
    v
+--------------------+
| 5.0 SCHEME & NOTICE|
| MANAGEMENT         |
+--------------------+
    |
    v
+--------------------+
|   MYSQL DATABASE   |
+--------------------+
    |
    v
+--------------------+
| 6.0 REPORTS &      |
| NOTIFICATIONS      |
+--------------------+
```

## 8.3 Explanation of Data Flow

1. Citizens register or log in to the application.
2. Citizens submit complaints through the complaint form.
3. The system predicts complaint category and priority using machine learning models.
4. Complaint information is stored in the database.
5. Administrators review complaints and update their status.
6. Citizens track their complaints through the dashboard.
7. The system provides government scheme information and public notices.
8. PDF reports and email notifications are generated when required.
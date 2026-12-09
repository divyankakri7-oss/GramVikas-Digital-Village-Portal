# 13. SOFTWARE TESTING

Software testing is performed to verify that the GramVikas application works correctly and meets its functional requirements.

The main objective of testing is to identify errors and ensure that all major features work as expected.

## 13.1 Types of Testing

### 1. Functional Testing
Checks whether the application features work according to their requirements.

### 2. Integration Testing
Checks whether different modules, such as Flask, MySQL, and machine learning models, work together correctly.

### 3. User Interface Testing
Checks the appearance and usability of application pages.

### 4. Database Testing
Checks whether user details, complaints, and notices are stored and retrieved correctly.

### 5. Validation Testing
Checks whether the application handles missing or invalid form inputs appropriately.

# 14. TEST CASES

The following test cases are prepared for the major modules of GramVikas.

| Test Case ID | Module | Test Scenario | Expected Result |
|---|---|---|---|
| TC01 | Registration | Register a new citizen | Account should be created |
| TC02 | Login | Login with valid credentials | User should access dashboard |
| TC03 | Login | Login with invalid credentials | Error message should appear |
| TC04 | Complaint | Submit a new complaint | Complaint should be saved |
| TC05 | AI Category | Submit complaint for prediction | Category should be predicted |
| TC06 | AI Priority | Check complaint priority | Priority should be predicted |
| TC07 | Tracking | Track a submitted complaint | Current status should appear |
| TC08 | Admin | Login as administrator | Admin dashboard should open |
| TC09 | Status Update | Update complaint status | New status should be saved |
| TC10 | Email | Update complaint status | Email notification should be sent |
| TC11 | PDF Report | Generate complaint report | PDF report should be generated |
| TC12 | Schemes | Open government schemes section | Scheme information should appear |
| TC13 | Notices | Publish a new notice | Notice should appear on homepage |
| TC14 | Chatbot | Ask a common question | Relevant response should appear |
| TC15 | Password Recovery | Request password reset OTP | OTP should be sent to registered email |

## 14.1 Testing Results

During local testing, the major application modules were checked.

The following functionalities were tested:
- Citizen registration and login.
- Complaint submission and tracking.
- AI-based complaint category prediction.
- AI-based priority detection.
- Admin dashboard and complaint management.
- Email notifications.
- PDF report generation.
- Government scheme information and recommendations.
- Public notice management.
- Digital Help Desk Chatbot.
- Forgot Password using Email OTP.

The tested features worked as expected during the reported local tests.

## 14.2 Conclusion of Testing

Testing helps verify the functionality and reliability of the GramVikas application. The major modules were tested in the local development environment.

Further testing, including comprehensive validation, security checks, and responsive testing on different devices, can improve the overall quality of the application.
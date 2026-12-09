# 9. ENTITY RELATIONSHIP (ER) DIAGRAM

## 9.1 Introduction

The Entity Relationship Diagram represents the database structure of the GramVikas application. It shows the main entities, their attributes, and the relationships between them.

## 9.2 Main Entities

The GramVikas database consists of three main entities:

### 1. Users
Stores information about registered citizens and administrators.

Attributes:
- id (Primary Key)
- name
- email
- mobile
- village
- password_hash
- created_at
- role

### 2. Complaints
Stores complaint details submitted by citizens.

Attributes:
- id (Primary Key)
- user_id (Foreign Key)
- complaint_id
- category
- subject
- description
- village
- status
- created_at
- admin_remarks
- priority
- complaint_photo
- aadhaar_document
- residence_certificate

### 3. Notices
Stores public notices and village announcements.

Attributes:
- id (Primary Key)
- title
- description
- category
- notice_type
- scheme_name
- official_link
- notice_date
- is_important
- status
- created_at

## 9.3 ER Diagram

```text
+-----------------------+
|        USERS          |
+-----------------------+
| PK id                 |
| name                  |
| email                 |
| mobile                |
| village               |
| password_hash         |
| created_at            |
| role                  |
+-----------------------+
           |
           | 1
           |
           | submits
           |
           | M
+-----------------------+
|      COMPLAINTS       |
+-----------------------+
| PK id                 |
| FK user_id            |
| complaint_id          |
| category              |
| subject               |
| description           |
| village               |
| status                |
| created_at            |
| admin_remarks         |
| priority              |
| complaint_photo       |
| aadhaar_document      |
| residence_certificate |
+-----------------------+


+-----------------------+
|        NOTICES        |
+-----------------------+
| PK id                 |
| title                 |
| description           |
| category              |
| notice_type           |
| scheme_name           |
| official_link         |
| notice_date           |
| is_important          |
| status                |
| created_at            |
+-----------------------+
```

## 9.4 Relationship Description

**Users and Complaints:**

- One user can submit multiple complaints.
- Each complaint belongs to one user.
- This represents a One-to-Many relationship.
- The `user_id` field in the Complaints table references the `id` field in the Users table.

**Notices:**

- The Notices table stores public announcements and updates.
- Published notices are displayed on the homepage.
- The current database structure does not define a foreign key relationship between Notices and Users.

# 10. DATABASE DESIGN

## 10.1 Database Overview

The GramVikas application uses MySQL-compatible database technology to store and manage application information.

The main database tables are:

| Table Name | Purpose |
|---|---|
| users | Stores citizen and admin details |
| complaints | Stores complaint information |
| notices | Stores public notices and announcements |

## 10.2 Primary Key

A primary key uniquely identifies each record in a database table.

Examples:
- Users: `id`
- Complaints: `id`
- Notices: `id`

## 10.3 Foreign Key

A foreign key establishes a relationship between two database tables.

In GramVikas:
- `complaints.user_id` references `users.id`.

## 10.4 Database Advantages

- Organized data storage.
- Reduced data duplication.
- Easy complaint retrieval.
- Efficient data management.
- Better data consistency through relational constraints.
- Support for multiple application modules.
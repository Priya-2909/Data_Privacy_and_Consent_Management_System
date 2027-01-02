# Data Privacy and Consent Management System

**Developer:** Priya S  
**Program Context:** Hexaware Individual Capstone Project  
**Repository:** [https://github.com/Priya-2909/Data_Privacy_and_Consent_Management_System](https://github.com/Priya-2909/Data_Privacy_and_Consent_Management_System)  
**Project Status:** Implementation, testing, and documentation complete (designated final release tag: `sprint-3`).

---

## Table of Contents

1. [Project Overview, Problem Statement, and Objectives](#1-project-overview-problem-statement-and-objectives)
2. [Functional Requirements (FR1–FR5)](#2-functional-requirements-fr1fr5)
3. [Business Rules (BR1–BR4)](#3-business-rules-br1br4)
4. [Technology Stack](#4-technology-stack)
5. [Layered Architecture and Folder Structure](#5-layered-architecture-and-folder-structure)
6. [Database Design](#6-database-design)
7. [ER Diagram](#7-er-diagram)
8. [Setup Instructions (Fresh Clone)](#8-setup-instructions-fresh-clone)
9. [Running the Application](#9-running-the-application)
10. [Usage Overview](#10-usage-overview)
11. [Testing Instructions](#11-testing-instructions)
12. [Verified Testing Results](#12-verified-testing-results)
13. [Mandatory Demonstration Scenarios (A1 and A2)](#13-mandatory-demonstration-scenarios-a1-and-a2)
14. [Screenshots](#14-screenshots)
15. [Project Assumptions and Limitations](#15-project-assumptions-and-limitations)
16. [Git Sprint History](#16-git-sprint-history)
17. [AI Assistance Disclosure](#17-ai-assistance-disclosure)

---

## 1. Project Overview, Problem Statement, and Objectives

### Overview

The **Data Privacy and Consent Management System** is a menu-driven Python console application built as an individual capstone project for Hexaware. It demonstrates how an organization can track personal data processing using a dual-database architecture:

- **Microsoft SQL Server** stores structured relational records for data principals, processing purposes, data categories, consent history, retention policies, personal data records, and privacy rights requests.
- **MongoDB** stores non-sensitive operational metadata in an `activity_log` collection for auditing and operational reporting.

### Problem Statement

Organizations that collect personal data across multiple business purposes often struggle to keep consent records, data usage, retention limits, and customer rights requests synchronized. Without centralized rules, personal data may be processed after consent expires or is withdrawn, erasure requests may overlook active legal retention obligations, and statutory response deadlines may be missed.

### Objectives

- Register data principals, data categories, processing purposes, purpose-to-category mappings, and retention policies.
- Gate personal data processing and collection behind valid, active, unexpired consent.
- Preserve complete consent history when consent is withdrawn or renewed.
- Manage **Access** and **Erasure** rights requests across their lifecycle with a 30-day deadline, overdue escalation, and legal retention enforcement.
- Provide SQL-backed compliance reports (**R1–R3**) and a MongoDB activity log supporting recent-entry, record-ID, date-range, and operation-count queries.

---

## 2. Functional Requirements (FR1–FR5)

| ID | Requirement | Implemented Capabilities |
| :--- | :--- | :--- |
| **FR1** | **Registration & Reference Data** | Register data principals, data categories, and processing purposes (atomically creating `purpose_data_category` mappings and `retention_policy` rows). List non-erased principals (without exposing emails), processing purposes with mappings/retention, and data categories. |
| **FR2** | **Consent Capture & Processing Check** | Capture consent with a future UTC expiry for a principal and purpose. Verify processing permission before recording personal data; deny processing if no valid active consent exists or the principal is erased. |
| **FR3** | **Consent Withdrawal & History** | Immediately withdraw active consent (`consent_status = 'Withdrawn'`, timestamped in UTC). Renewing consent after withdrawal or expiry creates a new `consent_record` row while preserving all prior rows. |
| **FR4** | **Rights Request Management** | Submit **Access** or **Erasure** requests (`Received`), start processing (`InProgress`), complete allowed requests (`Completed`), reject erasures blocked by active legal retention (`Rejected` with a recorded reason), escalate overdue unresolved requests (`Escalated`), and list requests with optional principal filtering. |
| **FR5** | **Retention Tracking & Reporting** | Track records past their retention window via the `vw_past_retention_records` SQL view (**R3**), alongside consent rate per purpose (**R1**) and requests completed within deadline (**R2**). |

---

## 3. Business Rules (BR1–BR4)

- **BR1 — Purpose-Bound Active Consent:** Personal data processing and collection are permitted only when the data principal is not erased and holds a `consent_record` for that exact `purpose_id` with `consent_status = 'Active'`, `granted_at <= current UTC time`, `expires_at > current UTC time`, and `withdrawn_at IS NULL`.
- **BR2 — Immediate Withdrawal and Preserved History:** Withdrawing consent takes effect immediately so subsequent permission checks raise `ConsentNotPermittedException`. Re-granting consent inserts a new record rather than overwriting historical entries. A filtered unique index (`UX_active_consent`) prevents multiple `'Active'` rows for the same `(principal_id, purpose_id)`.
- **BR3 — 30-Day Rights Request Deadline & Escalation:** SQL Server computes `due_at` as a persisted column (`DATEADD(DAY, 30, requested_at) PERSISTED`). Unresolved `Received` or `InProgress` requests whose `due_at` has passed are transitioned to `Escalated` with `escalated_at` recorded. Escalated requests can still be resolved later while preserving their `escalated_at` timestamp.
- **BR4 — Legal Retention Protection on Erasure:** Before executing an `Erasure` request, the system checks for non-erased `personal_data_record` rows whose linked `retention_policy` has `is_legal_retention = 1` and `DATEADD(DAY, retention_days, collected_at) > current UTC time`. If any exist, the request is persisted as `Rejected` with `rejected_at` and a non-empty `rejection_reason`, no data is erased, and `LegalRetentionException` is raised. Otherwise, personal data values and direct identifiers are set to `NULL` with `erased_at` recorded, past-expiry `'Active'` consents are marked `'Expired'`, remaining active consents are marked `'Withdrawn'`, and the request is marked `Completed`.

---

## 4. Technology Stack

| Layer | Technology | Version / Notes |
| :--- | :--- | :--- |
| Language | Python | 3.13 (verified with Python 3.13.5 in `.venv`) |
| Relational Database | Microsoft SQL Server (MSSQL) | Accessed via ODBC Driver 18 for SQL Server |
| Document Database | MongoDB | Operational activity logging (`activity_log` collection) |
| SQL Driver | `pyodbc` | `5.5.0` (pinned in `requirements.txt`) |
| MongoDB Driver | `pymongo` | `4.20.3` (pinned in `requirements.txt`) |
| Testing | `unittest` | Python standard library (mocked unit tests + live smoke test script) |

---

## 5. Layered Architecture and Folder Structure

The project follows a layered separation of concerns:

```mermaid
flowchart TD
    UI["main/main_module.py\nConsole UI & Input Validation"] --> SVC["dao/privacy_service.py\nAbstract Service Contract"]
    SVC --> IMPL["dao/privacy_service_impl.py\nBusiness Rules & SQL Transactions"]
    IMPL --> DBCONN["util/db_conn_util.py\npyodbc Connection Factory"]
    IMPL --> LOGDAO["dao/activity_log_dao.py\nMongoDB Activity Log DAO"]
    LOGDAO --> MCONN["util/mongo_conn_util.py\npymongo Client Factory"]
    DBCONN --> PROP["util/db_property_util.py\nINI Config Reader"]
    MCONN --> PROP
    IMPL --> EXC["exception/privacy_exceptions.py\nDomain Exception Hierarchy"]
    LOGDAO --> EXC
    UI --> EXC
    DBCONN --> SQL[("Microsoft SQL Server\n8 tables + 1 view")]
    MCONN --> MONGO[("MongoDB\nactivity_log collection")]
```

### Actual Repository Structure

```text
Data_Privacy_and_Consent_Management_System/
├── dao/
│   ├── __init__.py
│   ├── activity_log_dao.py         # MongoDB CRUD, date-range query, and aggregation pipeline
│   ├── privacy_service.py          # Abstract base class (PrivacyService) defining the contract
│   └── privacy_service_impl.py     # Concrete service enforcing FR1–FR5 and BR1–BR4
├── docs/
│   ├── erd.dbml                    # DBML source for the entity-relationship diagram
│   ├── erd.png                     # Rendered ER diagram image
│   └── screenshots/
│       ├── console_menu.png
│       ├── consent_report.png
│       ├── deadline_report.png
│       ├── retention_report.png
│       ├── mongodb_activity_log.png
│       └── unit_tests.png
├── entity/
│   ├── __init__.py
│   ├── consent_record.py           # ConsentRecord entity
│   ├── data_category.py            # DataCategory entity
│   ├── data_principal.py           # DataPrincipal entity
│   ├── personal_data_record.py     # PersonalDataRecord entity
│   ├── processing_purpose.py       # ProcessingPurpose entity
│   ├── purpose_data_category.py    # PurposeDataCategory entity
│   ├── retention_policy.py         # RetentionPolicy entity
│   └── rights_request.py           # RightsRequest entity (due_at supplied by SQL Server)
├── exception/
│   ├── __init__.py
│   └── privacy_exceptions.py       # PrivacyException base class and 10 specialized subclasses
├── main/
│   ├── __init__.py
│   └── main_module.py              # Interactive console application (menu options 0–22)
├── sql/
│   ├── schema.sql                  # Creates database, 8 tables, constraints, and filtered indexes
│   ├── sample_data.sql             # Transactional demo seed data (relative UTC timestamps)
│   └── reports.sql                 # Reports R1, R2, view vw_past_retention_records, and R3
├── tests/
│   ├── __init__.py
│   ├── integration_smoke.py        # Optional live smoke test using isolated temp databases
│   ├── test_activity_log_dao.py    # 7 mocked unit tests for ActivityLogDAO
│   ├── test_main_module.py         # 6 mocked unit tests for MainModule
│   └── test_privacy_service.py     # 24 mocked unit tests for PrivacyServiceImpl
├── util/
│   ├── __init__.py
│   ├── db_conn_util.py             # SQL Server connection helper
│   ├── db_property_util.py         # Validates and reads config.ini sections
│   └── mongo_conn_util.py          # MongoDB client, database, and collection helpers
├── .gitignore                      # Ignores .venv/, __pycache__/, config.ini, .env, etc.
├── config.example.ini              # Safe configuration template tracked in Git
├── README.md
└── requirements.txt                # pyodbc==5.5.0, pymongo==4.20.3
```

---

## 6. Database Design

### Microsoft SQL Server Tables (`sql/schema.sql`)

The relational database `Data_Privacy_and_Consent_Management_System` contains eight normalized tables:

| # | Table Name | Primary Key | Responsibilities & Key Constraints |
| :-: | :--- | :--- | :--- |
| 1 | `data_principal` | `principal_id` | Stores registered individuals (`full_name`, `email`, `registered_at`, `erased_at`). Enforces that non-erased rows have non-null name/email and erased rows have both nulled out. Filtered unique index `UX_data_principal_email` ensures email uniqueness among non-erased rows. |
| 2 | `processing_purpose` | `purpose_id` | Defines unique purposes for processing personal data (`purpose_name`, `description`). |
| 3 | `data_category` | `category_id` | Defines unique categories of personal data (`category_name`, `description`). |
| 4 | `purpose_data_category` | `(purpose_id, category_id)` | Junction table mapping each processing purpose to the data categories it is allowed to collect. |
| 5 | `consent_record` | `consent_id` | Tracks consent lifecycle (`Active`, `Withdrawn`, `Expired`) with `granted_at`, `expires_at`, and `withdrawn_at`. Enforces `expires_at > granted_at` and withdrawal timestamp consistency. Filtered unique index `UX_active_consent` allows at most one `'Active'` row per `(principal_id, purpose_id)`. |
| 6 | `rights_request` | `request_id` | Tracks `Access` and `Erasure` requests across `Received`, `InProgress`, `Completed`, `Rejected`, and `Escalated`. Computes `due_at` as `DATEADD(DAY, 30, requested_at) PERSISTED`. Enforces non-empty `rejection_reason` for `Rejected` rows, valid timestamps, and `escalated_at > due_at`. |
| 7 | `retention_policy` | `policy_id` | One-to-one policy per `purpose_id` (`UNIQUE`) storing `retention_days` (`> 0`), `is_legal_retention`, and required `legal_reason` when legal retention is enabled. |
| 8 | `personal_data_record` | `record_id` | Stores personal data values tied to `data_principal`, `purpose_data_category`, and `retention_policy`. Enforces that `data_value` is non-null when active and `NULL` when `erased_at` is set. |

### SQL View and Reports (`sql/reports.sql`)

- **`vw_past_retention_records`** — Returns non-erased personal data records where `DATEADD(DAY, retention_days, collected_at) <= SYSUTCDATETIME()`, joined with purpose, category, and retention metadata.
- **R1 (Consent Rate per Purpose)** — Counts distinct non-erased principals holding valid active unexpired consent per purpose, divided by total non-erased principals.
- **R2 (Requests Completed Within Deadline)** — Lists rights requests with `request_status = 'Completed'` and `completed_at <= due_at`.
- **R3 (Records Past Their Retention Period)** — Queries `vw_past_retention_records` ordered by `retention_end_at`.

### Sample Dataset (`sql/sample_data.sql`)

Wrapped in a transaction with an emptiness guard (`THROW 50001` if any table already has rows), the seed script inserts **5** data principals (IDs `1–5`), **5** processing purposes (`Marketing`, `Billing`, `Customer Support`, `Order Fulfilment`, `Account Management`), **5** data categories, **10** purpose-category mappings, **5** retention policies (`Billing` is flagged `is_legal_retention = 1` with `365` days for demonstration), **15** consent records, **15** personal data records, and **15** rights requests. All timestamps are computed relative to `SYSUTCDATETIME()`.

### MongoDB `activity_log` Collection

Default configuration targets database `data_privacy_db` and collection `activity_log`. Each document inserted by `ActivityLogDAO.log_activity()` has the structure:

```json
{
  "operation_name": "report_consent_rate",
  "record_id": null,
  "performed_by": "PrivacyOfficer:ReportCheck",
  "timestamp": "ISODate (UTC)",
  "details": {
    "report": "R1",
    "count": 5
  }
}
```

- Stores **only non-sensitive operational metadata** (entity name, IDs, statuses, counts, and flags). Personal names, emails, and `data_value` strings are never written to MongoDB.
- Supports four read/analytics methods: recent entries (newest first with configurable limit), lookup by `record_id`, UTC date-range query (`start_at <= timestamp < end_at`), and aggregation counts grouped by `operation_name`.

---

## 7. ER Diagram

![Entity-Relationship Diagram](docs/erd.png)

*Editable DBML source:* [docs/erd.dbml](docs/erd.dbml)

---

## 8. Setup Instructions (Fresh Clone)

### Prerequisites

- **Python 3.13**
- **Microsoft SQL Server** (local instance running) and SQL Server Management Studio (**SSMS**)
- **MongoDB** (local instance running on port `27017`; MongoDB Compass optional for visual inspection)
- **ODBC Driver 18 for SQL Server**

### 1. Clone the Repository

```powershell
git clone https://github.com/Priya-2909/Data_Privacy_and_Consent_Management_System.git
cd Data_Privacy_and_Consent_Management_System
```

### 2. Create the Virtual Environment and Install Dependencies

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\pip.exe install -r requirements.txt
```

### 3. Configure `config.ini`

`config.ini` is excluded by `.gitignore` so local settings are never committed. If you do not already have a local `config.ini`, copy the template:

```powershell
Copy-Item config.example.ini config.ini
```

Default contents of [config.example.ini](config.example.ini):

```ini
[sqlserver]
driver = ODBC Driver 18 for SQL Server
server = localhost
database = Data_Privacy_and_Consent_Management_System
trusted_connection = yes
encrypt = yes
trust_server_certificate = yes

[mongodb]
uri = mongodb://127.0.0.1:27017/
database = data_privacy_db
collection = activity_log
```

**Configuration settings explained:**

- **SQL Server Windows Authentication (`trusted_connection = yes`):** Connects using your currently signed-in Windows account instead of storing a username and password in `config.ini`. Update `server` if your SQL Server uses a named instance (for example, `localhost\SQLEXPRESS`).
- **Encryption flags (`encrypt = yes`, `trust_server_certificate = yes`):** ODBC Driver 18 enables encryption by default. `trust_server_certificate = yes` trusts the local self-signed SQL Server certificate and is intended **for local development only**.
- **MongoDB URI (`uri = mongodb://127.0.0.1:27017/`):** Points to the local MongoDB service. `database` and `collection` define where activity logs are written and queried.

### 4. Initialize the SQL Server Database (in Exact Order)

Open **SSMS**, connect to your local SQL Server instance, and execute the following three scripts **in this exact order** on a fresh database environment:

1. `sql/schema.sql` — Creates the `Data_Privacy_and_Consent_Management_System` database, all 8 tables, constraints, and filtered indexes.
2. `sql/sample_data.sql` — Populates the empty tables with demonstration data (uses relative UTC dates).
3. `sql/reports.sql` — Creates the `vw_past_retention_records` view and executes baseline reports **R1**, **R2**, and **R3**.

> **Note on MongoDB Initialization:** You do **not** need to pre-create the MongoDB database or collection manually. MongoDB creates `data_privacy_db` and the `activity_log` collection automatically when the application inserts its first activity log document.

---

## 9. Running the Application

From the repository root, launch the console application using the virtual environment interpreter:

```powershell
.\.venv\Scripts\python.exe -m main.main_module
```

---

## 10. Usage Overview

On startup, the application prompts for a non-empty **actor identifier** (for example, `PrivacyOfficer` or `Customer:1`). This identifier is recorded in MongoDB's `performed_by` field for activity auditing — it is **not** user authentication.

After entering the actor identifier, the console presents **22 grouped operations** plus Exit (`0`):

| Group | Options | Purpose |
| :--- | :--- | :--- |
| **Registration & Reference Data** | `1–6` | Register data principals (`1`), data categories (`2`), and processing purposes with category mappings and retention policies (`3`); list active data principals (`4`), processing purposes (`5`), and data categories (`6`). |
| **Consent & Personal Data** | `7–10` | Capture consent with a UTC expiry in `YYYY-MM-DD HH:MM` format (`7`), withdraw active consent (`8`), check whether processing is permitted (`9`), and record personal data after validating mapping, retention policy, and active consent (`10`). |
| **Rights Request Management** | `11–15` | Submit `Access` or `Erasure` requests (`11`), start a `Received` request (`12`), complete an `InProgress` or `Escalated` request (`13`), escalate all overdue requests (`14`), and list rights requests with optional principal ID filtering (`15`). |
| **Reports** | `16–18` | Run **R1** Consent rate per purpose (`16`), **R2** Requests completed within the deadline (`17`), and **R3** Records past their retention period (`18`). |
| **MongoDB Activity Logs** | `19–22` | View recent logs (default limit `20`) (`19`), search by `record_id` (`20`), search by UTC date range (`start_at <= timestamp < end_at`) (`21`), and count activities grouped by operation type (`22`). |
| **Exit** | `0` | Exit the application cleanly (`Ctrl+C` and `EOF` are also handled gracefully). |

---

## 11. Testing Instructions

Run the complete unit test suite with bytecode generation disabled (`-B`) and verbose output (`-v`):

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_*.py" -v
```

### Optional Live Integration Smoke Test

To verify end-to-end behavior against running local SQL Server and MongoDB instances without touching the main database:

```powershell
.\.venv\Scripts\python.exe -B -m tests.integration_smoke
```

> **Important:** `tests/integration_smoke.py` creates **uniquely named isolated test databases** using a UUID suffix — `Data_Privacy_Smoke_<uuid>` in SQL Server and `data_privacy_smoke_<uuid>` in MongoDB — applies `sql/schema.sql` to the temporary SQL database, writes a temporary INI config file (deleted in `finally`), and **retains the generated test databases for inspection**. Make sure `config.ini` exists and both SQL Server and MongoDB are running locally before executing this command.

---

## 12. Verified Testing Results

### Unit Test Suite (Mocked Databases)

The unit tests mock external SQL Server and MongoDB connections (`unittest.mock`) so they run fast, deterministically, and without requiring live database services:

- **Result:** **37 unit tests passed, 0 failures, 0 errors** (verified in `docs/screenshots/unit_tests.png` and re-run locally during documentation verification).
- **Breakdown by test module:**
  - `tests/test_activity_log_dao.py` — **7** tests (document shape, input validation, limit/sort behavior, `record_id` filter, UTC date-range normalization, aggregation pipeline, error wrapping & client cleanup).
  - `tests/test_main_module.py` — **6** tests (invalid menu choices, blank/invalid input rejection, category list/yes-no/legal-reason validation, invalid/reversed UTC date ranges, friendly exception display, clean exit/EOF handling).
  - `tests/test_privacy_service.py` — **24** tests (FR1–FR5, BR1–BR4, boundary equality on deadline, invalid status transitions, rollback on erasure failure, partial MongoDB log failure reporting, report queries R1–R3, nonexistent entity handling, input validation).

### Live Integration Smoke Suite (Isolated Test Databases)

**7 live integration scenarios passed** against isolated temporary SQL Server and MongoDB databases:

1. **Scenario 1:** Registration of principals, data category, and two processing purposes with category mappings and retention policies.
2. **Scenario 2:** BR1/BR2 consent capture, processing permission check, personal data recording, immediate withdrawal, denied processing after withdrawal, and renewal preserving history.
3. **Scenario 3:** BR4 refused erasure due to active legal retention (`Rejected` status, timestamp, and reason persisted; data preserved).
4. **Scenario 4:** Allowed erasure for a second principal (direct identifiers and data values nulled, active consent withdrawn, request `Completed`).
5. **Scenario 5:** BR3 overdue request escalation and subsequent `Access` completion preserving `escalated_at`.
6. **Scenario 6:** Multi-table SQL transaction rollback when registering a processing purpose with an invalid category ID.
7. **Scenario 7:** MongoDB activity log verification (recent logs, record-ID lookup, UTC date-range filter, operation counts, document count check, and verification that no sensitive sample values leaked into logs).

---

## 13. Mandatory Demonstration Scenarios (A1 and A2)

> **Caution:** Scenarios **A1** and **A2** modify database state (withdrawing consent and inserting a rights request). Run them on a **separate demo database copy** or **after** collecting your baseline reports (**R1**, **R2**, **R3**).

### A1 — Consent Withdrawal & Processing Denial (Sample Principal 1, Marketing)

In the freshly seeded sample database, principal `1` holds an active `Marketing` (purpose `1`) consent.

1. Launch the app (`.\.venv\Scripts\python.exe -m main.main_module`) and enter an actor identifier.
2. Select **`9` (Check processing permission)** → Principal ID: `1`, Purpose ID: `1`.  
   - *Expected result:* Processing **IS** permitted.
3. Select **`8` (Withdraw consent)** → Principal ID: `1`, Purpose ID: `1`.  
   - *Expected result:* Active consent is withdrawn immediately.
4. Select **`9` (Check processing permission)** again → Principal ID: `1`, Purpose ID: `1`.  
   - *Expected result:* Denied with `[Consent Required] No active valid consent found for principal ID 1 and purpose ID 1.`

### A2 — Erasure Request Blocked by Legal Retention (Sample Principal 1)

In the freshly seeded sample database, principal `1` has a `Billing` (purpose `2`) personal data record subject to an active legal retention policy (`is_legal_retention = 1`, `retention_days = 365`).

1. Select **`11` (Submit rights request)** → Principal ID: `1`, Request type: `Erasure`. Note the generated `request_id`.
2. Select **`12` (Start rights request)** → Enter that `request_id`.  
   - *Expected result:* Request status transitions to `InProgress`.
3. Select **`13` (Complete rights request)** → Enter that `request_id`.  
   - *Expected result:* Blocked with `[Legal Retention] Erasure request ID <id> for principal ID 1 was rejected due to active legal retention.`
4. Select **`15` (List rights requests)** → Filter by Principal ID: `1`.  
   - *Expected result:* The request is persisted with `request_status = Rejected`, a non-null `rejected_at` timestamp, and the recorded `rejection_reason`.

---

## 14. Screenshots

### Console Main Menu
![Console Main Menu](docs/screenshots/console_menu.png)

### R1 — Consent Rate per Purpose Report
![Consent Rate Report](docs/screenshots/consent_report.png)

### R2 — Rights Requests Completed Within Deadline Report
![Deadline Report](docs/screenshots/deadline_report.png)

### R3 — Records Past Their Retention Period Report
![Retention Report](docs/screenshots/retention_report.png)

### MongoDB `activity_log` Collection (MongoDB Compass)
![MongoDB Activity Log](docs/screenshots/mongodb_activity_log.png)

### Unit Test Execution (37 Passed)
![Unit Tests](docs/screenshots/unit_tests.png)

---

## 15. Project Assumptions and Limitations

- **Demonstration retention durations:** Retention periods in `sql/sample_data.sql` (for example, 90, 180, and 365 days) are illustrative values for capstone demonstration and do **not** represent actual statutory requirements.
- **Actor identification is not authentication:** The `performed_by` prompt records a self-declared label for activity logging only. There is no login, password verification, or role-based access control.
- **Consent expiry and renewal assumptions:** Consent validity is checked dynamically against the current UTC time (`expires_at > now`). Expired rows remain labeled `'Active'` until a subsequent withdrawal, renewal after expiry, or erasure updates them; there is no background expiry scheduler. Renewing consent creates a new record to preserve history.
- **Consent rate denominator:** Report **R1** calculates `consent_rate_percentage` using only **registered, non-erased principals** (`WHERE erased_at IS NULL`) as the denominator.
- **30-day rights-request deadline & escalation trigger:** The deadline is fixed at 30 days via a SQL Server persisted computed column (`due_at`). Overdue escalation happens lazily when applicable service operations run (`start_rights_request`, `complete_rights_request`, `escalate_overdue_requests`, `list_rights_requests`), not via a background timer.
- **Erasure semantics:** Completing an allowed erasure sets direct identifiers (`full_name`, `email`) and `personal_data_record.data_value` to `NULL` while preserving minimal tracking rows (IDs, timestamps, consent statuses, and rights-request history). This application does **not** claim guaranteed anonymization (for example, indirect re-identification risk or external backups are outside scope).
- **UTC timestamps and relative sample dates:** All application and SQL timestamps use UTC (`SYSUTCDATETIME()` / `datetime.now(timezone.utc)`). Sample data dates are calculated relative to the moment `sql/sample_data.sql` is executed, so report row ages depend on when the database was seeded.
- **Non-atomic cross-database writes:** SQL Server transactions and MongoDB activity log inserts do **not** share one atomic distributed transaction. If SQL commits and MongoDB logging fails afterward, the SQL change remains saved and the application raises an honest `ActivityLogException` warning the user not to automatically retry (batch escalations also report confirmed vs. unconfirmed log IDs).
- **Sequential console connection design:** `PrivacyServiceImpl.connection` is a class-level attribute intended for sequential, single-user console execution, **not** concurrent or multi-threaded server usage.
- **Local TLS setting:** `trust_server_certificate = yes` in `config.example.ini` is enabled for **local development only** and should not be used in production deployments.
- **Educational scope:** This project is an educational privacy-management capstone application, **not** a complete GDPR, DPDP, or regulatory compliance solution.

---

## 16. Git Sprint History

| Commit | Date | Tag | Summary |
| :--- | :--- | :--- | :--- |
| `a95659b` | 2026-12-30 | — | Initialize project structure, `.gitignore`, preliminary `README.md`, and `requirements.txt`. |
| `83f3413` | 2027-01-02 | `sprint-1` | Complete Sprint 1: database schema, sample data, SQL reports (`R1–R3`), ER diagram (`docs/erd.dbml`, `docs/erd.png`), and 8 entity classes. |
| `a0065e8` | 2027-01-02 | `sprint-2` | Complete Sprint 2: `config.example.ini`, DB/MongoDB utilities, custom exceptions, `PrivacyService`, `PrivacyServiceImpl`, `ActivityLogDAO`, and live `tests/integration_smoke.py`. |
| *Sprint 3* | 2027-01-02 | `sprint-3` (designated) | Complete Sprint 3: console application (`main/main_module.py`), mocked unit test suite (`tests/test_*.py`), verification screenshots (`docs/screenshots/`), and final `README.md`. |

---

## 17. AI Assistance Disclosure

- **ChatGPT** was used for requirement analysis, technical guidance, and drafting implementation prompts.
- **Antigravity** was used for incremental implementation, refactoring, and debugging.
- **Developer Verification:** Priya S reviewed the generated code, SQL scripts, documentation, and test outputs and verified the project locally.

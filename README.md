# GRANTHIKA — Advanced Library Automation & Management System

Enterprise institutional Library Management System inspired by NIC e-Granthalaya, built from scratch with **FastAPI**, **SQLAlchemy**, **MySQL 8+**, and a responsive **HTML5 / CSS3 / Vanilla JS / Chart.js** interface.

---

## Architecture & Tech Stack

- **Frontend:** HTML5, CSS3, Vanilla JavaScript, Fetch API, Chart.js v4, Font Awesome 6
- **Backend:** Python 3.12+, FastAPI, SQLAlchemy 2.x, Alembic, Pydantic v2, PyJWT, bcrypt
- **Database:** MySQL 8+ (34+ normalized tables, foreign keys, unique constraints, indexes, transactions)
- **Reporting & Automation:** Pandas, OpenPyXL, ReportLab (PDF), `qrcode`, `python-barcode` (Code128), SMTP Email

---

## Quick Start & Installation

### 1. MySQL 8+ Database Setup
Create the database, user, schema, and demo institutional seed data:

```sql
CREATE DATABASE IF NOT EXISTS smart_e_granthalaya CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'granthalaya_user'@'localhost' IDENTIFIED BY 'YourStrongPassword!';
GRANT ALL PRIVILEGES ON smart_e_granthalaya.* TO 'granthalaya_user'@'localhost';
FLUSH PRIVILEGES;
```

Import the schema and seed data:
```powershell
& "C:\Program Files\MySQL\MySQL Server 26.7\bin\mysql.exe" -u granthalaya_user -p smart_e_granthalaya < database\schema.sql
& "C:\Program Files\MySQL\MySQL Server 26.7\bin\mysql.exe" -u granthalaya_user -p smart_e_granthalaya < database\seed.sql
```

### 2. Environment Configuration
Copy `backend\.env.example` to `backend\.env` and set your MySQL credentials and JWT secret:
```powershell
Copy-Item backend\.env.example backend\.env
```
Update `DB_USER`, `DB_PASSWORD`, `DB_NAME`, and `JWT_SECRET_KEY` inside `backend\.env`.

### 3. Python Virtual Environment & Dependencies
```powershell
python -m venv backend\.venv
backend\.venv\Scripts\pip.exe install -r backend\requirements.txt
```

### 4. Start the Application Server
FastAPI serves both the REST API (`/api/*`) and the complete Frontend UI (`/`):
```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```

- **Landing & Gateway:** http://127.0.0.1:8000/
- **Public OPAC (No Login):** http://127.0.0.1:8000/opac.html
- **Sign In / Registration:** http://127.0.0.1:8000/login.html
- **Interactive Swagger API Docs:** http://127.0.0.1:8000/docs

---

## Demo Accounts (Seed Data)

| Role | Username | Password | Portal |
|---|---|---|---|
| Super Admin | `superadmin` | `Admin@123` | `/admin/index.html` |
| Library Admin | `libadmin` | `LibAdmin@123` | `/admin/index.html` |
| Librarian | `librarian` | `Librarian@123` | `/librarian/index.html` |
| Assistant Librarian | `assistant` | `Assist@123` | `/librarian/index.html` |
| Faculty | `faculty1` | `Faculty@123` | `/faculty/index.html` |
| Student | `student1` | `Student@123` | `/student/index.html` |
| Guest User | `guest1` | `Guest@123` | `/opac.html` |

---

## Running Tests

```powershell
# Full API end-to-end test suite
backend\.venv\Scripts\pytest.exe -v tests\test_api_e2e.py

# Run against live MySQL test database
$env:TEST_DATABASE_URL="mysql+pymysql://granthalaya_user:YourStrongPassword!@127.0.0.1:3306/smart_e_granthalaya_test?charset=utf8mb4"
backend\.venv\Scripts\pytest.exe -v tests\test_api_e2e.py

# Verify MySQL connectivity & tables
backend\.venv\Scripts\python.exe tests\test_mysql_connection.py
```

---

## Documentation
- [Deployment, Backup & SMTP Guide](docs/DEPLOYMENT_GUIDE.md)
- [Development Status](DEVELOPMENT_STATUS.md)

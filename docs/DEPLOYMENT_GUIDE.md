# GRANTHIKA — Deployment, Migration & Backup Guide

## 1. Database Migrations (Alembic)
From the `backend/` directory with `.env` configured:
```powershell
.\.venv\Scripts\alembic.exe revision --autogenerate -m "schema_sync"
.\.venv\Scripts\alembic.exe upgrade head
```

## 2. Production Startup
Run behind Nginx / IIS / reverse proxy with multiple workers and `APP_DEBUG=false`:
```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000 --workers 4
```

## 3. SMTP Email Configuration
In `backend/.env`:
```env
SMTP_ENABLED=true
SMTP_HOST=smtp.institution.edu
SMTP_PORT=587
SMTP_USE_TLS=true
SMTP_USERNAME=library-alerts@institution.edu
SMTP_PASSWORD=YOUR_APP_PASSWORD
SMTP_FROM_EMAIL=library-alerts@institution.edu
```

## 4. MySQL Backup & Restore
### Daily Automated Backup (`mysqldump`)
```powershell
& "C:\Program Files\MySQL\MySQL Server 26.7\bin\mysqldump.exe" -u granthalaya_user -p --single-transaction --routines --triggers smart_e_granthalaya > backup_granthalaya.sql
```
### Restore
```powershell
& "C:\Program Files\MySQL\MySQL Server 26.7\bin\mysql.exe" -u granthalaya_user -p smart_e_granthalaya < backup_granthalaya.sql
```

## 5. Key API Endpoints Overview
- `POST /api/auth/login`, `/register`, `/forgot-password`, `/reset-password`, `GET /api/auth/me`
- `GET /api/opac/highlights`, `/api/opac/search`, `/api/opac/books/{id}` (Public)
- `GET/POST/PUT/DELETE /api/books`, `POST /api/books/{id}/copies`, `/api/books/{id}/cover`
- `GET/POST /api/members`, `POST /api/members/import`, `GET /api/members/{id}/card`, `/card/pdf`
- `POST /api/circulation/issue`, `/return`, `/renew`, `GET/POST /api/circulation/reservations`
- `GET /api/fines`, `POST /api/fines/{id}/pay`, `/waive`, `GET /api/fines/payments/{id}/receipt/pdf`
- `GET/POST /api/acquisitions/*` (requests, decisions, orders, receive, accession, invoices)
- `GET/POST /api/serials`, `POST /api/serials/{id}/issues`
- `GET/POST /api/digital`, `GET /api/digital/{id}/download`
- `GET /api/inventory/barcode/scan/{code}`, `GET/POST /api/inventory/verifications`
- `GET /api/reports/dashboard`, `GET /api/reports/{report_type}?export_format=pdf|excel|csv|json`
- `GET/POST/PUT /api/admin/users`, `/roles`, `/audit-logs`, `/settings`

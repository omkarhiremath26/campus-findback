# findback. — Smart Campus Lost & Found Matchmaking System

> **"Lost something? Let's bring it back."**

**findback.** is a relational DBMS-driven web application built with **Python (Flask)** and **MariaDB / MySQL**. It helps college students report lost and found belongings, automatically discover potential matches through SQL tag-comparison queries, verify ownership privately via a question-and-answer workflow, and coordinate physical handovers before marking cases resolved.

---

## Core Features

- **Student Authentication & Session Security**
  - Registration and login with server-side validation, duplicate college email prevention, Werkzeug password hashing, and session-protected dashboard routes.
- **Lost & Found Journal**
  - Clean **Campus Editorial / Finder's Journal** interface with search, category filters, normalized keyword tags, and validated image uploads (PNG/JPG/WEBP up to 5 MB stored on disk with file paths in MariaDB).
- **SQL-Based Automatic Matchmaking**
  - Works symmetrically whether a `LOST` or `FOUND` report is filed first.
  - Compares normalized tags via `INNER JOIN` on `ITEM_TAGS`, aggregates shared keywords using `GROUP BY` + `COUNT(DISTINCT ...)`, filters with `HAVING`, and ranks candidates by matching tag count, category match, and date proximity (`ABS(DATEDIFF(...))`).
- **Private Ownership Verification (Q&A)**
  - Only the `LOST` item owner can submit a claim; duplicate `(lost_item_id, found_item_id)` claims and claims on `RESOLVED` items are blocked.
  - Only the finder can send verification questions and manually **Accept** or **Reject** answers (supporting multiple follow-up questions).
- **Backend-Enforced Contact Privacy**
  - Reporter emails and phone numbers are never shown on public listings or unverified claims. Contact details are returned by MariaDB only after `claim_status` becomes `VERIFIED`.
- **Two-Party Handover & Transactional Resolution**
  - Verification does **not** immediately resolve items. Both finder and claimant confirm physical handover; inside an atomic database transaction, the claim transitions to `COMPLETED` and both reports become `RESOLVED` while preserving historical records.

---

## Technology Stack

- **Backend:** Python 3.13, Flask, PyMySQL, Gunicorn, python-dotenv
- **Database:** MariaDB 13 / MySQL 8+ (InnoDB, 3NF normalized schema)
- **Frontend:** HTML5, CSS3 (`Campus Editorial` design tokens), JavaScript, Bootstrap 5 grid utilities, Lucide Icons
- **Typography:** `Berkshire Swash` (brand wordmark only), `Manrope` (headings), `Inter` (body)

---

## Database Architecture (`campus_lost_found`)

The schema in [`schema.sql`](schema.sql) is normalized to **3NF** across five core tables:

1. **`USERS`** — Registered students (`user_id` PK, `email` UNIQUE, `phone_number`, `password_hash`, `created_at`).
2. **`ITEMS`** — `LOST` and `FOUND` reports (`item_id` PK, `user_id` FK, `item_type`, `title`, `description`, `category`, `location`, `item_date`, `image_path`, `status`, `created_at`).
3. **`ITEM_TAGS`** — Atomic lowercase tags with composite primary key `(item_id, tag)` and index `idx_item_tags_tag(tag)` for fast `INNER JOIN` matching.
4. **`CLAIMS`** — Connects `(lost_item_id, found_item_id)` uniquely with lifecycle states `PENDING` → `VERIFICATION_PENDING` → `VERIFIED` → `AWAITING_HANDOVER` → `COMPLETED` (or `REJECTED`).
5. **`VERIFICATION_QUESTIONS`** — Private Q&A records linked to `CLAIMS` with timestamps (`asked_at`, `answered_at`, `reviewed_at`).

### DBMS Concepts Demonstrated
- **DDL:** `DROP`, `CREATE`, `ALTER TABLE ... ADD INDEX`
- **DML:** `INSERT`, `UPDATE`, `DELETE`
- **DQL & Analytics:** `INNER JOIN`, `LEFT JOIN`, `GROUP BY`, `HAVING`, `COUNT(DISTINCT ...)`, `ORDER BY`, correlated subqueries (`NOT EXISTS`, `MAX()`)
- **Integrity & Concurrency:** Primary keys, composite keys, foreign keys (`CASCADE` / `RESTRICT`), `UNIQUE`, `CHECK` constraints, `START TRANSACTION` / `COMMIT` / `ROLLBACK`, `SELECT ... FOR UPDATE`

---

## Project Structure

```text
campus-findback/
├── app.py                     # Flask application, routes, validation, image upload security
├── config.py                  # Environment-based Flask, upload, and DB configuration
├── requirements.txt           # Python dependencies (including gunicorn for deployment)
├── Procfile                   # Production web process command for Render
├── render.yaml                # Render Blueprint deployment configuration
├── schema.sql                 # Complete MariaDB/MySQL DDL schema and indexes
├── seed.sql                   # Sample campus test records
├── .env.example               # Environment variables template
├── database/
│   ├── db_connection.py       # PyMySQL connection, TLS/SSL support, and transaction manager
│   ├── init_cloud_db.py       # Managed cloud DB table initializer
│   ├── matching_queries.sql   # Standalone SQL demonstration queries
│   └── queries.py             # Parameterized read/write queries and transactional workflows
├── templates/                 # Jinja2 templates (base, auth, dashboard, listings, claims, profile)
├── static/
│   ├── css/style.css          # Campus Editorial / Finder's Journal design system
│   └── js/main.js             # Sidebar drawer, live tag preview, image upload preview
├── tests/
│   └── test_findback.py       # Automated Phase 5 end-to-end integration test suite
└── uploads/                   # Uploaded item images (ignored by Git)
```

---

## Local Setup on Windows (Development)

### 1. Create the MariaDB database & app user
```powershell
& "C:\Program Files\MariaDB 13.0\bin\mariadb.exe" -u root -p -e "SOURCE schema.sql; SOURCE seed.sql;"
```
Create a dedicated database user for Flask:
```powershell
& "C:\Program Files\MariaDB 13.0\bin\mariadb.exe" -u root -p -e "CREATE USER IF NOT EXISTS 'findback_user'@'localhost' IDENTIFIED VIA mysql_native_password USING PASSWORD('YourStrongPassword!'); CREATE USER IF NOT EXISTS 'findback_user'@'127.0.0.1' IDENTIFIED VIA mysql_native_password USING PASSWORD('YourStrongPassword!'); GRANT ALL PRIVILEGES ON campus_lost_found.* TO 'findback_user'@'localhost'; GRANT ALL PRIVILEGES ON campus_lost_found.* TO 'findback_user'@'127.0.0.1'; FLUSH PRIVILEGES;"
```

### 2. Set up the Python environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Configure `.env`
```powershell
Copy-Item .env.example .env
```
Edit `.env` with your local `DB_PORT` (e.g., `3303` or `3306`), `DB_USER`, `DB_PASSWORD`, `DB_NAME=campus_lost_found`, and a random `SECRET_KEY`.

### 4. Run the application
```powershell
python app.py
```
Open `http://127.0.0.1:5000` in your browser (or check `http://127.0.0.1:5000/health`).

### 5. Run the automated test suite
```powershell
python tests\test_findback.py
```

---

## Deploying to Production (GitHub + Managed MySQL + Render)

1. **Create a Managed MySQL Database** (e.g., **Aiven for MySQL** free tier, **Railway MySQL**, or **TiDB Cloud**):
   - Copy the host, port, username, password, and database name (e.g., `defaultdb` or `railway`).
2. **Initialize Cloud Tables Once** from your local machine:
   - Temporarily set your `.env` (or PowerShell env vars) to the cloud DB credentials with `DB_SSL=true` and run:
     ```powershell
     python database\init_cloud_db.py
     ```
3. **Push Project to GitHub**:
   - Ensure `.env` and `uploads/*` are **not** committed (`.gitignore` already excludes them).
4. **Deploy Web Service on Render**:
   - Connect your GitHub repository in Render (**New → Web Service** or **Blueprint** using `render.yaml`).
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --threads 4`
   - Set environment variables in Render Dashboard: `FLASK_ENV=production`, `SECRET_KEY`, `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, `DB_SSL=true`, `DB_SSL_VERIFY=false` (or `true` if using system-trusted CAs).
   - *(Note on uploads: Render's free tier uses an ephemeral filesystem, so uploaded images clear on redeploys unless you attach a Render Persistent Disk at `/opt/render/project/src/uploads` or switch to S3/Cloudinary storage.)*

---

## Project Screenshots Checklist

Before final submission, capture screenshots in `docs/screenshots/` for your report:
1. `01_login.png` — Split editorial login page with `findback.` branding
2. `02_dashboard.png` — Overview with live MariaDB KPI cards and match notifications
3. `03_report_item.png` — Report form with live `#tag` chips and image preview
4. `04_sql_matches.png` — Item details page showing ranked SQL tag matches
5. `05_verification_qa.png` — Private finder/claimant Q&A and contact reveal after approval
6. `06_resolved_case.png` — Completed handover and `RESOLVED` campus history

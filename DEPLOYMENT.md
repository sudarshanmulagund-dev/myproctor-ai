# MyProctor AI — Cloud Deployment Guide

This guide details how to deploy **MyProctor AI** to free and production cloud hosting platforms, specifically **Render**, **Koyeb**, and **Railway**.

---

## 🎯 Recommended Free Platform: Render

**Render** is the recommended platform because it natively supports:
- Free Python web services with custom start commands.
- Free managed PostgreSQL database instances.
- Automatic GitHub continuous deployment upon push.
- Built-in HTTPS with zero-configuration SSL.
- Native configuration via `render.yaml` (Blueprint).

---

## 🚀 Option 1: 1-Click Deployment on Render via Blueprint

1. Sign up or log into [Render.com](https://render.com/).
2. Connect your GitHub account (`sudarshanmulagund-dev`).
3. On your Render Dashboard, click **New +** and select **Blueprint**.
4. Select your repository: `myproctor-ai`.
5. Render will automatically detect `render.yaml`:
   - It creates a **Web Service** (`myproctor-ai`) using Python 3.11 and Gunicorn.
   - It provisions a **PostgreSQL Database** (`myproctor-db`) and wires the `DATABASE_URL` environment variable automatically.
6. Click **Apply**.
7. Once the build completes, your application will be live at:
   `https://myproctor-ai-<unique-id>.onrender.com`

---

## 🛠️ Option 2: Manual Web Service Setup on Render

If you prefer to configure manually without blueprints:

### Step 1: Create PostgreSQL Database
1. In Render, click **New +** -> **PostgreSQL**.
2. **Name**: `myproctor-db`
3. **Database**: `myproctor_db`
4. **User**: `myproctor_user`
5. **Plan**: **Free**
6. Click **Create Database**.
7. Copy the **Internal Database URL** (e.g., `postgresql://myproctor_user:...@dpg-...-a/myproctor_db`).

### Step 2: Create Web Service
1. In Render, click **New +** -> **Web Service**.
2. Connect your GitHub repository `sudarshanmulagund-dev/myproctor-ai`.
3. Configure the following parameters:
   - **Name**: `myproctor-ai`
   - **Language**: `Python 3`
   - **Branch**: `main`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120`
   - **Plan**: **Free**
4. Expand **Advanced** -> **Add Environment Variable**:
   - `PYTHON_VERSION`: `3.11.9`
   - `SECRET_KEY`: `<Generate a random 32-character string>`
   - `DATABASE_URL`: `<Paste your Internal Database URL from Step 1>`
   - `FLASK_ENV`: `production`
5. Click **Create Web Service**.

---

## ⚡ Option 3: Koyeb Deployment

1. Register at [Koyeb.com](https://www.koyeb.com/).
2. Click **Create App** and select **GitHub**.
3. Choose the repository `myproctor-ai`.
4. Set Build Type to **Buildpack / Dockerfile** or use Python native.
5. Set the Start Command: `gunicorn wsgi:app --bind 0.0.0.0:8000 --workers 2 --threads 4`
6. Add environment variables:
   - `SECRET_KEY`: `<Your Secret Key>`
   - `DATABASE_URL`: `<Your PostgreSQL connection string>`
7. Deploy.

---

## ⚙️ Environment Variables Reference

| Variable | Description | Required | Default / Example |
| :--- | :--- | :--- | :--- |
| `SECRET_KEY` | Flask session encryption key | **Yes** | `f83a09b...c1` |
| `DATABASE_URL` | PostgreSQL connection string | Recommended | `postgresql://user:pass@host:5432/db` |
| `PORT` | HTTP port provided by hosting platform | Auto | `10000` or `5000` |
| `OAPS_MYSQL_HOST` | MySQL host (if using MySQL instead of PostgreSQL) | No | `localhost` |
| `OAPS_MYSQL_USER` | MySQL user | No | `root` |
| `OAPS_MYSQL_PASSWORD` | MySQL password | No | `password` |
| `OAPS_MYSQL_DATABASE` | MySQL database name | No | `ai_proctoring_system` |
| `MAIL_SERVER` | SMTP host for password reset OTP | Optional | `smtp.gmail.com` |
| `MAIL_PORT` | SMTP port | Optional | `587` |
| `MAIL_USERNAME` | SMTP email address | Optional | `proctor@gmail.com` |
| `MAIL_PASSWORD` | SMTP app password | Optional | `xxxx xxxx xxxx xxxx` |
| `TWILIO_ACCOUNT_SID`| Twilio SID for SMS OTP | Optional | `AC...` |
| `TWILIO_AUTH_TOKEN` | Twilio Auth Token | Optional | `...` |

---

## ⚠️ Free Cloud Hosting Architecture Notes

1. **Client-Side Camera & Audio Inference**:
   - Free cloud hosting instances (such as Render Free 512MB RAM) do not have GPUs, client microphones, or attached webcams.
   - MyProctor AI handles video sampling, resolution downscaling, and voice frequency analysis **directly on the client browser** using the HTML5 Canvas API and Web Audio API. Frames are processed asynchronously, minimizing server CPU load and staying comfortably within free tier memory limits.
2. **Cold Starts (Free Tier Inactivity)**:
   - Free web services on Render spin down after 15 minutes of inactivity. When a user accesses the site after spin down, the first request may take 30–50 seconds while the container initializes. Subsequent requests are instant.
3. **Database Persistence**:
   - Using PostgreSQL (Render free managed DB or Supabase/Neon) guarantees that student registrations, exam questions, and attempts persist indefinitely across app redeployments.

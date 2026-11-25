# MyProctor AI — Online AI Proctoring System

An enterprise-grade, multi-tenant AI Proctoring System designed for educational institutions, universities, and corporate assessment bodies. Built with **Flask**, **SQLAlchemy** (PostgreSQL / MySQL / SQLite), and **OpenCV**, MyProctor AI delivers seamless examination administration, role-based candidate management, and real-time behavioral cheating detection.

---

## 🌟 Key Features

### 1. Student Portal (`/student/*`)
- **Registration & Enrollment**: Branch, semester, USN, and institutional organization-code assignment.
- **Biometric Identity Security**: Mandatory webcam face capture at enrollment and automated biometric face verification at login and exam start.
- **Exam Dashboard**: Separate views for College and Company examinations with live attempt counters, countdown timers, scheduled opening/closing windows, and eligibility status.
- **Interactive Testing Workspace**: Random question palette, instantaneous answer auto-saving, anti-duplicate submission safeguards, and immediate score feedback.
- **Result & Behavior History**: Downloadable attempt reports in PDF and Excel formats with detailed timestamped violation audit trails.

### 2. Multi-Modal AI Proctoring Engine
- **Face Detection & Tracking**: Continuous webcam surveillance using OpenCV Haar Cascades and contour geometry.
- **Biometric Face Verification**: Continuous 1:1 identity verification utilizing Local Binary Patterns Histograms (LBPH) to prevent unauthorized student substitution.
- **Multiple Face Detection**: Detection and logging of secondary individuals in candidate proximity with debounced streak filtering.
- **Eye Gaze & Head Pose Estimation**: Identification of head deviations and gaze diversion without penalizing natural reading habits.
- **Unauthorized Object Detection**: Real-time screening for smartphones, unauthorized tablets, and textbooks.
- **Audio Surveillance**: Browser-side Web Audio API frequency band evaluation (85–3400 Hz) with Signal-to-Noise Ratio (SNR) thresholding.
- **Browser Integrity Guards**: Tab switching detection, fullscreen exit interception, window minimization traps, and violation screenshot logging.
- **Configurable Risk Scoring**: Weighted cumulative cheating scores (0–100 scale) with policy warnings rather than instant false-positive cancellations.

### 3. Institutional Organization Management (`/organization/*`)
- **Isolated Multi-Tenancy**: Colleges and companies maintain exclusive access to their own students, exam catalogs, shortlists, and test results.
- **Exam & Question Authoring**: Customized duration, attempt quotas, scheduling windows, and automated access codes.
- **Candidate Eligibility & Shortlisting**: Spreadsheet (Excel/CSV) bulk uploading for attendance- or credential-based eligibility filtering.
- **Violation Auditing**: Aggregated student activity logs with timestamped violation alerts and behavioral summaries.

### 4. Super Administrator Console (`/admin/*`)
- **Executive Operations Center**: Real-time statistics across registered students, active exams, completed attempts, and institutional tenants.
- **Organization Lifecycle**: Creation, editing, status toggling (active/inactive), and safe cascading deletions.
- **Student & Department Directory**: Folder-based hierarchical categorization by academic branch and semester.
- **Reporting & Analytics**: Comprehensive PDF audit summaries, full institutional gradebook Excel spreadsheets, and visual score distributions.

---

## 🛠️ System Architecture & Technology Stack

| Layer | Technology |
| :--- | :--- |
| **Backend Framework** | Python 3.10+ / Flask 3.1 |
| **ORM & Database** | SQLAlchemy 2.0 (PostgreSQL, MySQL, SQLite) |
| **Production WSGI** | Gunicorn (multi-threaded, asynchronous gevent support) |
| **Computer Vision / AI**| OpenCV (`cv2.face` LBPH, Haar Cascades, Contour Analysis) |
| **Audio Processing** | Client-side Web Audio API + SpeechRecognition fallback |
| **Frontend** | HTML5, Modern CSS (Dark SaaS Theme), Bootstrap 5, JavaScript ES6 |
| **Reporting Engine** | ReportLab (PDF), OpenPyXL, Pandas (Excel) |

---

## 🚀 Local Installation & Development

### 1. Clone & Set Up Virtual Environment
```bash
git clone https://github.com/sudarshanmulagund-dev/myproctor-ai.git
cd myproctor-ai

python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Environment Configuration
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```
Configure your environment variables as needed (database connection, secret key, email/SMS credentials). If no database is configured, the system automatically uses `proctoring.db` (SQLite).

### 3. Start Application
```bash
python app.py
```
Visit `http://127.0.0.1:5000` in your web browser.

---

## 🔐 Default Credentials

| Role | Username / Identifier | Password | Access URL |
| :--- | :--- | :--- | :--- |
| **Super Admin** | `admin` | `admin123` | `/admin-login` |
| **Demo College** | `engg@college.edu` | `engg123` | `/organization-login` |
| **Demo Company** | `tech@company.com` | `tech123` | `/organization-login` |
| **Demo Student** | `CS-S5-001` | `student123` | `/student-login` |

---

## 🌐 Production Cloud Deployment

Detailed step-by-step instructions for deploying to **Render**, **Koyeb**, **Railway**, and self-hosted Linux VPS environments are documented in [DEPLOYMENT.md](file:///c:/Users/Sudarshan/OneDrive/Desktop/ONLINE%20AI%20PROCTORING%20SYSTEM%20-%2011111/DEPLOYMENT.md).

---

## 📄 License
Academic and commercial assessment system under MIT License.


-- ============================================================
-- ONLINE AI PROCTORING SYSTEM - MySQL / PostgreSQL schema
-- Run with:  mysql -u root -p < database.sql
-- ============================================================

CREATE DATABASE IF NOT EXISTS ai_proctoring_system
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE ai_proctoring_system;

-- 1. Admin Table
CREATE TABLE IF NOT EXISTS admin (
  id INT AUTO_INCREMENT PRIMARY KEY,
  username VARCHAR(80) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL
) ENGINE=InnoDB;

-- 2. Organization Table
CREATE TABLE IF NOT EXISTS organization (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(200) NOT NULL,
  org_type VARCHAR(50) NOT NULL DEFAULT 'College',
  code VARCHAR(20) UNIQUE DEFAULT NULL,
  email VARCHAR(120) NOT NULL UNIQUE,
  phone VARCHAR(20) NOT NULL,
  website VARCHAR(255) DEFAULT NULL,
  location VARCHAR(255) DEFAULT NULL,
  hr_contact VARCHAR(120) DEFAULT NULL,
  address TEXT DEFAULT NULL,
  password_hash VARCHAR(255) NOT NULL,
  status VARCHAR(20) DEFAULT 'active',
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 3. Student Table
CREATE TABLE IF NOT EXISTS student (
  id INT AUTO_INCREMENT PRIMARY KEY,
  full_name VARCHAR(120) NOT NULL,
  student_id VARCHAR(30) NOT NULL UNIQUE,
  email VARCHAR(120) NOT NULL UNIQUE,
  phone_number VARCHAR(20) DEFAULT NULL,
  dob VARCHAR(20) DEFAULT NULL,
  course VARCHAR(120) NOT NULL,
  department VARCHAR(120) NOT NULL,
  semester VARCHAR(20) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  face_image MEDIUMTEXT DEFAULT NULL,
  has_face_data TINYINT(1) DEFAULT 0,
  organization_id INT DEFAULT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (organization_id) REFERENCES organization(id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- 4. Exam Table
CREATE TABLE IF NOT EXISTS exam (
  id INT AUTO_INCREMENT PRIMARY KEY,
  title VARCHAR(200) NOT NULL,
  subject VARCHAR(200) DEFAULT '',
  course VARCHAR(120) NOT NULL,
  department VARCHAR(120) NOT NULL,
  semester VARCHAR(20) NOT NULL,
  duration_minutes INT DEFAULT 30,
  description TEXT,
  status VARCHAR(20) DEFAULT 'active',
  exam_code VARCHAR(20) UNIQUE DEFAULT NULL,
  organization_id INT DEFAULT NULL,
  max_attempts INT DEFAULT 3,
  start_date DATETIME DEFAULT NULL,
  end_date DATETIME DEFAULT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (organization_id) REFERENCES organization(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 5. Question Table
CREATE TABLE IF NOT EXISTS question (
  id INT AUTO_INCREMENT PRIMARY KEY,
  exam_id INT NOT NULL,
  text TEXT NOT NULL,
  option_a VARCHAR(500) NOT NULL,
  option_b VARCHAR(500) NOT NULL,
  option_c VARCHAR(500) NOT NULL,
  option_d VARCHAR(500) NOT NULL,
  correct_option VARCHAR(1) NOT NULL,
  marks FLOAT DEFAULT 1.0,
  FOREIGN KEY (exam_id) REFERENCES exam(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 6. Exam Attempt Table
CREATE TABLE IF NOT EXISTS exam_attempt (
  id INT AUTO_INCREMENT PRIMARY KEY,
  student_id INT NOT NULL,
  exam_id INT NOT NULL,
  started_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  submitted_at DATETIME DEFAULT NULL,
  score FLOAT DEFAULT 0,
  percentage FLOAT DEFAULT 0,
  passed TINYINT(1) DEFAULT 0,
  status VARCHAR(20) DEFAULT 'in_progress',
  cheating_score FLOAT DEFAULT 0,
  behaviour_status VARCHAR(30) DEFAULT 'Good',
  warnings INT DEFAULT 0,
  gaze_bad_count INT DEFAULT 0,
  FOREIGN KEY (student_id) REFERENCES student(id) ON DELETE CASCADE,
  FOREIGN KEY (exam_id) REFERENCES exam(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 7. Answer Table
CREATE TABLE IF NOT EXISTS answer (
  id INT AUTO_INCREMENT PRIMARY KEY,
  attempt_id INT NOT NULL,
  question_id INT NOT NULL,
  selected_option VARCHAR(1),
  FOREIGN KEY (attempt_id) REFERENCES exam_attempt(id) ON DELETE CASCADE,
  FOREIGN KEY (question_id) REFERENCES question(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 8. Violation Table
CREATE TABLE IF NOT EXISTS violation (
  id INT AUTO_INCREMENT PRIMARY KEY,
  attempt_id INT NOT NULL,
  violation_type VARCHAR(80) NOT NULL,
  message TEXT NOT NULL,
  severity VARCHAR(20) DEFAULT 'warning',
  weight FLOAT DEFAULT 1,
  timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
  screenshot MEDIUMTEXT DEFAULT NULL,
  FOREIGN KEY (attempt_id) REFERENCES exam_attempt(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 9. Shortlist Table
CREATE TABLE IF NOT EXISTS shortlist (
  id INT AUTO_INCREMENT PRIMARY KEY,
  student_id INT DEFAULT NULL,
  student_usn VARCHAR(50) DEFAULT NULL,
  student_name VARCHAR(200) DEFAULT NULL,
  organization_id INT DEFAULT NULL,
  reason VARCHAR(200) NOT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  created_by VARCHAR(50) DEFAULT NULL,
  FOREIGN KEY (student_id) REFERENCES student(id) ON DELETE CASCADE,
  FOREIGN KEY (organization_id) REFERENCES organization(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 10. OTP Table
CREATE TABLE IF NOT EXISTS otp (
  id INT AUTO_INCREMENT PRIMARY KEY,
  phone_number VARCHAR(80) NOT NULL,
  otp_code VARCHAR(6) NOT NULL,
  user_type VARCHAR(20) NOT NULL,
  user_id INT DEFAULT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  expires_at DATETIME NOT NULL,
  is_used TINYINT(1) DEFAULT 0
) ENGINE=InnoDB;

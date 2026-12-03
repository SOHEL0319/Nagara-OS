-- CIVICFIX AI — EXP11 PHASE 9.2.1-C6
-- INDEPENDENT QUALITY ASSURANCE DATABASE SCHEMA
-- Target Database: c6_qa.sqlite3

PRAGMA foreign_keys = ON;

-- 1. Reviewer Registry Table
-- Namespace separation: C6 Reviewer IDs must be >= 1000 to completely avoid collision with C5 User IDs (1, 2, 3)
CREATE TABLE IF NOT EXISTS c6_reviewers (
    id INTEGER PRIMARY KEY AUTOINCREMENT CHECK(id >= 1000),
    username TEXT UNIQUE NOT NULL CHECK(lower(username) NOT IN ('annotator_user_2', 'annotator_user_3', 'sohelns1786', 'sohel1786')),
    email TEXT UNIQUE NOT NULL CHECK(lower(email) NOT IN ('sohelns1786@gmail.com', 'sohel1786@gmail.com')),
    full_name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'INDEPENDENT_REVIEWER',
    c5_user_id INTEGER UNIQUE CHECK(c5_user_id IS NULL OR c5_user_id NOT IN (2, 3)),
    qualification_notes TEXT,
    is_active INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Task Review Aggregates Table
CREATE TABLE IF NOT EXISTS c6_task_reviews (
    task_id INTEGER PRIMARY KEY,
    candidate_id TEXT NOT NULL,
    reviewer_id INTEGER,
    overall_decision TEXT CHECK(overall_decision IN ('PASS', 'FAIL', 'NEEDS_REVIEW')),
    review_notes TEXT,
    reviewer_signoff TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (reviewer_id) REFERENCES c6_reviewers(id) ON DELETE SET NULL
);

-- 3. Individual Bounding Box Review Table
CREATE TABLE IF NOT EXISTS c6_box_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    candidate_id TEXT NOT NULL,
    box_id TEXT NOT NULL,
    box_index INTEGER NOT NULL,
    reviewer_id INTEGER,
    qa_decision TEXT NOT NULL CHECK(qa_decision IN ('PASS', 'FAIL', 'NEEDS_REVIEW')),
    non_pass_reason TEXT,
    required_correction TEXT,
    final_resolution TEXT,
    reviewer_signoff TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(task_id, box_id),
    FOREIGN KEY (reviewer_id) REFERENCES c6_reviewers(id) ON DELETE SET NULL
);

-- 4. Missed Defects / Omission Findings Table
CREATE TABLE IF NOT EXISTS c6_missed_findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    candidate_id TEXT NOT NULL,
    reviewer_id INTEGER,
    x_percent REAL NOT NULL CHECK(x_percent >= 0 AND x_percent <= 100),
    y_percent REAL NOT NULL CHECK(y_percent >= 0 AND y_percent <= 100),
    width_percent REAL NOT NULL CHECK(width_percent > 0 AND width_percent <= 100),
    height_percent REAL NOT NULL CHECK(height_percent > 0 AND height_percent <= 100),
    label TEXT NOT NULL DEFAULT 'pothole',
    reason TEXT NOT NULL,
    uncertainty_note TEXT,
    evidence_ref TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (reviewer_id) REFERENCES c6_reviewers(id) ON DELETE SET NULL
);

-- 5. Audit Trail Table
CREATE TABLE IF NOT EXISTS c6_audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    action TEXT NOT NULL,
    actor_id INTEGER,
    details_json TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (actor_id) REFERENCES c6_reviewers(id) ON DELETE SET NULL
);

-- Performance Indexes
CREATE INDEX IF NOT EXISTS idx_c6_box_reviews_task ON c6_box_reviews(task_id);
CREATE INDEX IF NOT EXISTS idx_c6_box_reviews_box ON c6_box_reviews(box_id);
CREATE INDEX IF NOT EXISTS idx_c6_missed_task ON c6_missed_findings(task_id);
CREATE INDEX IF NOT EXISTS idx_c6_audit_entity ON c6_audit_log(entity_type, entity_id);

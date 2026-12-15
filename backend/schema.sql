-- =========================================================================
-- ESQUEMA RELACIONAL (schema.sql) - SQLite Compatible
-- =========================================================================

CREATE TABLE IF NOT EXISTS roles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role_id INTEGER NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS user_profiles (
    user_id INTEGER PRIMARY KEY,
    contact_email TEXT UNIQUE,
    phone TEXT,
    birth_date TEXT,
    address TEXT,
    emergency_contact_name TEXT,
    emergency_contact_phone TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS student_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE,
    student_code TEXT NOT NULL UNIQUE,
    program TEXT NOT NULL,
    current_semester INTEGER NOT NULL,
    cumulative_gpa REAL DEFAULT 0.00,
    group_name TEXT,
    curp TEXT,
    tutor_name TEXT,
    phone TEXT,
    emergency_contact TEXT,
    admission_date TEXT,
    enrollment_status TEXT NOT NULL DEFAULT 'active'
        CHECK (enrollment_status IN ('active', 'graduated', 'temporary_leave', 'withdrawn')),
    previous_school TEXT,
    shift TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS employee_profiles (
    user_id INTEGER PRIMARY KEY,
    employee_code TEXT NOT NULL UNIQUE,
    department TEXT,
    job_title TEXT,
    hire_date TEXT,
    employment_status TEXT NOT NULL DEFAULT 'active'
        CHECK (employment_status IN ('active', 'leave', 'inactive')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS teacher_profiles (
    user_id INTEGER PRIMARY KEY,
    specialty TEXT,
    academic_degree TEXT,
    professional_license TEXT,
    FOREIGN KEY (user_id) REFERENCES employee_profiles(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS subjects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    credits INTEGER NOT NULL,
    semester_level INTEGER NOT NULL,
    group_name TEXT
);

CREATE TABLE IF NOT EXISTS subject_unit_configurations (
    subject_id INTEGER NOT NULL,
    semester_period TEXT NOT NULL,
    unit_count INTEGER NOT NULL DEFAULT 4 CHECK (unit_count BETWEEN 1 AND 12),
    PRIMARY KEY (subject_id, semester_period),
    FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS student_grades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    subject_id INTEGER NOT NULL,
    semester_period TEXT NOT NULL,
    unit_1 REAL DEFAULT NULL,
    unit_2 REAL DEFAULT NULL,
    unit_3 REAL DEFAULT NULL,
    unit_4 REAL DEFAULT NULL,
    status TEXT NOT NULL DEFAULT 'Cursando',
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    subject_id INTEGER NOT NULL,
    semester_period TEXT NOT NULL,
    day_of_week TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    room TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    details TEXT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS attendance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    schedule_id INTEGER NOT NULL,
    student_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    status TEXT NOT NULL,
    FOREIGN KEY (schedule_id) REFERENCES schedules(id) ON DELETE CASCADE,
    FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE,
    UNIQUE(schedule_id, student_id, date)
);

CREATE TABLE IF NOT EXISTS portal_state (
    resource TEXT PRIMARY KEY,
    records_json TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS library_books (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    category TEXT NOT NULL,
    year TEXT,
    pages INTEGER,
    summary TEXT NOT NULL,

    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL UNIQUE,
    file_size INTEGER NOT NULL,

    uploaded_by INTEGER NOT NULL,
    uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (uploaded_by) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS exams (
    id TEXT PRIMARY KEY,
    subject_id INTEGER NOT NULL,
    teacher_id INTEGER NOT NULL,
    semester_period TEXT NOT NULL,
    title TEXT NOT NULL,
    instructions TEXT NOT NULL DEFAULT '',
    opens_at TEXT NOT NULL,
    closes_at TEXT NOT NULL,
    duration_minutes INTEGER NOT NULL CHECK (duration_minutes > 0),
    attempts_allowed INTEGER NOT NULL CHECK (attempts_allowed > 0),
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'published')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    published_at TEXT,
    unit_number INTEGER CHECK (unit_number IS NULL OR unit_number BETWEEN 1 AND 12),
    weight_percent REAL CHECK (
        weight_percent IS NULL OR (weight_percent > 0 AND weight_percent <= 100)
    ),
    FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE,
    FOREIGN KEY (teacher_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS exam_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id TEXT NOT NULL,
    position INTEGER NOT NULL,
    question_type TEXT NOT NULL
        CHECK (question_type IN ('multiple_choice', 'true_false', 'open_response')),
    prompt TEXT NOT NULL,
    options_json TEXT NOT NULL,
    correct_index INTEGER NOT NULL CHECK (correct_index >= 0),
    points REAL NOT NULL CHECK (points > 0),
    UNIQUE (exam_id, position),
    FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS exam_attempts (
    id TEXT PRIMARY KEY,
    exam_id TEXT NOT NULL,
    student_id INTEGER NOT NULL,
    attempt_number INTEGER NOT NULL CHECK (attempt_number > 0),
    started_at TEXT NOT NULL,
    submitted_at TEXT,
    status TEXT NOT NULL DEFAULT 'in_progress'
        CHECK (status IN ('in_progress', 'submitted', 'expired')),
    score REAL,
    points_earned REAL,
    total_points REAL,
    UNIQUE (exam_id, student_id, attempt_number),
    FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
    FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS exam_attempt_answers (
    attempt_id TEXT NOT NULL,
    question_id INTEGER NOT NULL,
    answer_index INTEGER NOT NULL CHECK (answer_index >= 0),
    is_correct INTEGER,
    points_awarded REAL NOT NULL DEFAULT 0,
    answered_at TEXT NOT NULL,
    PRIMARY KEY (attempt_id, question_id),
    FOREIGN KEY (attempt_id) REFERENCES exam_attempts(id) ON DELETE CASCADE,
    FOREIGN KEY (question_id) REFERENCES exam_questions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS exam_attempt_open_answers (
    attempt_id TEXT NOT NULL,
    question_id INTEGER NOT NULL,
    answer_text TEXT NOT NULL,
    points_awarded REAL,
    feedback TEXT NOT NULL DEFAULT '',
    answered_at TEXT NOT NULL,
    graded_at TEXT,
    PRIMARY KEY (attempt_id, question_id),
    FOREIGN KEY (attempt_id) REFERENCES exam_attempts(id) ON DELETE CASCADE,
    FOREIGN KEY (question_id) REFERENCES exam_questions(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_exams_teacher
    ON exams (teacher_id, status, opens_at);
CREATE INDEX IF NOT EXISTS idx_exam_attempts_student
    ON exam_attempts (student_id, exam_id, attempt_number);
CREATE INDEX IF NOT EXISTS idx_exam_open_answers_attempt
    ON exam_attempt_open_answers (attempt_id, question_id);

CREATE TABLE IF NOT EXISTS academic_tasks (
    id TEXT PRIMARY KEY,
    subject_id INTEGER NOT NULL,
    teacher_id INTEGER NOT NULL,
    semester_period TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    task_type TEXT NOT NULL CHECK (task_type IN ('pdf', 'quiz')),
    due_at TEXT NOT NULL,
    max_points REAL NOT NULL CHECK (max_points > 0),
    unit_number INTEGER CHECK (unit_number IS NULL OR unit_number BETWEEN 1 AND 12),
    weight_percent REAL CHECK (
        weight_percent IS NULL OR (weight_percent > 0 AND weight_percent <= 100)
    ),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE,
    FOREIGN KEY (teacher_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS academic_task_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    position INTEGER NOT NULL,
    question_type TEXT NOT NULL
        CHECK (question_type IN ('multiple_choice', 'true_false', 'open_response')),
    prompt TEXT NOT NULL,
    options_json TEXT NOT NULL,
    correct_index INTEGER,
    points REAL NOT NULL CHECK (points > 0),
    UNIQUE (task_id, position),
    FOREIGN KEY (task_id) REFERENCES academic_tasks(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS academic_task_submissions (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    student_id INTEGER NOT NULL,
    submitted_at TEXT NOT NULL,
    is_late INTEGER NOT NULL DEFAULT 0 CHECK (is_late IN (0, 1)),
    status TEXT NOT NULL DEFAULT 'pending_review'
        CHECK (status IN ('pending_review', 'graded')),
    score REAL,
    feedback TEXT NOT NULL DEFAULT '',
    original_filename TEXT,
    stored_filename TEXT UNIQUE,
    file_size INTEGER,
    note TEXT NOT NULL DEFAULT '',
    UNIQUE (task_id, student_id),
    FOREIGN KEY (task_id) REFERENCES academic_tasks(id) ON DELETE CASCADE,
    FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS academic_task_answers (
    submission_id TEXT NOT NULL,
    question_id INTEGER NOT NULL,
    answer_index INTEGER,
    answer_text TEXT NOT NULL DEFAULT '',
    is_correct INTEGER,
    points_awarded REAL,
    feedback TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (submission_id, question_id),
    FOREIGN KEY (submission_id) REFERENCES academic_task_submissions(id) ON DELETE CASCADE,
    FOREIGN KEY (question_id) REFERENCES academic_task_questions(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_academic_tasks_teacher
    ON academic_tasks (teacher_id, due_at);
CREATE INDEX IF NOT EXISTS idx_academic_task_submissions_student
    ON academic_task_submissions (student_id, task_id);
CREATE INDEX IF NOT EXISTS idx_academic_task_answers_submission
    ON academic_task_answers (submission_id, question_id);

-- ForensicQuery MySQL schema (FOR06)
-- The backend creates the database, all tables and new columns automatically on start. Reference only.

CREATE DATABASE IF NOT EXISTS forensicquery CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE forensicquery;

CREATE TABLE audit_log (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	case_id INTEGER, 
	actor VARCHAR(100) NOT NULL, 
	action VARCHAR(50) NOT NULL, 
	details LONGTEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	prev_hash VARCHAR(64) NOT NULL, 
	entry_hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (entry_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_audit_log_case_id ON audit_log (case_id);

CREATE TABLE auth_sessions (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	token_hash VARCHAR(64) NOT NULL, 
	created_at DATETIME NOT NULL, 
	expires_at DATETIME NOT NULL, 
	revoked INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (token_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_auth_sessions_user_id ON auth_sessions (user_id);

CREATE TABLE cases (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	case_number VARCHAR(64) NOT NULL, 
	title VARCHAR(255) NOT NULL, 
	description TEXT NOT NULL, 
	created_by VARCHAR(100) NOT NULL, 
	created_at DATETIME NOT NULL, 
	owner_id INTEGER, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE UNIQUE INDEX ix_cases_case_number ON cases (case_number);
CREATE INDEX ix_cases_owner_id ON cases (owner_id);

CREATE TABLE chunk_flags (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	chunk_id INTEGER NOT NULL, 
	document_id INTEGER NOT NULL, 
	case_id INTEGER NOT NULL, 
	severity VARCHAR(10) NOT NULL, 
	reasons TEXT NOT NULL, 
	snippet TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_chunk_flags_document_id ON chunk_flags (document_id);
CREATE INDEX ix_chunk_flags_chunk_id ON chunk_flags (chunk_id);
CREATE INDEX ix_chunk_flags_case_id ON chunk_flags (case_id);

CREATE TABLE contradictions (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	case_id INTEGER NOT NULL, 
	claim_chunk_id INTEGER NOT NULL, 
	claim_file VARCHAR(255) NOT NULL, 
	claim_locator VARCHAR(120) NOT NULL, 
	claim_quote TEXT NOT NULL, 
	evidence_chunk_id INTEGER NOT NULL, 
	evidence_file VARCHAR(255) NOT NULL, 
	evidence_locator VARCHAR(120) NOT NULL, 
	evidence_quote TEXT NOT NULL, 
	explanation TEXT NOT NULL, 
	severity VARCHAR(10) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_contradictions_case_id ON contradictions (case_id);

CREATE TABLE doc_scans (
	document_id INTEGER NOT NULL, 
	case_id INTEGER NOT NULL, 
	flagged_chunks INTEGER NOT NULL, 
	scanned_at DATETIME NOT NULL, 
	PRIMARY KEY (document_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_doc_scans_case_id ON doc_scans (case_id);

CREATE TABLE report_registry (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	code VARCHAR(20) NOT NULL, 
	case_id INTEGER NOT NULL, 
	case_number VARCHAR(64) NOT NULL, 
	case_title VARCHAR(255) NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	size_bytes INTEGER NOT NULL, 
	generated_by VARCHAR(100) NOT NULL, 
	masked INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_report_registry_case_id ON report_registry (case_id);
CREATE INDEX ix_report_registry_sha256 ON report_registry (sha256);
CREATE UNIQUE INDEX ix_report_registry_code ON report_registry (code);

CREATE TABLE users (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	first_name VARCHAR(80) NOT NULL, 
	last_name VARCHAR(80) NOT NULL, 
	email VARCHAR(254) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	country VARCHAR(80) NOT NULL, 
	state VARCHAR(80) NOT NULL, 
	city VARCHAR(80) NOT NULL, 
	created_at DATETIME NOT NULL, 
	last_login_at DATETIME, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE UNIQUE INDEX ix_users_email ON users (email);

CREATE TABLE documents (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	case_id INTEGER NOT NULL, 
	filename VARCHAR(255) NOT NULL, 
	doc_type VARCHAR(50) NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	size_bytes BIGINT NOT NULL, 
	storage_path VARCHAR(500) NOT NULL, 
	uploaded_by VARCHAR(100) NOT NULL, 
	uploaded_at DATETIME NOT NULL, 
	num_chunks INTEGER NOT NULL, 
	last_verified_at DATETIME, 
	last_verify_ok INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(case_id) REFERENCES cases (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_documents_sha256 ON documents (sha256);
CREATE INDEX ix_documents_case_id ON documents (case_id);

CREATE TABLE chunks (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	document_id INTEGER NOT NULL, 
	case_id INTEGER NOT NULL, 
	chunk_index INTEGER NOT NULL, 
	locator VARCHAR(120) NOT NULL, 
	text LONGTEXT NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(document_id) REFERENCES documents (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_chunks_document_id ON chunks (document_id);
CREATE INDEX ix_chunks_case_id ON chunks (case_id);


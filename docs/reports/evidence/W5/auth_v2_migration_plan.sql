-- Preview only: no connection, no DDL executed.
CREATE TABLE auth_sessions (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	credentials_version INTEGER NOT NULL, 
	created_at_utc VARCHAR(40) NOT NULL, 
	expires_at_utc VARCHAR(40) NOT NULL, 
	revoked_at_utc VARCHAR(40), 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE auth_user_state (
	user_id VARCHAR(36) NOT NULL, 
	verified_email VARCHAR(254), 
	email_verified_at_utc VARCHAR(40), 
	credentials_version INTEGER NOT NULL, 
	updated_at_utc VARCHAR(40) NOT NULL, 
	PRIMARY KEY (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE auth_tokens (
	token_hash VARCHAR(64) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	purpose VARCHAR(24) NOT NULL, 
	session_id VARCHAR(36), 
	email_snapshot VARCHAR(254), 
	credentials_version INTEGER NOT NULL, 
	created_at_utc VARCHAR(40) NOT NULL, 
	expires_at_utc VARCHAR(40) NOT NULL, 
	consumed_at_utc VARCHAR(40), 
	replacement_hash VARCHAR(64), 
	delivery_status VARCHAR(24) NOT NULL, 
	PRIMARY KEY (token_hash), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(session_id) REFERENCES auth_sessions (id)
);

CREATE INDEX ix_auth_sessions_user_id ON auth_sessions (user_id);

CREATE INDEX ix_auth_challenge_window ON auth_tokens (user_id, purpose, created_at_utc);

CREATE INDEX ix_auth_tokens_session_id ON auth_tokens (session_id);

CREATE INDEX ix_auth_tokens_user_id ON auth_tokens (user_id);

INSERT INTO schema_migrations (version, checksum, applied_at_utc) VALUES (2, '2c4af6934b578506f61b78fc3fdb5c67c254e961dcf0e9dc72be4c36b40cc5b9', :applied_at_utc); -- only when version 2 is absent

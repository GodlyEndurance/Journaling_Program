-- 02-user-db-schema.sql
-- Schema for UserDatabaseAdapter (backend/Security/Database.py).
-- Mirrors User.py's persisted fields: username, email, userID, and (hashed)
-- security-question answers set up via HelpDesk.setupSecurityQuestions.
--
-- IMPORTANT: the user's private key passphrase (User.privateKey) is NEVER
-- stored here, or anywhere -- that is the entire point of the zero-knowledge
-- design in KeyManager/Cypher. Only a login password hash belongs here, and
-- it must be hashed by the application (e.g. Argon2id) before being passed
-- to this table; this schema does not do any hashing itself.

\c user_db

CREATE TABLE users (
    user_id         TEXT PRIMARY KEY,
    username        TEXT NOT NULL,
    email           TEXT NOT NULL UNIQUE,
    password_hash   TEXT,                           -- hashed login credential; NOT the private key passphrase
    encrypt_choice  BOOLEAN NOT NULL DEFAULT true,   -- whether this user's journal entries get encrypted
                                                      -- (see User.py/EncryptionManager.Encrypt -- encrypt()
                                                      -- refuses when false; decrypt() persists content back
                                                      -- to plaintext_data when false, read-only when true)
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per security question set up via HelpDesk.setupSecurityQuestions.
-- salt/answer_hash mirror User.setSecurityAnswerHash(question, salt, answerHash)
-- exactly -- plaintext answers are never computed or stored past the hashing step.
CREATE TABLE security_questions (
    user_id      TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    question     TEXT NOT NULL,
    salt         BYTEA NOT NULL,
    answer_hash  BYTEA NOT NULL,
    PRIMARY KEY (user_id, question)
);

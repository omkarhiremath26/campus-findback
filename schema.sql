
-- ============================================================================
-- FINDBACK - Smart Campus Lost & Found Matchmaking System
-- File: schema.sql
-- Database: campus_lost_found
-- DBMS: MariaDB
-- Purpose: Creates normalized database tables, constraints, triggers and indexes.
-- ============================================================================

-- ============================================================================
-- 1. DROP AND CREATE DATABASE
-- ============================================================================

DROP DATABASE IF EXISTS campus_lost_found;

CREATE DATABASE campus_lost_found
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE campus_lost_found;


-- ============================================================================
-- 2. USERS
-- Stores registered college students.
-- ============================================================================

CREATE TABLE USERS (
    user_id       INT UNSIGNED AUTO_INCREMENT,
    name          VARCHAR(100) NOT NULL,
    email         VARCHAR(150) NOT NULL,
    phone_number  VARCHAR(20) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT pk_users PRIMARY KEY (user_id),
    CONSTRAINT uq_users_email UNIQUE (email),
    CONSTRAINT chk_users_name CHECK (CHAR_LENGTH(TRIM(name)) >= 2),
    CONSTRAINT chk_users_email CHECK (email LIKE '%_@_%._%')
) ENGINE=InnoDB;


-- ============================================================================
-- 3. ITEMS
-- Stores LOST and FOUND reports.
-- ============================================================================

CREATE TABLE ITEMS (
    item_id     INT UNSIGNED AUTO_INCREMENT,
    user_id     INT UNSIGNED NOT NULL,
    item_type   VARCHAR(10) NOT NULL,
    title       VARCHAR(150) NOT NULL,
    description TEXT NOT NULL,
    category    VARCHAR(60) NOT NULL,
    location    VARCHAR(150) NOT NULL,
    item_date   DATE NOT NULL,
    image_path  VARCHAR(255) NULL,
    status      VARCHAR(15) NOT NULL DEFAULT 'ACTIVE',
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT pk_items PRIMARY KEY (item_id),

    CONSTRAINT fk_items_user FOREIGN KEY (user_id)
        REFERENCES USERS (user_id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,

    CONSTRAINT chk_items_type
        CHECK (item_type IN ('LOST', 'FOUND')),

    CONSTRAINT chk_items_status
        CHECK (status IN ('ACTIVE', 'RESOLVED')),

    CONSTRAINT chk_items_title
        CHECK (CHAR_LENGTH(TRIM(title)) >= 2)
) ENGINE=InnoDB;


-- ============================================================================
-- 4. ITEM_TAGS
-- Stores keywords/tags associated with each item.
-- ============================================================================

CREATE TABLE ITEM_TAGS (
    item_id INT UNSIGNED NOT NULL,
    tag     VARCHAR(50) NOT NULL,

    CONSTRAINT pk_item_tags PRIMARY KEY (item_id, tag),

    CONSTRAINT fk_item_tags_item FOREIGN KEY (item_id)
        REFERENCES ITEMS (item_id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,

    CONSTRAINT chk_item_tags_nonempty
        CHECK (CHAR_LENGTH(TRIM(tag)) > 0)
) ENGINE=InnoDB;


-- ============================================================================
-- 5. CLAIMS
-- Connects a LOST item to a FOUND item.
-- ============================================================================

CREATE TABLE CLAIMS (
    claim_id              INT UNSIGNED AUTO_INCREMENT,
    lost_item_id          INT UNSIGNED NOT NULL,
    found_item_id         INT UNSIGNED NOT NULL,
    claimant_id           INT UNSIGNED NOT NULL,
    claim_status          VARCHAR(25) NOT NULL DEFAULT 'PENDING',
    finder_confirmed_at   DATETIME NULL,
    claimant_confirmed_at DATETIME NULL,
    created_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                                       ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT pk_claims PRIMARY KEY (claim_id),

    CONSTRAINT fk_claims_lost_item FOREIGN KEY (lost_item_id)
        REFERENCES ITEMS (item_id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT fk_claims_found_item FOREIGN KEY (found_item_id)
        REFERENCES ITEMS (item_id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT fk_claims_claimant FOREIGN KEY (claimant_id)
        REFERENCES USERS (user_id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT uq_claims_pair UNIQUE (lost_item_id, found_item_id),

    CONSTRAINT chk_claims_status CHECK (
        claim_status IN (
            'PENDING',
            'VERIFICATION_PENDING',
            'VERIFIED',
            'AWAITING_HANDOVER',
            'REJECTED',
            'COMPLETED'
        )
    )
) ENGINE=InnoDB;


-- ============================================================================
-- 6. TRIGGERS
-- Prevents the same item from being used as both LOST and FOUND.
-- ============================================================================

DELIMITER //

CREATE TRIGGER trg_claims_before_insert
BEFORE INSERT ON CLAIMS
FOR EACH ROW
BEGIN
    IF NEW.lost_item_id = NEW.found_item_id THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Lost and found items must be different';
    END IF;
END//


CREATE TRIGGER trg_claims_before_update
BEFORE UPDATE ON CLAIMS
FOR EACH ROW
BEGIN
    IF NEW.lost_item_id = NEW.found_item_id THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Lost and found items must be different';
    END IF;
END//

DELIMITER ;


-- ============================================================================
-- 7. VERIFICATION_QUESTIONS
-- Stores ownership verification questions and answers.
-- ============================================================================

CREATE TABLE VERIFICATION_QUESTIONS (
    question_id         INT UNSIGNED AUTO_INCREMENT,
    claim_id            INT UNSIGNED NOT NULL,
    question_text       TEXT NOT NULL,
    answer_text         TEXT NULL,
    claimant_answer     TEXT NULL,
    verification_status VARCHAR(15) NOT NULL DEFAULT 'ASKED',
    asked_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    answered_at         DATETIME NULL,
    reviewed_at         DATETIME NULL,

    CONSTRAINT pk_verification_questions PRIMARY KEY (question_id),

    CONSTRAINT fk_vq_claim FOREIGN KEY (claim_id)
        REFERENCES CLAIMS (claim_id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,

    CONSTRAINT chk_vq_question_nonempty
        CHECK (CHAR_LENGTH(TRIM(question_text)) >= 5),

    CONSTRAINT chk_vq_status CHECK (
        verification_status IN (
            'ASKED',
            'ANSWERED',
            'ACCEPTED',
            'REJECTED'
        )
    )
) ENGINE=InnoDB;


-- ============================================================================
-- 8. INDEXES
-- Improves query performance.
-- ============================================================================

-- Active LOST/FOUND listings
ALTER TABLE ITEMS
    ADD INDEX idx_items_type_status_date
    (item_type, status, created_at);

-- My Reports filtering
ALTER TABLE ITEMS
    ADD INDEX idx_items_user_status
    (user_id, status);

-- Category and date matching
ALTER TABLE ITEMS
    ADD INDEX idx_items_category_date
    (category, item_date);

-- Tag matching
ALTER TABLE ITEM_TAGS
    ADD INDEX idx_item_tags_tag
    (tag);

-- My Claims filtering
ALTER TABLE CLAIMS
    ADD INDEX idx_claims_claimant_status
    (claimant_id, claim_status);

-- Finder claim review
ALTER TABLE CLAIMS
    ADD INDEX idx_claims_found_status
    (found_item_id, claim_status);

-- Verification question lookup
ALTER TABLE VERIFICATION_QUESTIONS
    ADD INDEX idx_vq_claim_status
    (claim_id, verification_status);


-- ============================================================================
-- END OF SCHEMA
-- ============================================================================

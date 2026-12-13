-- ============================================================================
-- FINDBACK - Smart Campus Lost & Found Matchmaking System
-- File: seed.sql
-- Purpose: Populates realistic campus test records for Phase 1 SQL testing.
-- Note: Password hashes below are placeholder hashes for Phase 1 SQL testing.
--       Real student accounts registered in Phase 2+ will use Werkzeug hashes.
-- ============================================================================

USE campus_lost_found;

-- Clear existing data in child-to-parent order so seed.sql can be re-run safely
SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE TABLE VERIFICATION_QUESTIONS;
TRUNCATE TABLE CLAIMS;
TRUNCATE TABLE ITEM_TAGS;
TRUNCATE TABLE ITEMS;
TRUNCATE TABLE USERS;
SET FOREIGN_KEY_CHECKS = 1;

-- ============================================================================
-- 1. SAMPLE STUDENTS (USERS)
-- ============================================================================
INSERT INTO USERS (user_id, name, email, phone_number, password_hash) VALUES
(1, 'Aarav Sharma',  'aarav.sharma@campus.edu',  '+91-9876501101', 'pbkdf2:sha256:600000$demo$hash_aarav_placeholder'),
(2, 'Priya Nair',    'priya.nair@campus.edu',    '+91-9876501102', 'pbkdf2:sha256:600000$demo$hash_priya_placeholder'),
(3, 'Rohan Verma',   'rohan.verma@campus.edu',   '+91-9876501103', 'pbkdf2:sha256:600000$demo$hash_rohan_placeholder'),
(4, 'Sneha Patel',   'sneha.patel@campus.edu',   '+91-9876501104', 'pbkdf2:sha256:600000$demo$hash_sneha_placeholder'),
(5, 'Kabir Mehta',   'kabir.mehta@campus.edu',   '+91-9876501105', 'pbkdf2:sha256:600000$demo$hash_kabir_placeholder');

-- ============================================================================
-- 2. SAMPLE LOST & FOUND ITEMS
-- ============================================================================
INSERT INTO ITEMS (item_id, user_id, item_type, title, description, category, location, item_date, image_path, status) VALUES
-- Pair A: Wireless Earbuds (ACTIVE, currently in VERIFICATION_PENDING claim)
(1, 1, 'LOST', 'Wireless Earbuds',
 'Black true wireless earbuds lost while studying on the second floor.',
 'Electronics', 'College Library', '2026-12-10', NULL, 'ACTIVE'),

(2, 2, 'FOUND', 'Black Wireless Earbuds Case',
 'Found matte black wireless earbuds inside their charging case near the quiet reading desks.',
 'Electronics', 'Library Reading Hall', '2026-12-10', NULL, 'ACTIVE'),

-- Pair B: Water Bottle (ACTIVE, currently in PENDING claim)
(3, 3, 'LOST', 'Blue Insulated Water Bottle',
 'Navy blue stainless steel water bottle with a matte finish left after lunch.',
 'Accessories', 'Main Cafeteria', '2026-12-09', NULL, 'ACTIVE'),

(4, 4, 'FOUND', 'Blue Metal Flask',
 'Found an insulated blue steel bottle on a bench outside the food court.',
 'Accessories', 'Student Center', '2026-12-09', NULL, 'ACTIVE'),

-- Pair C: Scientific Calculator (ACTIVE, unclaimed match ready to test!)
(5, 5, 'LOST', 'Casio Scientific Calculator fx-991EX',
 'Black scientific calculator with slide-on cover misplaced after morning exam.',
 'Academic', 'Engineering Block B', '2026-12-08', NULL, 'ACTIVE'),

(6, 2, 'FOUND', 'Scientific Calculator',
 'Found a black Casio scientific calculator on desk 14 in Electronics Lab.',
 'Academic', 'Lab 204', '2026-12-08', NULL, 'ACTIVE'),

-- Extra unmatched active items for realistic listings
(7, 1, 'LOST', 'Silver Laptop Charger (65W USB-C)',
 'Left a 65W USB-C adapter plugged into the wall socket near the seminar hall.',
 'Electronics', 'Auditorium', '2026-12-11', NULL, 'ACTIVE'),

(8, 4, 'FOUND', 'Spiral-Bound Physics Notebook',
 'Found a maroon spiral notebook with handwritten optics notes in Lecture Hall 3.',
 'Academic', 'Science Wing LH-3', '2026-12-11', NULL, 'ACTIVE'),

-- Pair D: Historical RESOLVED Case (Campus ID Card)
(9, 3, 'LOST', 'Student ID Card & Lanyard',
 'Lost my college ID card attached to a green campus lanyard near the sports complex.',
 'Documents', 'Sports Complex', '2026-12-04', NULL, 'RESOLVED'),

(10, 5, 'FOUND', 'College ID Card on Green Lanyard',
 'Picked up a student ID card with a green lanyard by the basketball court.',
 'Documents', 'Sports Complex', '2026-12-04', NULL, 'RESOLVED');

-- ============================================================================
-- 3. ITEM_TAGS (Normalized lowercase tags for SQL matching)
-- ============================================================================
INSERT INTO ITEM_TAGS (item_id, tag) VALUES
-- Item 1 (Lost Earbuds) & Item 2 (Found Earbuds) -> 3 matching tags: black, earbuds, wireless
(1, 'earbuds'), (1, 'wireless'), (1, 'black'), (1, 'charging-case'),
(2, 'earbuds'), (2, 'black'), (2, 'wireless'), (2, 'case'),

-- Item 3 (Lost Bottle) & Item 4 (Found Bottle) -> 3 matching tags: blue, bottle, steel
(3, 'bottle'), (3, 'blue'), (3, 'hydroflask'), (3, 'steel'),
(4, 'bottle'), (4, 'blue'), (4, 'steel'), (4, 'flask'),

-- Item 5 (Lost Calculator) & Item 6 (Found Calculator) -> 4 matching tags
(5, 'calculator'), (5, 'casio'), (5, 'scientific'), (5, 'black'),
(6, 'calculator'), (6, 'casio'), (6, 'scientific'), (6, 'black'),

-- Extra active items
(7, 'charger'), (7, 'usb-c'), (7, 'laptop'), (7, 'silver'),
(8, 'notebook'), (8, 'physics'), (8, 'maroon'), (8, 'notes'),

-- Resolved pair
(9, 'id-card'), (9, 'lanyard'), (9, 'green'),
(10, 'id-card'), (10, 'lanyard'), (10, 'green');

-- ============================================================================
-- 4. CLAIMS
-- ============================================================================
INSERT INTO CLAIMS (claim_id, lost_item_id, found_item_id, claimant_id, claim_status, finder_confirmed_at, claimant_confirmed_at) VALUES
-- Claim 1: Earbuds -> Verification in progress
(1, 1, 2, 1, 'VERIFICATION_PENDING', NULL, NULL),

-- Claim 2: Water Bottle -> Newly submitted, waiting for finder question
(2, 3, 4, 3, 'PENDING', NULL, NULL),

-- Claim 3: ID Card -> Fully completed & both items resolved
(3, 9, 10, 3, 'COMPLETED', '2026-12-05 16:30:00', '2026-12-05 16:35:00');

-- ============================================================================
-- 5. VERIFICATION_QUESTIONS
-- ============================================================================
INSERT INTO VERIFICATION_QUESTIONS (question_id, claim_id, question_text, answer_text, claimant_answer, verification_status, asked_at, answered_at, reviewed_at) VALUES
-- Question for Claim 1 (Earbuds): Claimant answered, awaiting finder's review
(1, 1,
 'Does your earbud case have a small scratch near the charging port, and which side is it on?',
 'Small scratch on the right side near the USB-C charging port.',
 'Yes, it has a small scratch on the right side near the charging port.',
 'ANSWERED',
 '2026-12-10 18:15:00',
 '2026-12-10 19:05:00',
 NULL),

-- Question for Claim 3 (ID Card): Accepted during historical resolution
(2, 3,
 'What is the last four digits of the roll number printed on the back of the ID card?',
 '4821',
 '4821',
 'ACCEPTED',
 '2026-12-04 17:00:00',
 '2026-12-04 17:12:00',
 '2026-12-04 17:20:00');

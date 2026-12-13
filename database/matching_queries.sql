-- ============================================================================
-- FINDBACK - Smart Campus Lost & Found Matchmaking System
-- File: database/matching_queries.sql
-- Purpose: Core SQL queries demonstrating DBMS concepts used by FINDBACK:
--          INNER JOIN, LEFT JOIN, GROUP BY, HAVING, COUNT, ORDER BY,
--          Subqueries, DML (INSERT/UPDATE/DELETE), and Transactions.
-- ============================================================================

USE campus_lost_found;

-- ----------------------------------------------------------------------------
-- QUERY 1: Automatic SQL Tag-Based Matchmaking (Core Feature)
-- Given an active item (e.g., item_id = 5, Kabir's lost calculator),
-- find active reports of the OPPOSITE type ranked by matching tag count,
-- category similarity, and date proximity.
-- Concepts: INNER JOIN (self-join on ITEM_TAGS), GROUP BY, COUNT, HAVING, ORDER BY
-- ----------------------------------------------------------------------------
SELECT
    f.item_id                                    AS matched_item_id,
    f.item_type                                  AS matched_type,
    f.title                                      AS matched_title,
    f.category,
    f.location,
    f.item_date,
    COUNT(DISTINCT t_match.tag)                  AS matching_tag_count,
    GROUP_CONCAT(DISTINCT t_match.tag
                 ORDER BY t_match.tag
                 SEPARATOR ', ')                 AS matched_tags,
    (f.category = src.category)                  AS same_category,
    ABS(DATEDIFF(f.item_date, src.item_date))    AS date_diff_days
FROM ITEMS src
INNER JOIN ITEM_TAGS t_src
    ON src.item_id = t_src.item_id
INNER JOIN ITEM_TAGS t_match
    ON t_src.tag = t_match.tag
INNER JOIN ITEMS f
    ON t_match.item_id = f.item_id
WHERE src.item_id = 5
  AND src.status = 'ACTIVE'
  AND f.status = 'ACTIVE'
  AND f.item_type <> src.item_type
  AND f.user_id <> src.user_id
GROUP BY
    f.item_id, f.item_type, f.title, f.category, f.location, f.item_date,
    src.category, src.item_date, f.created_at
HAVING COUNT(DISTINCT t_match.tag) >= 1
ORDER BY
    matching_tag_count DESC,
    same_category DESC,
    date_diff_days ASC,
    f.created_at DESC;

-- ----------------------------------------------------------------------------
-- QUERY 2: Live Dashboard Statistics (Real DB Aggregates & Subqueries)
-- Concepts: Subqueries, COUNT, Aggregate functions
-- ----------------------------------------------------------------------------
SELECT
    (SELECT COUNT(*) FROM ITEMS WHERE item_type = 'LOST'  AND status = 'ACTIVE') AS active_lost_items,
    (SELECT COUNT(*) FROM ITEMS WHERE item_type = 'FOUND' AND status = 'ACTIVE') AS active_found_items,
    (SELECT COUNT(*) FROM CLAIMS WHERE claim_status IN ('PENDING', 'VERIFICATION_PENDING')) AS pending_claims,
    (SELECT COUNT(DISTINCT CONCAT(LEAST(i1.item_id, i2.item_id), '-', GREATEST(i1.item_id, i2.item_id)))
     FROM ITEMS i1
     INNER JOIN ITEM_TAGS t1 ON i1.item_id = t1.item_id
     INNER JOIN ITEM_TAGS t2 ON t1.tag = t2.tag
     INNER JOIN ITEMS i2 ON t2.item_id = i2.item_id
     WHERE i1.item_type = 'LOST'  AND i1.status = 'ACTIVE'
       AND i2.item_type = 'FOUND' AND i2.status = 'ACTIVE'
       AND i1.user_id <> i2.user_id) AS active_possible_match_pairs;

-- ----------------------------------------------------------------------------
-- QUERY 3: Claims Overview with Latest Verification Question
-- Concepts: INNER JOIN, LEFT JOIN (claim may not have a question yet), Subquery
-- ----------------------------------------------------------------------------
SELECT
    c.claim_id,
    c.claim_status,
    li.title       AS lost_title,
    fi.title       AS found_title,
    claimant.name  AS claimant_name,
    finder.name    AS finder_name,
    vq.question_text,
    vq.verification_status
FROM CLAIMS c
INNER JOIN ITEMS li       ON c.lost_item_id  = li.item_id
INNER JOIN ITEMS fi       ON c.found_item_id = fi.item_id
INNER JOIN USERS claimant ON c.claimant_id   = claimant.user_id
INNER JOIN USERS finder   ON fi.user_id      = finder.user_id
LEFT JOIN VERIFICATION_QUESTIONS vq
    ON vq.question_id = (
        SELECT MAX(vq2.question_id)
        FROM VERIFICATION_QUESTIONS vq2
        WHERE vq2.claim_id = c.claim_id
    )
ORDER BY c.updated_at DESC;

-- ----------------------------------------------------------------------------
-- QUERY 4: Secure Contact Sharing Check (Backend Authorization Query)
-- Returns finder's contact details ONLY if the claim is VERIFIED / AWAITING_HANDOVER
-- and the requesting user is the claimant.
-- ----------------------------------------------------------------------------
SELECT
    c.claim_id,
    c.claim_status,
    finder.name         AS finder_name,
    finder.email        AS finder_email,
    finder.phone_number AS finder_phone
FROM CLAIMS c
INNER JOIN ITEMS fi   ON c.found_item_id = fi.item_id
INNER JOIN USERS finder ON fi.user_id    = finder.user_id
WHERE c.claim_id = 1
  AND c.claimant_id = 1
  AND c.claim_status IN ('VERIFIED', 'AWAITING_HANDOVER', 'COMPLETED');

-- ----------------------------------------------------------------------------
-- QUERY 5: Active Unclaimed Lost Items (Nested Subquery with NOT EXISTS)
-- Concepts: Correlated Subquery, NOT EXISTS
-- ----------------------------------------------------------------------------
SELECT
    i.item_id,
    i.title,
    i.category,
    i.location,
    i.item_date
FROM ITEMS i
WHERE i.item_type = 'LOST'
  AND i.status = 'ACTIVE'
  AND NOT EXISTS (
      SELECT 1
      FROM CLAIMS c
      WHERE c.lost_item_id = i.item_id
        AND c.claim_status IN ('PENDING', 'VERIFICATION_PENDING', 'VERIFIED', 'AWAITING_HANDOVER')
  )
ORDER BY i.created_at DESC;

-- ----------------------------------------------------------------------------
-- QUERY 6: Transactional Handover Completion (Demonstrates Transaction + ROLLBACK)
-- Notice: We run this inside a transaction and ROLLBACK at the end so seed data
--         stays intact during Phase 1 testing!
-- Concepts: START TRANSACTION, DML UPDATE, COMMIT / ROLLBACK
-- ----------------------------------------------------------------------------
START TRANSACTION;

UPDATE CLAIMS
SET claim_status = 'COMPLETED',
    finder_confirmed_at = NOW(),
    claimant_confirmed_at = NOW()
WHERE claim_id = 1
  AND claim_status IN ('VERIFIED', 'AWAITING_HANDOVER');

UPDATE ITEMS i
INNER JOIN CLAIMS c
    ON i.item_id IN (c.lost_item_id, c.found_item_id)
SET i.status = 'RESOLVED'
WHERE c.claim_id = 1
  AND c.claim_status = 'COMPLETED';

-- Roll back test mutation so Phase 1 sample data remains unchanged
ROLLBACK;

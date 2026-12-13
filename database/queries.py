"""Reusable, parameterized MariaDB queries and transactions for FINDBACK."""

import pymysql
from database.db_connection import db_transaction, fetch_all, fetch_one

ITEM_CATEGORIES = [
    "Electronics",
    "Academic",
    "Accessories",
    "Documents",
    "Clothing",
    "Keys & Wallets",
    "Sports & Other",
]


def attach_tags_to_items(items):
    """Fetch tags from ITEM_TAGS for a list of items in a single SQL query."""
    if not items:
        return items

    item_ids = [item["item_id"] for item in items]
    placeholders = ", ".join(["%s"] * len(item_ids))
    tag_rows = fetch_all(
        f"SELECT item_id, tag FROM ITEM_TAGS WHERE item_id IN ({placeholders}) ORDER BY tag ASC",
        tuple(item_ids),
    )

    tags_by_item = {}
    for row in tag_rows:
        tags_by_item.setdefault(row["item_id"], []).append(row["tag"])

    for item in items:
        item["tags"] = tags_by_item.get(item["item_id"], [])
    return items


def get_dashboard_stats():
    """Retrieve live KPI counts from MariaDB for the Overview page."""
    return fetch_one(
        """
        SELECT
            (SELECT COUNT(*) FROM ITEMS WHERE item_type = 'LOST' AND status = 'ACTIVE') AS active_lost_items,
            (SELECT COUNT(*) FROM ITEMS WHERE item_type = 'FOUND' AND status = 'ACTIVE') AS active_found_items,
            (SELECT COUNT(*) FROM CLAIMS WHERE claim_status IN ('PENDING', 'VERIFICATION_PENDING')) AS pending_claims,
            (SELECT COUNT(DISTINCT CONCAT(i1.item_id, '-', i2.item_id))
             FROM ITEMS i1
             INNER JOIN ITEM_TAGS t1 ON i1.item_id = t1.item_id
             INNER JOIN ITEM_TAGS t2 ON t1.tag = t2.tag
             INNER JOIN ITEMS i2 ON t2.item_id = i2.item_id
             WHERE i1.item_type = 'LOST' AND i1.status = 'ACTIVE'
               AND i2.item_type = 'FOUND' AND i2.status = 'ACTIVE'
               AND i1.user_id <> i2.user_id) AS possible_matches
        """
    )


def get_user_potential_matches(user_id, limit=5):
    """Find potential SQL tag matches involving the logged-in user's active reports."""
    return fetch_all(
        """
        SELECT
            my_item.item_id                     AS my_item_id,
            my_item.item_type                   AS my_type,
            my_item.title                       AS my_title,
            other_item.item_id                  AS other_item_id,
            other_item.title                    AS other_title,
            other_item.location                 AS other_location,
            COUNT(DISTINCT t_other.tag)         AS matching_tag_count,
            GROUP_CONCAT(DISTINCT t_other.tag ORDER BY t_other.tag SEPARATOR ', ') AS matched_tags
        FROM ITEMS my_item
        INNER JOIN ITEM_TAGS t_my ON my_item.item_id = t_my.item_id
        INNER JOIN ITEM_TAGS t_other ON t_my.tag = t_other.tag
        INNER JOIN ITEMS other_item ON t_other.item_id = other_item.item_id
        WHERE my_item.user_id = %s
          AND my_item.status = 'ACTIVE'
          AND other_item.status = 'ACTIVE'
          AND other_item.item_type <> my_item.item_type
          AND other_item.user_id <> my_item.user_id
        GROUP BY
            my_item.item_id, my_item.item_type, my_item.title,
            other_item.item_id, other_item.title, other_item.location
        HAVING COUNT(DISTINCT t_other.tag) >= 1
        ORDER BY matching_tag_count DESC, other_item.created_at DESC
        LIMIT %s
        """,
        (user_id, limit),
    )


def get_user_pending_verifications(user_id, limit=5):
    """Fetch pending claims and Q&A notifications for the logged-in user."""
    return fetch_all(
        """
        SELECT
            c.claim_id,
            c.claim_status,
            li.title AS lost_title,
            fi.title AS found_title,
            claimant.name AS claimant_name,
            CASE WHEN fi.user_id = %s THEN 'FINDER' ELSE 'CLAIMANT' END AS user_role,
            vq.verification_status AS latest_vq_status
        FROM CLAIMS c
        INNER JOIN ITEMS li ON c.lost_item_id = li.item_id
        INNER JOIN ITEMS fi ON c.found_item_id = fi.item_id
        INNER JOIN USERS claimant ON c.claimant_id = claimant.user_id
        LEFT JOIN VERIFICATION_QUESTIONS vq
            ON vq.question_id = (
                SELECT MAX(vq2.question_id)
                FROM VERIFICATION_QUESTIONS vq2
                WHERE vq2.claim_id = c.claim_id
            )
        WHERE (c.claimant_id = %s OR fi.user_id = %s)
          AND c.claim_status IN ('PENDING', 'VERIFICATION_PENDING')
        ORDER BY c.updated_at DESC
        LIMIT %s
        """,
        (user_id, user_id, user_id, limit),
    )


def get_recent_items(item_type, limit=5):
    """Fetch recent active LOST or FOUND items without exposing private reporter contact."""
    return fetch_all(
        """
        SELECT item_id, title, category, location, item_date, item_type
        FROM ITEMS
        WHERE item_type = %s AND status = 'ACTIVE'
        ORDER BY created_at DESC, item_id DESC
        LIMIT %s
        """,
        (item_type, limit),
    )


def get_recent_resolved_cases(limit=5):
    """Fetch recently completed claim handovers for historical overview."""
    return fetch_all(
        """
        SELECT
            c.claim_id,
            li.title AS lost_title,
            fi.title AS found_title,
            li.category,
            c.updated_at
        FROM CLAIMS c
        INNER JOIN ITEMS li ON c.lost_item_id = li.item_id
        INNER JOIN ITEMS fi ON c.found_item_id = fi.item_id
        WHERE c.claim_status = 'COMPLETED'
        ORDER BY c.updated_at DESC
        LIMIT %s
        """,
        (limit,),
    )


def get_filtered_active_items(item_type, search_q="", category=""):
    """Fetch active LOST or FOUND items filtered by search text/tag and category."""
    query = """
        SELECT DISTINCT
            i.item_id,
            i.user_id,
            i.item_type,
            i.title,
            i.description,
            i.category,
            i.location,
            i.item_date,
            i.image_path,
            i.status,
            i.created_at,
            u.name AS reporter_name
        FROM ITEMS i
        INNER JOIN USERS u ON i.user_id = u.user_id
        LEFT JOIN ITEM_TAGS t ON i.item_id = t.item_id
        WHERE i.item_type = %s
          AND i.status = 'ACTIVE'
    """
    params = [item_type]

    if category:
        query += " AND i.category = %s"
        params.append(category)

    if search_q:
        like_term = f"%{search_q}%"
        query += " AND (i.title LIKE %s OR i.description LIKE %s OR i.location LIKE %s OR t.tag LIKE %s)"
        params.extend([like_term, like_term, like_term, like_term.lower()])

    query += " ORDER BY i.created_at DESC, i.item_id DESC"
    items = fetch_all(query, tuple(params))
    return attach_tags_to_items(items)


def get_user_reports(user_id):
    """Fetch all items reported by a student along with their active match count."""
    items = fetch_all(
        """
        SELECT
            i.item_id,
            i.item_type,
            i.title,
            i.category,
            i.location,
            i.item_date,
            i.status,
            i.created_at,
            (
                SELECT COUNT(DISTINCT other.item_id)
                FROM ITEM_TAGS t1
                INNER JOIN ITEM_TAGS t2 ON t1.tag = t2.tag
                INNER JOIN ITEMS other ON t2.item_id = other.item_id
                WHERE t1.item_id = i.item_id
                  AND i.status = 'ACTIVE'
                  AND other.status = 'ACTIVE'
                  AND other.item_type <> i.item_type
                  AND other.user_id <> i.user_id
            ) AS match_count
        FROM ITEMS i
        WHERE i.user_id = %s
        ORDER BY i.created_at DESC, i.item_id DESC
        """,
        (user_id,),
    )
    return attach_tags_to_items(items)


def get_item_by_id(item_id):
    """Fetch public item details (never includes reporter phone or email)."""
    item = fetch_one(
        """
        SELECT
            i.item_id, i.user_id, i.item_type, i.title, i.description,
            i.category, i.location, i.item_date, i.image_path, i.status,
            i.created_at, u.name AS reporter_name
        FROM ITEMS i
        INNER JOIN USERS u ON i.user_id = u.user_id
        WHERE i.item_id = %s
        """,
        (item_id,),
    )
    if item:
        attach_tags_to_items([item])
    return item


def get_matches_for_item(item_id):
    """Run core SQL tag-matching JOIN query for an active item."""
    return fetch_all(
        """
        SELECT
            f.item_id                                 AS matched_item_id,
            f.item_type                               AS matched_type,
            f.title                                   AS matched_title,
            f.category,
            f.location,
            f.item_date,
            COUNT(DISTINCT t_match.tag)               AS matching_tag_count,
            GROUP_CONCAT(DISTINCT t_match.tag
                         ORDER BY t_match.tag
                         SEPARATOR ', ')              AS matched_tags,
            (f.category = src.category)               AS same_category,
            ABS(DATEDIFF(f.item_date, src.item_date)) AS date_diff_days
        FROM ITEMS src
        INNER JOIN ITEM_TAGS t_src ON src.item_id = t_src.item_id
        INNER JOIN ITEM_TAGS t_match ON t_src.tag = t_match.tag
        INNER JOIN ITEMS f ON t_match.item_id = f.item_id
        WHERE src.item_id = %s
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
            f.created_at DESC
        """,
        (item_id,),
    )


def get_claims_for_user(user_id):
    """
    Fetch claimant and finder claims for the logged-in user.
    Backend strictly withholds email and phone_number unless claim_status is verified/completed.
    """
    authorized_statuses = ("VERIFIED", "AWAITING_HANDOVER", "COMPLETED")

    claimant_claims = fetch_all(
        """
        SELECT
            c.claim_id, c.lost_item_id, c.found_item_id, c.claim_status,
            c.finder_confirmed_at, c.claimant_confirmed_at, c.updated_at,
            li.title AS lost_title, fi.title AS found_title,
            finder.name AS finder_name,
            CASE WHEN c.claim_status IN ('VERIFIED', 'AWAITING_HANDOVER', 'COMPLETED')
                 THEN finder.email ELSE NULL END AS finder_email,
            CASE WHEN c.claim_status IN ('VERIFIED', 'AWAITING_HANDOVER', 'COMPLETED')
                 THEN finder.phone_number ELSE NULL END AS finder_phone
        FROM CLAIMS c
        INNER JOIN ITEMS li ON c.lost_item_id = li.item_id
        INNER JOIN ITEMS fi ON c.found_item_id = fi.item_id
        INNER JOIN USERS finder ON fi.user_id = finder.user_id
        WHERE c.claimant_id = %s
        ORDER BY c.updated_at DESC
        """,
        (user_id,),
    )

    finder_claims = fetch_all(
        """
        SELECT
            c.claim_id, c.lost_item_id, c.found_item_id, c.claim_status,
            c.finder_confirmed_at, c.claimant_confirmed_at, c.updated_at,
            li.title AS lost_title, fi.title AS found_title,
            claimant.name AS claimant_name,
            CASE WHEN c.claim_status IN ('VERIFIED', 'AWAITING_HANDOVER', 'COMPLETED')
                 THEN claimant.email ELSE NULL END AS claimant_email,
            CASE WHEN c.claim_status IN ('VERIFIED', 'AWAITING_HANDOVER', 'COMPLETED')
                 THEN claimant.phone_number ELSE NULL END AS claimant_phone
        FROM CLAIMS c
        INNER JOIN ITEMS li ON c.lost_item_id = li.item_id
        INNER JOIN ITEMS fi ON c.found_item_id = fi.item_id
        INNER JOIN USERS claimant ON c.claimant_id = claimant.user_id
        WHERE fi.user_id = %s
        ORDER BY c.updated_at DESC
        """,
        (user_id,),
    )

    all_claim_ids = [c["claim_id"] for c in claimant_claims + finder_claims]
    questions_by_claim = {}
    if all_claim_ids:
        placeholders = ", ".join(["%s"] * len(all_claim_ids))
        q_rows = fetch_all(
            f"""
            SELECT question_id, claim_id, question_text, answer_text,
                   claimant_answer, verification_status, asked_at, answered_at, reviewed_at
            FROM VERIFICATION_QUESTIONS
            WHERE claim_id IN ({placeholders})
            ORDER BY asked_at ASC, question_id ASC
            """,
            tuple(all_claim_ids),
        )
        for q in q_rows:
            questions_by_claim.setdefault(q["claim_id"], []).append(q)

    for c in claimant_claims:
        qs = []
        for q in questions_by_claim.get(c["claim_id"], []):
            q_clean = dict(q)
            q_clean.pop("answer_text", None)
            qs.append(q_clean)
        c["questions"] = qs

    for c in finder_claims:
        qs = questions_by_claim.get(c["claim_id"], [])
        c["questions"] = qs
        has_open_question = any(q["verification_status"] in ("ASKED", "ANSWERED") for q in qs)
        c["can_ask_question"] = (
            c["claim_status"] in ("PENDING", "VERIFICATION_PENDING", "REJECTED")
            and not has_open_question
            and c["claim_status"] not in authorized_statuses
        )

    return claimant_claims, finder_claims


def get_user_activity_summary(user_id):
    """Fetch personal report counts for the Profile page."""
    return fetch_one(
        """
        SELECT
            (SELECT COUNT(*) FROM ITEMS WHERE user_id = %s AND item_type = 'LOST') AS lost_count,
            (SELECT COUNT(*) FROM ITEMS WHERE user_id = %s AND item_type = 'FOUND') AS found_count,
            (SELECT COUNT(*) FROM ITEMS WHERE user_id = %s AND status = 'RESOLVED') AS resolved_count
        """,
        (user_id, user_id, user_id),
    )


# ============================================================================
# PHASE 4: TRANSACTIONAL WRITE OPERATIONS
# ============================================================================

def create_item_with_tags(user_id, item_type, title, description, category, location, item_date, image_path, tags):
    """Insert a new LOST/FOUND item and its normalized tags inside one transaction."""
    with db_transaction() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO ITEMS (user_id, item_type, title, description, category, location, item_date, image_path, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'ACTIVE')
                """,
                (user_id, item_type, title, description, category, location, item_date, image_path),
            )
            item_id = cursor.lastrowid

            cursor.executemany(
                "INSERT INTO ITEM_TAGS (item_id, tag) VALUES (%s, %s)",
                [(item_id, tag) for tag in tags],
            )
            return item_id


def delete_active_item(item_id, user_id):
    """Delete an active report owned by the user (fails safely if claims reference it)."""
    with db_transaction() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT item_id, image_path, status FROM ITEMS WHERE item_id = %s AND user_id = %s FOR UPDATE",
                (item_id, user_id),
            )
            item = cursor.fetchone()
            if not item:
                return False, "Report not found or you do not have permission to delete it.", None
            if item["status"] != "ACTIVE":
                return False, "Resolved reports are kept for campus history and cannot be deleted.", None

            try:
                cursor.execute("DELETE FROM ITEMS WHERE item_id = %s AND user_id = %s", (item_id, user_id))
            except pymysql.err.IntegrityError:
                return False, "This report already has linked claims and cannot be deleted.", None

            return True, "Report deleted.", item["image_path"]


def create_claim_transaction(user_id, lost_item_id, found_item_id):
    """Validate ownership, active status, and uniqueness, then insert a new claim."""
    with db_transaction() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT item_id, user_id, item_type, status FROM ITEMS WHERE item_id = %s FOR UPDATE",
                (lost_item_id,),
            )
            lost_item = cursor.fetchone()

            cursor.execute(
                "SELECT item_id, user_id, item_type, status FROM ITEMS WHERE item_id = %s FOR UPDATE",
                (found_item_id,),
            )
            found_item = cursor.fetchone()

            if not lost_item or not found_item:
                return False, "Selected lost or found report does not exist."
            if lost_item["item_type"] != "LOST" or found_item["item_type"] != "FOUND":
                return False, "A claim must link one LOST report with one FOUND report."
            if lost_item["user_id"] != user_id:
                return False, "Only the owner of the LOST report can submit a claim for it."
            if found_item["user_id"] == user_id:
                return False, "You cannot submit a claim against your own FOUND report."
            if lost_item["status"] != "ACTIVE" or found_item["status"] != "ACTIVE":
                return False, "Resolved items cannot be claimed."

            cursor.execute(
                "SELECT claim_id FROM CLAIMS WHERE lost_item_id = %s AND found_item_id = %s",
                (lost_item_id, found_item_id),
            )
            if cursor.fetchone():
                return False, "You have already submitted a claim for this item pair."

            cursor.execute(
                """
                INSERT INTO CLAIMS (lost_item_id, found_item_id, claimant_id, claim_status)
                VALUES (%s, %s, %s, 'PENDING')
                """,
                (lost_item_id, found_item_id, user_id),
            )
            return True, "Claim submitted! The finder can now ask you a verification question."


def ask_verification_question(claim_id, finder_user_id, question_text, answer_text=None):
    """Allow ONLY the finder to ask an ownership verification question on an open claim."""
    with db_transaction() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT c.claim_id, c.claim_status, fi.user_id AS finder_id
                FROM CLAIMS c
                INNER JOIN ITEMS fi ON c.found_item_id = fi.item_id
                WHERE c.claim_id = %s
                FOR UPDATE
                """,
                (claim_id,),
            )
            claim = cursor.fetchone()
            if not claim:
                return False, "Claim not found."
            if claim["finder_id"] != finder_user_id:
                return False, "Only the finder of this item can ask verification questions."
            if claim["claim_status"] not in ("PENDING", "VERIFICATION_PENDING", "REJECTED"):
                return False, "Verification questions cannot be added in the current claim state."

            cursor.execute(
                """
                SELECT question_id FROM VERIFICATION_QUESTIONS
                WHERE claim_id = %s AND verification_status IN ('ASKED', 'ANSWERED')
                """,
                (claim_id,),
            )
            if cursor.fetchone():
                return False, "Please review or wait for the current open question before asking another."

            cursor.execute(
                """
                INSERT INTO VERIFICATION_QUESTIONS (claim_id, question_text, answer_text, verification_status)
                VALUES (%s, %s, %s, 'ASKED')
                """,
                (claim_id, question_text, answer_text or None),
            )
            cursor.execute(
                "UPDATE CLAIMS SET claim_status = 'VERIFICATION_PENDING' WHERE claim_id = %s",
                (claim_id,),
            )
            return True, "Verification question sent privately to the claimant."


def submit_verification_answer(question_id, claimant_user_id, claimant_answer):
    """Allow ONLY the claimant to answer an ASKED verification question."""
    with db_transaction() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT vq.question_id, vq.verification_status, c.claimant_id, c.claim_status
                FROM VERIFICATION_QUESTIONS vq
                INNER JOIN CLAIMS c ON vq.claim_id = c.claim_id
                WHERE vq.question_id = %s
                FOR UPDATE
                """,
                (question_id,),
            )
            q = cursor.fetchone()
            if not q:
                return False, "Verification question not found."
            if q["claimant_id"] != claimant_user_id:
                return False, "Only the claimant can answer this verification question."
            if q["verification_status"] != "ASKED":
                return False, "This verification question has already been answered."
            if q["claim_status"] not in ("PENDING", "VERIFICATION_PENDING"):
                return False, "This claim is no longer open for answers."

            cursor.execute(
                """
                UPDATE VERIFICATION_QUESTIONS
                SET claimant_answer = %s,
                    verification_status = 'ANSWERED',
                    answered_at = NOW()
                WHERE question_id = %s
                """,
                (claimant_answer, question_id),
            )
            return True, "Your answer has been submitted to the finder for manual review."


def review_verification_answer(question_id, finder_user_id, decision):
    """
    Allow ONLY the finder to manually ACCEPT or REJECT an ANSWERED verification response.
    Accepting sets claim_status = 'VERIFIED' (unlocking contact sharing) without resolving items yet.
    """
    with db_transaction() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT vq.question_id, vq.claim_id, vq.verification_status, fi.user_id AS finder_id
                FROM VERIFICATION_QUESTIONS vq
                INNER JOIN CLAIMS c ON vq.claim_id = c.claim_id
                INNER JOIN ITEMS fi ON c.found_item_id = fi.item_id
                WHERE vq.question_id = %s
                FOR UPDATE
                """,
                (question_id,),
            )
            q = cursor.fetchone()
            if not q:
                return False, "Verification question not found."
            if q["finder_id"] != finder_user_id:
                return False, "Only the finder can review verification answers."
            if q["verification_status"] != "ANSWERED":
                return False, "This question is not currently awaiting review."

            if decision == "ACCEPT":
                cursor.execute(
                    """
                    UPDATE VERIFICATION_QUESTIONS
                    SET verification_status = 'ACCEPTED', reviewed_at = NOW()
                    WHERE question_id = %s
                    """,
                    (question_id,),
                )
                cursor.execute(
                    "UPDATE CLAIMS SET claim_status = 'VERIFIED' WHERE claim_id = %s",
                    (q["claim_id"],),
                )
                return True, "Verification accepted! Contact details are now shared so you can coordinate handover."

            cursor.execute(
                """
                UPDATE VERIFICATION_QUESTIONS
                SET verification_status = 'REJECTED', reviewed_at = NOW()
                WHERE question_id = %s
                """,
                (question_id,),
            )
            cursor.execute(
                "UPDATE CLAIMS SET claim_status = 'REJECTED' WHERE claim_id = %s",
                (q["claim_id"],),
            )
            return True, "Answer rejected. Contact details remain hidden; you may ask another question if needed."


def confirm_claim_handover(claim_id, actor_user_id):
    """
    Record finder or claimant handover confirmation inside a transaction.
    Once BOTH parties confirm, marks claim COMPLETED and both items RESOLVED.
    """
    with db_transaction() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    c.claim_id, c.lost_item_id, c.found_item_id, c.claimant_id,
                    c.claim_status, c.finder_confirmed_at, c.claimant_confirmed_at,
                    fi.user_id AS finder_id
                FROM CLAIMS c
                INNER JOIN ITEMS fi ON c.found_item_id = fi.item_id
                WHERE c.claim_id = %s
                FOR UPDATE
                """,
                (claim_id,),
            )
            claim = cursor.fetchone()
            if not claim:
                return False, "Claim not found."

            is_finder = claim["finder_id"] == actor_user_id
            is_claimant = claim["claimant_id"] == actor_user_id
            if not (is_finder or is_claimant):
                return False, "You are not authorized to confirm handover for this claim."

            if claim["claim_status"] not in ("VERIFIED", "AWAITING_HANDOVER"):
                return False, "Handover can only be confirmed after verification is accepted."

            finder_done = claim["finder_confirmed_at"] is not None
            claimant_done = claim["claimant_confirmed_at"] is not None

            if is_finder:
                if finder_done:
                    return False, "You have already confirmed handover."
                cursor.execute(
                    "UPDATE CLAIMS SET finder_confirmed_at = NOW() WHERE claim_id = %s",
                    (claim_id,),
                )
                finder_done = True

            if is_claimant:
                if claimant_done:
                    return False, "You have already confirmed receipt."
                cursor.execute(
                    "UPDATE CLAIMS SET claimant_confirmed_at = NOW() WHERE claim_id = %s",
                    (claim_id,),
                )
                claimant_done = True

            if finder_done and claimant_done:
                cursor.execute(
                    "UPDATE CLAIMS SET claim_status = 'COMPLETED' WHERE claim_id = %s",
                    (claim_id,),
                )
                cursor.execute(
                    "UPDATE ITEMS SET status = 'RESOLVED' WHERE item_id IN (%s, %s)",
                    (claim["lost_item_id"], claim["found_item_id"]),
                )
                # Close any other open competing claims referencing these now-resolved items
                cursor.execute(
                    """
                    UPDATE CLAIMS
                    SET claim_status = 'REJECTED'
                    WHERE claim_id <> %s
                      AND (lost_item_id IN (%s, %s) OR found_item_id IN (%s, %s))
                      AND claim_status IN ('PENDING', 'VERIFICATION_PENDING', 'VERIFIED', 'AWAITING_HANDOVER')
                    """,
                    (
                        claim_id,
                        claim["lost_item_id"],
                        claim["found_item_id"],
                        claim["lost_item_id"],
                        claim["found_item_id"],
                    ),
                )
                return True, "Handover completed! Both LOST and FOUND reports are now marked RESOLVED."

            cursor.execute(
                "UPDATE CLAIMS SET claim_status = 'AWAITING_HANDOVER' WHERE claim_id = %s",
                (claim_id,),
            )
            return True, "Handover confirmation saved. Waiting for the other student to confirm."

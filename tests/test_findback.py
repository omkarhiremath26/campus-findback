"""
Phase 5 End-to-End Integration Tests for FINDBACK.
Tests all 16 core requirements against the real Flask app and MariaDB database,
then cleans up only the temporary test records created during the test run.
"""

import io
import os
import sys
import unittest
import uuid

# Ensure project root is on sys.path when running via unittest
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app import app
from database.db_connection import db_transaction, fetch_all, fetch_one

# Minimal valid 1x1 PNG bytes for upload testing
VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\rIDATx\x9cc`\x00\x00\x00"
    b"\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
)


class FindbackPhase5TestCase(unittest.TestCase):
    """Comprehensive Phase 5 verification across auth, matching, Q&A, privacy, and resolution."""

    @classmethod
    def setUpClass(cls):
        app.config["TESTING"] = True
        cls.run_tag = uuid.uuid4().hex[:8]
        cls.email_a = f"test_a_{cls.run_tag}@campus.edu"
        cls.phone_a = "+91 9000011101"
        cls.email_b = f"test_b_{cls.run_tag}@campus.edu"
        cls.phone_b = "+91 9000022202"
        cls.password = "CampusTest123!"

        cls.client_a = app.test_client()
        cls.client_b = app.test_client()
        cls.anon_client = app.test_client()

        cls.created_item_ids = []
        cls.uploaded_files = []
        cls.user_a_id = None
        cls.user_b_id = None
        cls.lost_id_1 = None
        cls.found_id_1 = None
        cls.claim_id_1 = None

    @classmethod
    def tearDownClass(cls):
        """Remove ONLY test records created by this test run in reverse FK order."""
        user_ids = [uid for uid in (cls.user_a_id, cls.user_b_id) if uid]
        item_ids = list(cls.created_item_ids)

        if user_ids or item_ids:
            with db_transaction() as conn:
                with conn.cursor() as cursor:
                    if item_ids:
                        ph = ", ".join(["%s"] * len(item_ids))
                        cursor.execute(
                            f"""
                            DELETE vq FROM VERIFICATION_QUESTIONS vq
                            INNER JOIN CLAIMS c ON vq.claim_id = c.claim_id
                            WHERE c.lost_item_id IN ({ph}) OR c.found_item_id IN ({ph})
                            """,
                            tuple(item_ids + item_ids),
                        )
                        cursor.execute(
                            f"DELETE FROM CLAIMS WHERE lost_item_id IN ({ph}) OR found_item_id IN ({ph})",
                            tuple(item_ids + item_ids),
                        )
                        cursor.execute(f"DELETE FROM ITEM_TAGS WHERE item_id IN ({ph})", tuple(item_ids))
                        cursor.execute(f"DELETE FROM ITEMS WHERE item_id IN ({ph})", tuple(item_ids))
                    if user_ids:
                        uph = ", ".join(["%s"] * len(user_ids))
                        cursor.execute(f"DELETE FROM USERS WHERE user_id IN ({uph})", tuple(user_ids))

        for fname in cls.uploaded_files:
            fpath = os.path.join(app.config["UPLOAD_FOLDER"], fname)
            if os.path.exists(fpath):
                os.remove(fpath)

    def _login(self, client, email):
        return client.post(
            "/login",
            data={"email": email, "password": self.password},
            follow_redirects=False,
        )

    def test_01_access_restrictions_unauthenticated(self):
        protected_paths = [
            "/dashboard",
            "/lost-items",
            "/found-items",
            "/report",
            "/my-reports",
            "/claims",
            "/profile",
        ]
        for path in protected_paths:
            resp = self.anon_client.get(path, follow_redirects=False)
            self.assertEqual(resp.status_code, 302, f"{path} should redirect unauthenticated users")
            self.assertIn("/login", resp.headers["Location"])

    def test_02_registration_and_duplicate_account(self):
        # Register Student A
        resp_a = self.client_a.post(
            "/register",
            data={
                "name": f"Student A {self.run_tag}",
                "email": self.email_a,
                "phone_number": self.phone_a,
                "password": self.password,
                "confirm_password": self.password,
            },
            follow_redirects=False,
        )
        self.assertEqual(resp_a.status_code, 302)

        # Register Student B
        resp_b = self.client_b.post(
            "/register",
            data={
                "name": f"Student B {self.run_tag}",
                "email": self.email_b,
                "phone_number": self.phone_b,
                "password": self.password,
                "confirm_password": self.password,
            },
            follow_redirects=False,
        )
        self.assertEqual(resp_b.status_code, 302)

        user_a = fetch_one("SELECT user_id, password_hash FROM USERS WHERE email = %s", (self.email_a,))
        user_b = fetch_one("SELECT user_id, password_hash FROM USERS WHERE email = %s", (self.email_b,))
        self.assertIsNotNone(user_a)
        self.assertIsNotNone(user_b)
        self.assertNotEqual(user_a["password_hash"], self.password)
        self.__class__.user_a_id = user_a["user_id"]
        self.__class__.user_b_id = user_b["user_id"]

        # Duplicate email blocked
        dup = self.anon_client.post(
            "/register",
            data={
                "name": "Duplicate User",
                "email": self.email_a,
                "phone_number": "+91 9000033303",
                "password": self.password,
                "confirm_password": self.password,
            },
            follow_redirects=True,
        )
        self.assertEqual(dup.status_code, 409)
        self.assertIn(b"already exists", dup.data)

    def test_03_login_and_invalid_login(self):
        bad = self.anon_client.post(
            "/login",
            data={"email": self.email_a, "password": "WrongPassword!"},
            follow_redirects=True,
        )
        self.assertEqual(bad.status_code, 401)
        self.assertIn(b"Invalid email or password", bad.data)

        ok_a = self._login(self.client_a, self.email_a)
        self.assertEqual(ok_a.status_code, 302)
        ok_b = self._login(self.client_b, self.email_b)
        self.assertEqual(ok_b.status_code, 302)

        dash = self.client_a.get("/dashboard")
        self.assertEqual(dash.status_code, 200)
        self.assertIn(self.run_tag.encode(), dash.data)

    def test_04_lost_found_reporting_and_image_validation(self):
        # Disguised non-image upload rejected
        bad_img = self.client_a.post(
            "/report",
            data={
                "item_type": "LOST",
                "title": f"Fake Image Test {self.run_tag}",
                "category": "Electronics",
                "item_date": "2026-12-10",
                "location": "Library",
                "description": "Testing invalid image upload signature.",
                "tags": "test, invalid",
                "image": (io.BytesIO(b"NOT_A_REAL_JPEG"), "malware.jpg"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(bad_img.status_code, 400)
        self.assertIn(b"does not appear to be a valid image", bad_img.data)

        # Student A reports LOST Wireless Earbuds with valid PNG image
        lost_title = f"Earbuds {self.run_tag}"
        res_lost = self.client_a.post(
            "/report",
            data={
                "item_type": "LOST",
                "title": lost_title,
                "category": "Electronics",
                "item_date": "2026-12-10",
                "location": "College Library",
                "description": "Black wireless earbuds lost near study desks.",
                "tags": f"earbuds, wireless, black, tag_{self.run_tag}",
                "image": (io.BytesIO(VALID_PNG_BYTES), "earbuds.png"),
            },
            content_type="multipart/form-data",
            follow_redirects=False,
        )
        self.assertEqual(res_lost.status_code, 302)
        lost_row = fetch_one("SELECT item_id, image_path FROM ITEMS WHERE title = %s", (lost_title,))
        self.assertIsNotNone(lost_row)
        self.assertIsNotNone(lost_row["image_path"])
        self.__class__.lost_id_1 = lost_row["item_id"]
        self.__class__.created_item_ids.append(lost_row["item_id"])
        self.__class__.uploaded_files.append(lost_row["image_path"])
        self.assertTrue(os.path.exists(os.path.join(app.config["UPLOAD_FOLDER"], lost_row["image_path"])))

        # Student B reports FOUND Earbuds Case (shares 4 tags including unique run tag)
        found_title = f"Found Case {self.run_tag}"
        res_found = self.client_b.post(
            "/report",
            data={
                "item_type": "FOUND",
                "title": found_title,
                "category": "Electronics",
                "item_date": "2026-12-10",
                "location": "Reading Hall",
                "description": "Found black wireless earbuds in a charging case.",
                "tags": f"earbuds, black, wireless, case, tag_{self.run_tag}",
            },
            follow_redirects=False,
        )
        self.assertEqual(res_found.status_code, 302)
        found_row = fetch_one("SELECT item_id FROM ITEMS WHERE title = %s", (found_title,))
        self.assertIsNotNone(found_row)
        self.__class__.found_id_1 = found_row["item_id"]
        self.__class__.created_item_ids.append(found_row["item_id"])

    def test_05_matching_common_tags_and_both_reporting_orders(self):
        # Order 1: LOST first, FOUND second -> FOUND details show LOST match
        found_page = self.client_b.get(f"/items/{self.found_id_1}")
        self.assertEqual(found_page.status_code, 200)
        self.assertIn(f"Earbuds {self.run_tag}".encode(), found_page.data)
        self.assertIn(b"4 matching keywords", found_page.data)

        # Order 2: FOUND first, LOST second
        found_rev_title = f"Found Bottle Rev {self.run_tag}"
        self.client_b.post(
            "/report",
            data={
                "item_type": "FOUND",
                "title": found_rev_title,
                "category": "Accessories",
                "item_date": "2026-12-11",
                "location": "Cafeteria",
                "description": "Blue steel water bottle found on table.",
                "tags": f"bottle, blue, rev_{self.run_tag}",
            },
        )
        found_rev = fetch_one("SELECT item_id FROM ITEMS WHERE title = %s", (found_rev_title,))
        self.__class__.created_item_ids.append(found_rev["item_id"])

        lost_rev_title = f"Lost Bottle Rev {self.run_tag}"
        res_rev = self.client_a.post(
            "/report",
            data={
                "item_type": "LOST",
                "title": lost_rev_title,
                "category": "Accessories",
                "item_date": "2026-12-11",
                "location": "Cafeteria",
                "description": "Missing blue water bottle.",
                "tags": f"bottle, blue, rev_{self.run_tag}",
            },
            follow_redirects=True,
        )
        lost_rev = fetch_one("SELECT item_id FROM ITEMS WHERE title = %s", (lost_rev_title,))
        self.__class__.created_item_ids.append(lost_rev["item_id"])
        self.assertEqual(res_rev.status_code, 200)
        self.assertIn(found_rev_title.encode(), res_rev.data)
        self.assertIn(b"3 matching keywords", res_rev.data)

    def test_06_contact_privacy_on_public_listings(self):
        for route in ("/lost-items", "/found-items", f"/items/{self.found_id_1}", f"/items/{self.lost_id_1}"):
            resp = self.client_a.get(route)
            self.assertNotIn(self.email_b.encode(), resp.data)
            self.assertNotIn(self.phone_b.encode(), resp.data)

    def test_07_claim_submission_and_duplicate_prevention(self):
        # Student B cannot claim using Student A's lost item
        unauth = self.client_b.post(
            "/claims/submit",
            data={"lost_item_id": self.lost_id_1, "found_item_id": self.found_id_1},
            follow_redirects=True,
        )
        self.assertIn(b"Only the owner of the LOST report can submit a claim", unauth.data)

        # Student A submits valid claim
        ok_claim = self.client_a.post(
            "/claims/submit",
            data={"lost_item_id": self.lost_id_1, "found_item_id": self.found_id_1},
            follow_redirects=True,
        )
        self.assertIn(b"Claim submitted!", ok_claim.data)

        claim_row = fetch_one(
            "SELECT claim_id, claim_status FROM CLAIMS WHERE lost_item_id = %s AND found_item_id = %s",
            (self.lost_id_1, self.found_id_1),
        )
        self.assertIsNotNone(claim_row)
        self.assertEqual(claim_row["claim_status"], "PENDING")
        self.__class__.claim_id_1 = claim_row["claim_id"]

        # Duplicate claim blocked
        dup_claim = self.client_a.post(
            "/claims/submit",
            data={"lost_item_id": self.lost_id_1, "found_item_id": self.found_id_1},
            follow_redirects=True,
        )
        self.assertIn(b"already submitted a claim", dup_claim.data)

    def test_08_verification_qa_access_controls_and_rejection(self):
        # Claimant (Student A) cannot create verification questions
        bad_ask = self.client_a.post(
            f"/claims/{self.claim_id_1}/ask",
            data={"question_text": "Unauthorized question?"},
            follow_redirects=True,
        )
        self.assertIn(b"Only the finder", bad_ask.data)

        # Finder (Student B) asks Question 1
        ask1 = self.client_b.post(
            f"/claims/{self.claim_id_1}/ask",
            data={"question_text": "What color sticker is inside the lid?", "answer_text": "Silver"},
            follow_redirects=True,
        )
        self.assertIn(b"Verification question sent", ask1.data)

        q1 = fetch_one(
            "SELECT question_id FROM VERIFICATION_QUESTIONS WHERE claim_id = %s ORDER BY question_id DESC LIMIT 1",
            (self.claim_id_1,),
        )

        # Contact details still hidden from Student A & private finder note hidden
        claims_a = self.client_a.get("/claims")
        self.assertNotIn(self.email_b.encode(), claims_a.data)
        self.assertNotIn(self.phone_b.encode(), claims_a.data)
        self.assertNotIn(b"Private expected note", claims_a.data)

        # Finder (Student B) cannot answer their own question
        bad_ans = self.client_b.post(
            f"/verification/{q1['question_id']}/answer",
            data={"claimant_answer": "Silver"},
            follow_redirects=True,
        )
        self.assertIn(b"Only the claimant", bad_ans.data)

        # Claimant submits wrong answer, Finder rejects it
        self.client_a.post(
            f"/verification/{q1['question_id']}/answer",
            data={"claimant_answer": "Neon green"},
        )
        rej = self.client_b.post(
            f"/verification/{q1['question_id']}/review",
            data={"decision": "REJECT"},
            follow_redirects=True,
        )
        self.assertIn(b"Answer rejected", rej.data)

        # Contact still hidden after rejection
        claims_a_after_rej = self.client_a.get("/claims")
        self.assertNotIn(self.email_b.encode(), claims_a_after_rej.data)
        self.assertNotIn(self.phone_b.encode(), claims_a_after_rej.data)

    def test_09_verification_acceptance_and_contact_sharing(self):
        # Finder asks follow-up Question 2
        self.client_b.post(
            f"/claims/{self.claim_id_1}/ask",
            data={"question_text": "Which side of the charging port has a scratch?"},
        )
        q2 = fetch_one(
            "SELECT question_id FROM VERIFICATION_QUESTIONS WHERE claim_id = %s ORDER BY question_id DESC LIMIT 1",
            (self.claim_id_1,),
        )

        # Claimant answers accurately, Finder accepts
        self.client_a.post(
            f"/verification/{q2['question_id']}/answer",
            data={"claimant_answer": "Right side near the USB-C port"},
        )
        acc = self.client_b.post(
            f"/verification/{q2['question_id']}/review",
            data={"decision": "ACCEPT"},
            follow_redirects=True,
        )
        self.assertIn(b"Verification accepted!", acc.data)

        # Claim is VERIFIED, items are STILL ACTIVE (not resolved until handover)
        claim_row = fetch_one("SELECT claim_status FROM CLAIMS WHERE claim_id = %s", (self.claim_id_1,))
        self.assertEqual(claim_row["claim_status"], "VERIFIED")
        lost_row = fetch_one("SELECT status FROM ITEMS WHERE item_id = %s", (self.lost_id_1,))
        found_row = fetch_one("SELECT status FROM ITEMS WHERE item_id = %s", (self.found_id_1,))
        self.assertEqual(lost_row["status"], "ACTIVE")
        self.assertEqual(found_row["status"], "ACTIVE")

        # Contact details ARE now revealed to verified claimant
        claims_a = self.client_a.get("/claims")
        self.assertIn(self.email_b.encode(), claims_a.data)
        self.assertIn(self.phone_b.encode(), claims_a.data)

    def test_10_handover_completion_and_resolution(self):
        # Step 1: Finder confirms handover -> AWAITING_HANDOVER, items still ACTIVE
        h1 = self.client_b.post(f"/claims/{self.claim_id_1}/handover", follow_redirects=True)
        self.assertIn(b"Waiting for the other student", h1.data)
        c_mid = fetch_one("SELECT claim_status FROM CLAIMS WHERE claim_id = %s", (self.claim_id_1,))
        self.assertEqual(c_mid["claim_status"], "AWAITING_HANDOVER")

        # Step 2: Claimant confirms handover -> COMPLETED, both items RESOLVED
        h2 = self.client_a.post(f"/claims/{self.claim_id_1}/handover", follow_redirects=True)
        self.assertIn(b"Both LOST and FOUND reports are now marked RESOLVED", h2.data)

        c_end = fetch_one("SELECT claim_status FROM CLAIMS WHERE claim_id = %s", (self.claim_id_1,))
        self.assertEqual(c_end["claim_status"], "COMPLETED")

        items_end = fetch_all(
            "SELECT status FROM ITEMS WHERE item_id IN (%s, %s)",
            (self.lost_id_1, self.found_id_1),
        )
        self.assertEqual([r["status"] for r in items_end], ["RESOLVED", "RESOLVED"])

        # Resolved items excluded from active listings & cannot be claimed again
        lost_list = self.client_a.get("/lost-items")
        found_list = self.client_a.get("/found-items")
        self.assertNotIn(f"Earbuds {self.run_tag}".encode(), lost_list.data)
        self.assertNotIn(f"Found Case {self.run_tag}".encode(), found_list.data)

        reclaim = self.client_a.post(
            "/claims/submit",
            data={"lost_item_id": self.lost_id_1, "found_item_id": self.found_id_1},
            follow_redirects=True,
        )
        self.assertIn(b"Resolved items cannot be claimed", reclaim.data)


if __name__ == "__main__":
    unittest.main(verbosity=2)

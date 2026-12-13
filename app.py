"""FINDBACK - Smart Campus Lost & Found Matchmaking System (Phase 4: Full Integration)."""

from datetime import date
from functools import wraps
import os
import re
import uuid
from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
import pymysql
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from config import Config
from database.db_connection import execute_write, fetch_all, fetch_one, test_db_connection
from database.queries import (
    ITEM_CATEGORIES,
    ask_verification_question,
    confirm_claim_handover,
    create_claim_transaction,
    create_item_with_tags,
    delete_active_item,
    get_claims_for_user,
    get_dashboard_stats,
    get_filtered_active_items,
    get_item_by_id,
    get_matches_for_item,
    get_recent_items,
    get_recent_resolved_cases,
    get_user_activity_summary,
    get_user_pending_verifications,
    get_user_potential_matches,
    get_user_reports,
    review_verification_answer,
    submit_verification_answer,
)

app = Flask(__name__)
app.config.from_object(Config)

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_ALLOWED_REGEX = re.compile(r"^[0-9+\-\s()]{10,20}$")


def login_required(view_func):
    """Restrict access to routes that require an authenticated student session."""

    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access your dashboard.", "error")
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)

    return wrapped_view


def validate_phone(phone_number):
    """Return True if phone number contains 10-15 digits and safe characters."""
    digits_only = re.sub(r"\D", "", phone_number)
    return bool(PHONE_ALLOWED_REGEX.match(phone_number) and 10 <= len(digits_only) <= 15)


def validate_registration(name, email, phone_number, password, confirm_password):
    """Validate all student registration inputs on the server side."""
    errors = []

    if len(name) < 2 or len(name) > 100:
        errors.append("Full name must be between 2 and 100 characters.")

    if not EMAIL_REGEX.match(email) or len(email) > 150:
        errors.append("Please enter a valid college email address.")

    if not validate_phone(phone_number):
        errors.append("Please enter a valid phone number (10 to 15 digits).")

    if len(password) < 8:
        errors.append("Password must be at least 8 characters long.")

    if password != confirm_password:
        errors.append("Password and confirm password do not match.")

    return errors


def normalize_tags(raw_tags):
    """Split comma-separated tags into unique, lowercase, trimmed tags (max 50 chars each)."""
    seen = set()
    cleaned = []
    for part in raw_tags.split(","):
        tag = re.sub(r"\s+", " ", part.strip().lower())
        if tag and len(tag) <= 50 and tag not in seen:
            seen.add(tag)
            cleaned.append(tag)
    return cleaned


def is_valid_image_signature(file_stream, ext):
    """Verify actual magic bytes of uploaded images to block disguised non-image files."""
    header = file_stream.read(16)
    file_stream.seek(0)
    if ext == "png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in ("jpg", "jpeg"):
        return header.startswith(b"\xff\xd8\xff")
    if ext == "webp":
        return len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    return False


def validate_and_save_image(file_storage):
    """Validate uploaded image extension & content, save with UUID filename, and return filename."""
    if not file_storage or not file_storage.filename:
        return None, None

    safe_name = secure_filename(file_storage.filename)
    if "." not in safe_name:
        return None, "Uploaded file must have a valid image extension (.png, .jpg, .jpeg, .webp)."

    ext = safe_name.rsplit(".", 1)[1].lower()
    if ext not in app.config["ALLOWED_EXTENSIONS"]:
        return None, "Invalid image format. Allowed types: PNG, JPG, JPEG, WEBP."

    if not is_valid_image_signature(file_storage.stream, ext):
        return None, "The uploaded file does not appear to be a valid image."

    unique_filename = f"{uuid.uuid4().hex}.{ext}"
    dest_path = os.path.join(app.config["UPLOAD_FOLDER"], unique_filename)
    file_storage.save(dest_path)
    return unique_filename, None


@app.errorhandler(413)
def file_too_large(_error):
    """Handle uploads exceeding MAX_CONTENT_LENGTH cleanly."""
    flash("Uploaded image exceeds the 5 MB size limit.", "error")
    return redirect(url_for("report_item"))


@app.route("/")
def index():
    """Redirect authenticated students to the dashboard, otherwise to login."""
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/health")
def health():
    """Diagnostic endpoint to confirm Flask can connect to MariaDB."""
    try:
        info = test_db_connection()
        return jsonify({"status": "ok", "database": info["db_name"], "version": info["db_version"]})
    except Exception as exc:
        return jsonify({"status": "error", "message": str(exc)}), 500


@app.route("/uploads/<path:filename>")
@login_required
def uploaded_file(filename):
    """Serve uploaded item photographs safely for authenticated students."""
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


@app.route("/register", methods=["GET", "POST"])
def register():
    """Register a new college student account with hashed password storage."""
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    form_data = {"name": "", "email": "", "phone_number": ""}

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone_number = request.form.get("phone_number", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        form_data = {"name": name, "email": email, "phone_number": phone_number}

        errors = validate_registration(name, email, phone_number, password, confirm_password)
        if errors:
            for err in errors:
                flash(err, "error")
            return render_template("register.html", form_data=form_data), 400

        existing_user = fetch_one("SELECT user_id FROM USERS WHERE email = %s", (email,))
        if existing_user:
            flash("An account with that college email already exists.", "error")
            return render_template("register.html", form_data=form_data), 409

        password_hash = generate_password_hash(password)

        try:
            execute_write(
                """
                INSERT INTO USERS (name, email, phone_number, password_hash)
                VALUES (%s, %s, %s, %s)
                """,
                (name, email, phone_number, password_hash),
            )
        except pymysql.err.IntegrityError:
            flash("An account with that college email already exists.", "error")
            return render_template("register.html", form_data=form_data), 409

        flash("Registration successful! Please log in with your credentials.", "success")
        return redirect(url_for("login"))

    return render_template("register.html", form_data=form_data)


@app.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate a student and start a Flask session."""
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    email = ""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Please enter both your email and password.", "error")
            return render_template("login.html", email=email), 400

        user = fetch_one(
            """
            SELECT user_id, name, email, password_hash
            FROM USERS
            WHERE email = %s
            """,
            (email,),
        )

        if not user or not check_password_hash(user["password_hash"], password):
            flash("Invalid email or password.", "error")
            return render_template("login.html", email=email), 401

        session.clear()
        session["user_id"] = user["user_id"]
        session["user_name"] = user["name"]
        session["user_email"] = user["email"]

        flash(f"Welcome back, {user['name']}!", "success")
        return redirect(url_for("dashboard"))

    return render_template("login.html", email=email)


@app.route("/logout", methods=["GET", "POST"])
def logout():
    """Clear the student's session and redirect to the login page."""
    session.clear()
    flash("You have been logged out safely.", "success")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    """Overview dashboard displaying real MariaDB statistics, matches, and activity."""
    user_id = session["user_id"]
    current_user = fetch_one(
        "SELECT user_id, name, email, phone_number, created_at FROM USERS WHERE user_id = %s",
        (user_id,),
    )
    stats = get_dashboard_stats()
    potential_matches = get_user_potential_matches(user_id)
    pending_verifications = get_user_pending_verifications(user_id)
    recent_lost = get_recent_items("LOST")
    recent_found = get_recent_items("FOUND")
    resolved_cases = get_recent_resolved_cases()

    return render_template(
        "dashboard.html",
        user=current_user,
        stats=stats,
        potential_matches=potential_matches,
        pending_verifications=pending_verifications,
        recent_lost=recent_lost,
        recent_found=recent_found,
        resolved_cases=resolved_cases,
    )


@app.route("/lost-items")
@login_required
def lost_items():
    """Browse active lost item listings with search and category filters."""
    search_q = request.args.get("q", "").strip()
    selected_category = request.args.get("category", "").strip()
    items = get_filtered_active_items("LOST", search_q=search_q, category=selected_category)
    return render_template(
        "lost_items.html",
        items=items,
        categories=ITEM_CATEGORIES,
        search_q=search_q,
        selected_category=selected_category,
    )


@app.route("/found-items")
@login_required
def found_items():
    """Browse active found item listings with search and category filters."""
    search_q = request.args.get("q", "").strip()
    selected_category = request.args.get("category", "").strip()
    items = get_filtered_active_items("FOUND", search_q=search_q, category=selected_category)
    return render_template(
        "found_items.html",
        items=items,
        categories=ITEM_CATEGORIES,
        search_q=search_q,
        selected_category=selected_category,
    )


@app.route("/report", methods=["GET", "POST"])
@login_required
def report_item():
    """Create a new LOST or FOUND report with tags, optional photo, and immediate SQL matching."""
    default_type = request.args.get("type", "LOST").upper()
    if default_type not in ("LOST", "FOUND"):
        default_type = "LOST"

    form_data = {
        "title": "",
        "category": "",
        "item_date": date.today().isoformat(),
        "location": "",
        "description": "",
        "tags": "",
    }

    if request.method == "POST":
        item_type = request.form.get("item_type", "LOST").strip().upper()
        title = request.form.get("title", "").strip()
        category = request.form.get("category", "").strip()
        item_date = request.form.get("item_date", "").strip()
        location = request.form.get("location", "").strip()
        description = request.form.get("description", "").strip()
        raw_tags = request.form.get("tags", "")

        default_type = item_type if item_type in ("LOST", "FOUND") else "LOST"
        form_data = {
            "title": title,
            "category": category,
            "item_date": item_date,
            "location": location,
            "description": description,
            "tags": raw_tags,
        }

        errors = []
        if item_type not in ("LOST", "FOUND"):
            errors.append("Please select whether the item was LOST or FOUND.")
        if len(title) < 2 or len(title) > 150:
            errors.append("Item title must be between 2 and 150 characters.")
        if category not in ITEM_CATEGORIES:
            errors.append("Please choose a valid category.")
        if not item_date:
            errors.append("Please provide the date lost or found.")
        else:
            try:
                date.fromisoformat(item_date)
            except ValueError:
                errors.append("Please enter a valid date (YYYY-MM-DD).")
        if len(location) < 2 or len(location) > 150:
            errors.append("Campus location must be between 2 and 150 characters.")
        if len(description) < 5:
            errors.append("Please provide a short description (at least 5 characters).")

        tags = normalize_tags(raw_tags)
        if not tags:
            errors.append("Please enter at least one comma-separated keyword/tag for SQL matching.")

        image_file = request.files.get("image")
        image_filename = None
        if not errors and image_file and image_file.filename:
            image_filename, img_err = validate_and_save_image(image_file)
            if img_err:
                errors.append(img_err)

        if errors:
            for err in errors:
                flash(err, "error")
            return render_template(
                "report_item.html",
                default_type=default_type,
                categories=ITEM_CATEGORIES,
                form_data=form_data,
            ), 400

        try:
            new_item_id = create_item_with_tags(
                user_id=session["user_id"],
                item_type=item_type,
                title=title,
                description=description,
                category=category,
                location=location,
                item_date=item_date,
                image_path=image_filename,
                tags=tags,
            )
        except Exception:
            if image_filename:
                saved_path = os.path.join(app.config["UPLOAD_FOLDER"], image_filename)
                if os.path.exists(saved_path):
                    os.remove(saved_path)
            raise

        matches = get_matches_for_item(new_item_id)
        if matches:
            flash(
                f"Report submitted! FINDBACK's SQL engine found {len(matches)} potential match(es) below.",
                "success",
            )
        else:
            flash("Report submitted! You'll see matches automatically when a matching opposite report is filed.", "success")
        return redirect(url_for("item_details", item_id=new_item_id))

    return render_template(
        "report_item.html",
        default_type=default_type,
        categories=ITEM_CATEGORIES,
        form_data=form_data,
    )


@app.route("/my-reports")
@login_required
def my_reports():
    """List the logged-in student's own active and resolved reports."""
    my_items = get_user_reports(session["user_id"])
    return render_template("my_reports.html", my_items=my_items)


@app.route("/items/<int:item_id>")
@login_required
def item_details(item_id):
    """Display full item details and SQL-based opposite-type match suggestions."""
    item = get_item_by_id(item_id)
    if not item:
        abort(404)

    matches = get_matches_for_item(item_id) if item["status"] == "ACTIVE" else []
    my_active_lost = fetch_all(
        """
        SELECT item_id, title, item_date
        FROM ITEMS
        WHERE user_id = %s AND item_type = 'LOST' AND status = 'ACTIVE'
        ORDER BY created_at DESC
        """,
        (session["user_id"],),
    )

    return render_template(
        "item_details.html",
        item=item,
        matches=matches,
        my_active_lost=my_active_lost,
    )


@app.route("/items/<int:item_id>/delete", methods=["POST"])
@login_required
def delete_item(item_id):
    """Allow the owner to delete an active unclaimed report."""
    ok, message, image_path = delete_active_item(item_id, session["user_id"])
    if ok:
        if image_path:
            full_path = os.path.join(app.config["UPLOAD_FOLDER"], image_path)
            if os.path.exists(full_path):
                os.remove(full_path)
        flash(message, "success")
        return redirect(url_for("my_reports"))

    flash(message, "error")
    return redirect(url_for("item_details", item_id=item_id))


@app.route("/claims")
@login_required
def claims():
    """Display claimant and finder verification queues."""
    claimant_claims, finder_claims = get_claims_for_user(session["user_id"])
    return render_template(
        "claims.html",
        claimant_claims=claimant_claims,
        finder_claims=finder_claims,
    )


@app.route("/claims/submit", methods=["POST"])
@login_required
def submit_claim():
    """Submit a claim linking the student's active LOST report to an active FOUND report."""
    try:
        lost_item_id = int(request.form.get("lost_item_id", ""))
        found_item_id = int(request.form.get("found_item_id", ""))
    except ValueError:
        flash("Invalid lost or found item selection.", "error")
        return redirect(request.referrer or url_for("found_items"))

    ok, message = create_claim_transaction(session["user_id"], lost_item_id, found_item_id)
    flash(message, "success" if ok else "error")
    if ok:
        return redirect(url_for("claims"))
    return redirect(request.referrer or url_for("item_details", item_id=found_item_id))


@app.route("/claims/<int:claim_id>/ask", methods=["POST"])
@login_required
def ask_verification(claim_id):
    """Allow the finder to submit a private verification question for a claim."""
    question_text = request.form.get("question_text", "").strip()
    answer_text = request.form.get("answer_text", "").strip()

    if len(question_text) < 5:
        flash("Verification question must be at least 5 characters long.", "error")
        return redirect(url_for("claims"))

    ok, message = ask_verification_question(claim_id, session["user_id"], question_text, answer_text)
    flash(message, "success" if ok else "error")
    return redirect(url_for("claims"))


@app.route("/verification/<int:question_id>/answer", methods=["POST"])
@login_required
def answer_verification(question_id):
    """Allow the claimant to submit an answer to the finder's verification question."""
    claimant_answer = request.form.get("claimant_answer", "").strip()
    if not claimant_answer:
        flash("Please enter your answer before submitting.", "error")
        return redirect(url_for("claims"))

    ok, message = submit_verification_answer(question_id, session["user_id"], claimant_answer)
    flash(message, "success" if ok else "error")
    return redirect(url_for("claims"))


@app.route("/verification/<int:question_id>/review", methods=["POST"])
@login_required
def review_verification(question_id):
    """Allow the finder to manually accept or reject the claimant's answer."""
    decision = request.form.get("decision", "").strip().upper()
    if decision not in ("ACCEPT", "REJECT"):
        flash("Invalid verification review decision.", "error")
        return redirect(url_for("claims"))

    ok, message = review_verification_answer(question_id, session["user_id"], decision)
    flash(message, "success" if ok else "error")
    return redirect(url_for("claims"))


@app.route("/claims/<int:claim_id>/handover", methods=["POST"])
@login_required
def confirm_handover(claim_id):
    """Confirm physical handover; marks both items RESOLVED once both parties confirm."""
    ok, message = confirm_claim_handover(claim_id, session["user_id"])
    flash(message, "success" if ok else "error")
    return redirect(url_for("claims"))


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    """Display and update the student's profile details."""
    user_id = session["user_id"]
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone_number = request.form.get("phone_number", "").strip()

        errors = []
        if len(name) < 2 or len(name) > 100:
            errors.append("Full name must be between 2 and 100 characters.")
        if not validate_phone(phone_number):
            errors.append("Please enter a valid phone number (10 to 15 digits).")

        if errors:
            for err in errors:
                flash(err, "error")
        else:
            execute_write(
                "UPDATE USERS SET name = %s, phone_number = %s WHERE user_id = %s",
                (name, phone_number, user_id),
            )
            session["user_name"] = name
            flash("Profile details updated.", "success")
            return redirect(url_for("profile"))

    current_user = fetch_one(
        "SELECT user_id, name, email, phone_number, created_at FROM USERS WHERE user_id = %s",
        (user_id,),
    )
    activity = get_user_activity_summary(user_id)
    return render_template("profile.html", user=current_user, activity=activity)


if __name__ == "__main__":
    app.run(debug=Config.FLASK_ENV != "production")

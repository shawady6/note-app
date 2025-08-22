from flask import Flask, request, jsonify, render_template, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import inspect
import os, logging

app = Flask(__name__)

# ---- Logging ----
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

@app.before_request
def _log_request():
    logger.info("Request: %s %s", request.method, request.path)

# ---- DB Config ----
DB_USER = os.getenv("DB_USER", "note_user")
DB_PASSWORD = os.getenv("DB_PASSWORD", "strongpassword")
DB_HOST = os.getenv("DB_HOST", "db")
DB_NAME = os.getenv("DB_NAME", "notes_db")

# Use PyMySQL driver (pure Python)
app.config["SQLALCHEMY_DATABASE_URI"] = f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}/{DB_NAME}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

class Note(db.Model):
    __tablename__ = "notes"
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now())

def migrations_applied():
    try:
        return inspect(db.engine).has_table("notes")
    except Exception as e:
        logger.error("Inspector error: %s", e)
        return False

@app.before_request
def ensure_tables():
    # لو الجداول لسه متعملتش، متعملش create أثناء healthz عشان الشرط يفضل مضبوط
    if request.path != "/healthz":
        try:
            if not migrations_applied():
                logger.info("Creating tables ...")
                db.create_all()
        except Exception as e:
            logger.error("Create tables failed: %s", e)

@app.route("/", methods=["GET"])
def index():
    notes = Note.query.order_by(Note.id.desc()).all()
    return render_template("index.html", notes=notes)

@app.route("/notes", methods=["POST"])
def add_note():
    data = request.get_json(silent=True) or request.form
    content = (data or {}).get("content")
    if not content:
        return jsonify({"error": "Content required"}), 400
    note = Note(content=content)
    db.session.add(note)
    db.session.commit()

    # لو جاي من فورم، رجّع للصفحة الرئيسية
    if request.content_type is None or "application/json" not in request.content_type:
        return redirect(url_for("index"))
    return jsonify({"id": note.id, "content": note.content, "created_at": note.created_at}), 201

@app.route("/notes", methods=["GET"])
def list_notes():
    notes = Note.query.order_by(Note.id.desc()).all()
    return jsonify([
        {"id": n.id, "content": n.content, "created_at": (n.created_at.isoformat() if n.created_at else None)}
        for n in notes
    ])

@app.route("/healthz", methods=["GET"])
def health():
    try:
        # DB reachable?
        db.session.execute(db.text("SELECT 1"))
        # Migrations applied?
        if not migrations_applied():
            return jsonify({"status": "error", "reason": "migrations_not_applied"}), 503
        return jsonify({"status": "ok"}), 200
    except Exception as e:
        logger.error("Health check failed: %s", e)
        return jsonify({"status": "error", "reason": str(e)}), 503

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)

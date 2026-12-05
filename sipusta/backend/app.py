"""SiPusta - Backend REST API (Flask).
Tanpa database: seluruh data disimpan di memori sebagai dict/list (format JSON).
Komunikasi dengan frontend memakai protokol HTTP.
"""
import secrets
from datetime import date, timedelta

from flask import Flask, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)

LOAN_DAYS = 7          # lama peminjaman (hari)
FINE_PER_DAY = 1000    # denda per hari keterlambatan (Rp)

# ---------------------------------------------------------------- data (in-memory)
USERS = {
    "admin": {"username": "admin", "name": "Petugas Utama",
              "password": generate_password_hash("admin123")},
}
TOKENS = {}  # token -> username

BOOKS = {
    1: {"id": 1, "title": "Laskar Pelangi", "author": "Andrea Hirata", "stock": 3},
    2: {"id": 2, "title": "Bumi Manusia", "author": "Pramoedya Ananta Toer", "stock": 2},
    3: {"id": 3, "title": "Negeri 5 Menara", "author": "Ahmad Fuadi", "stock": 4},
    4: {"id": 4, "title": "Dasar-Dasar Pemrograman", "author": "Budi Santoso", "stock": 1},
}
MEMBERS = {
    1: {"id": 1, "name": "Andi Pratama", "phone": "081200000001", "address": "Magelang"},
    2: {"id": 2, "name": "Siti Rahma", "phone": "081200000002", "address": "Purwokerto"},
    3: {"id": 3, "name": "Dewi Lestari", "phone": "081200000003", "address": "Bandung"},
}
_today = date.today()
LOANS = {
    1: {"id": 1, "book_id": 1, "member_id": 1,
        "loan_date": str(_today - timedelta(days=12)),
        "due_date": str(_today - timedelta(days=5)),
        "return_date": None, "fine": 0},
    2: {"id": 2, "book_id": 3, "member_id": 2,
        "loan_date": str(_today - timedelta(days=2)),
        "due_date": str(_today + timedelta(days=5)),
        "return_date": None, "fine": 0},
}
_next = {"book": 5, "member": 4, "loan": 3}


# ---------------------------------------------------------------- util
@app.after_request
def add_cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
    return resp


@app.route("/api/<path:_>", methods=["OPTIONS"])
def preflight(_):
    return ("", 204)


def err(msg, code=400):
    return jsonify({"error": msg}), code


def current_user():
    auth = request.headers.get("Authorization", "")
    token = auth.replace("Bearer ", "", 1)
    return TOKENS.get(token)


def login_required(fn):
    from functools import wraps

    @wraps(fn)
    def wrapper(*a, **kw):
        if not current_user():
            return err("Silakan login terlebih dahulu", 401)
        return fn(*a, **kw)
    return wrapper


def compute_fine(loan, until=None):
    until = until or date.today()
    late = (until - date.fromisoformat(loan["due_date"])).days
    return max(late, 0) * FINE_PER_DAY


def is_overdue(loan):
    return loan["return_date"] is None and date.today() > date.fromisoformat(loan["due_date"])


def loan_view(loan):
    book = BOOKS.get(loan["book_id"], {})
    member = MEMBERS.get(loan["member_id"], {})
    v = dict(loan)
    v["book_title"] = book.get("title", "(buku dihapus)")
    v["member_name"] = member.get("name", "(anggota dihapus)")
    v["overdue"] = is_overdue(loan)
    v["fine"] = compute_fine(loan) if v["overdue"] else loan["fine"]
    return v


# ---------------------------------------------------------------- auth
@app.post("/api/auth/register")
def register():
    d = request.get_json(silent=True) or {}
    username, name, pw = (d.get("username") or "").strip(), (d.get("name") or "").strip(), d.get("password") or ""
    if not username or not name or len(pw) < 6:
        return err("Nama, username, dan password (min. 6 karakter) wajib diisi")
    if username in USERS:
        return err("Username sudah dipakai", 409)
    USERS[username] = {"username": username, "name": name, "password": generate_password_hash(pw)}
    return jsonify({"message": "Registrasi berhasil"}), 201


@app.post("/api/auth/login")
def login():
    d = request.get_json(silent=True) or {}
    u = USERS.get((d.get("username") or "").strip())
    if not u or not check_password_hash(u["password"], d.get("password") or ""):
        return err("Username atau password salah", 401)
    token = secrets.token_hex(16)
    TOKENS[token] = u["username"]
    return jsonify({"token": token, "name": u["name"]})


@app.post("/api/auth/logout")
def logout():
    TOKENS.pop(request.headers.get("Authorization", "").replace("Bearer ", "", 1), None)
    return jsonify({"message": "Logout berhasil"})


# ---------------------------------------------------------------- books (CRUD + cari)
@app.get("/api/books")
def list_books():  # publik: anggota boleh mencari buku
    q = (request.args.get("q") or "").lower()
    items = [b for b in BOOKS.values() if q in b["title"].lower() or q in b["author"].lower()]
    return jsonify([dict(b, available=b["stock"] > 0) for b in items])


@app.get("/api/books/<int:bid>")
def get_book(bid):
    b = BOOKS.get(bid)
    return jsonify(b) if b else err("Buku tidak ditemukan", 404)


@app.post("/api/books")
@login_required
def create_book():
    d = request.get_json(silent=True) or {}
    title, author = (d.get("title") or "").strip(), (d.get("author") or "").strip()
    try:
        stock = int(d.get("stock", 0))
    except (TypeError, ValueError):
        return err("Stok harus berupa angka")
    if not title or not author or stock < 0:
        return err("Judul, penulis, dan stok (>= 0) wajib diisi")
    bid = _next["book"]; _next["book"] += 1
    BOOKS[bid] = {"id": bid, "title": title, "author": author, "stock": stock}
    return jsonify(BOOKS[bid]), 201


@app.put("/api/books/<int:bid>")
@login_required
def update_book(bid):
    b = BOOKS.get(bid)
    if not b:
        return err("Buku tidak ditemukan", 404)
    d = request.get_json(silent=True) or {}
    try:
        stock = int(d.get("stock", b["stock"]))
    except (TypeError, ValueError):
        return err("Stok harus berupa angka")
    if stock < 0:
        return err("Stok tidak boleh negatif")
    b.update(title=(d.get("title") or b["title"]).strip(),
             author=(d.get("author") or b["author"]).strip(), stock=stock)
    return jsonify(b)


@app.delete("/api/books/<int:bid>")
@login_required
def delete_book(bid):
    if bid not in BOOKS:
        return err("Buku tidak ditemukan", 404)
    if any(l["book_id"] == bid and l["return_date"] is None for l in LOANS.values()):
        return err("Buku sedang dipinjam, tidak bisa dihapus", 409)
    del BOOKS[bid]
    return jsonify({"message": "Buku dihapus"})


# ---------------------------------------------------------------- members (CRUD)
@app.get("/api/members")
@login_required
def list_members():
    return jsonify(list(MEMBERS.values()))


@app.get("/api/members/<int:mid>")
@login_required
def get_member(mid):
    m = MEMBERS.get(mid)
    return jsonify(m) if m else err("Anggota tidak ditemukan", 404)


@app.post("/api/members")
@login_required
def create_member():
    d = request.get_json(silent=True) or {}
    name = (d.get("name") or "").strip()
    if not name:
        return err("Nama anggota wajib diisi")
    mid = _next["member"]; _next["member"] += 1
    MEMBERS[mid] = {"id": mid, "name": name, "phone": (d.get("phone") or "").strip(),
                    "address": (d.get("address") or "").strip()}
    return jsonify(MEMBERS[mid]), 201


@app.put("/api/members/<int:mid>")
@login_required
def update_member(mid):
    m = MEMBERS.get(mid)
    if not m:
        return err("Anggota tidak ditemukan", 404)
    d = request.get_json(silent=True) or {}
    for k in ("name", "phone", "address"):
        if k in d and str(d[k]).strip():
            m[k] = str(d[k]).strip()
    return jsonify(m)


@app.delete("/api/members/<int:mid>")
@login_required
def delete_member(mid):
    if mid not in MEMBERS:
        return err("Anggota tidak ditemukan", 404)
    if any(l["member_id"] == mid and l["return_date"] is None for l in LOANS.values()):
        return err("Anggota masih memiliki pinjaman aktif", 409)
    del MEMBERS[mid]
    return jsonify({"message": "Anggota dihapus"})


# ---------------------------------------------------------------- loans (CRUD + pinjam/kembali/laporan)
@app.get("/api/loans")
@login_required
def list_loans():
    return jsonify([loan_view(l) for l in LOANS.values()])


@app.get("/api/loans/<int:lid>")
@login_required
def get_loan(lid):
    l = LOANS.get(lid)
    return jsonify(loan_view(l)) if l else err("Peminjaman tidak ditemukan", 404)


@app.post("/api/loans")
@login_required
def create_loan():
    """Fitur 'Pinjam buku' (melibatkan Book, Member, Loan)."""
    d = request.get_json(silent=True) or {}
    try:
        bid, mid = int(d.get("book_id")), int(d.get("member_id"))
    except (TypeError, ValueError):
        return err("book_id dan member_id wajib diisi")
    book, member = BOOKS.get(bid), MEMBERS.get(mid)
    if not book:
        return err("Buku tidak ditemukan", 404)
    if not member:
        return err("Anggota tidak ditemukan", 404)
    if book["stock"] < 1:
        return err("Stok buku habis", 409)
    book["stock"] -= 1
    lid = _next["loan"]; _next["loan"] += 1
    today = date.today()
    LOANS[lid] = {"id": lid, "book_id": bid, "member_id": mid, "loan_date": str(today),
                  "due_date": str(today + timedelta(days=LOAN_DAYS)),
                  "return_date": None, "fine": 0}
    return jsonify(loan_view(LOANS[lid])), 201


@app.put("/api/loans/<int:lid>")
@login_required
def update_loan(lid):
    l = LOANS.get(lid)
    if not l:
        return err("Peminjaman tidak ditemukan", 404)
    d = request.get_json(silent=True) or {}
    if "due_date" in d:
        try:
            date.fromisoformat(d["due_date"])
        except (TypeError, ValueError):
            return err("Format due_date harus YYYY-MM-DD")
        l["due_date"] = d["due_date"]
    return jsonify(loan_view(l))


@app.post("/api/loans/<int:lid>/return")
@login_required
def return_loan(lid):
    """Fitur 'Kembalikan buku' (melibatkan Loan, Book)."""
    l = LOANS.get(lid)
    if not l:
        return err("Peminjaman tidak ditemukan", 404)
    if l["return_date"]:
        return err("Buku sudah dikembalikan", 409)
    l["return_date"] = str(date.today())
    l["fine"] = compute_fine(l)
    if l["book_id"] in BOOKS:
        BOOKS[l["book_id"]]["stock"] += 1
    return jsonify(loan_view(l))


@app.delete("/api/loans/<int:lid>")
@login_required
def delete_loan(lid):
    l = LOANS.get(lid)
    if not l:
        return err("Peminjaman tidak ditemukan", 404)
    if l["return_date"] is None and l["book_id"] in BOOKS:
        BOOKS[l["book_id"]]["stock"] += 1  # pinjaman aktif dibatalkan -> stok kembali
    del LOANS[lid]
    return jsonify({"message": "Catatan peminjaman dihapus"})


@app.get("/api/reports/overdue")
@login_required
def overdue_report():
    """Laporan keterlambatan (melibatkan Loan, Member, Book)."""
    return jsonify([loan_view(l) for l in LOANS.values() if is_overdue(l)])


@app.get("/api/dashboard")
@login_required
def dashboard():
    return jsonify({
        "total_books": len(BOOKS),
        "total_stock": sum(b["stock"] for b in BOOKS.values()),
        "total_members": len(MEMBERS),
        "active_loans": sum(1 for l in LOANS.values() if l["return_date"] is None),
        "overdue_loans": sum(1 for l in LOANS.values() if is_overdue(l)),
    })


@app.get("/api/health")
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)

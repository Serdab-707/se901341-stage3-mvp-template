import sqlite3, pathlib
from contextlib import contextmanager
from werkzeug.security import generate_password_hash, check_password_hash
SCHEMA = pathlib.Path(__file__).parent.parent/'database'/'schema.sql'
class AppError(Exception): pass

# Data tier
def connect(path):
    c = sqlite3.connect(path, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    c.executescript(SCHEMA.read_text())
    return c
@contextmanager
def tx(c):
    c.execute('BEGIN IMMEDIATE')
    try:
        yield
        c.execute('COMMIT')
    except BaseException:
        c.execute('ROLLBACK'); raise
def one(c, q, *a): return c.execute(q, a).fetchone()

# Auth
def register(c, name, email, phone, pw, role='User'):
    if not all([name.strip(), email.strip(), phone.strip()]) or len(pw) < 6:
        raise AppError('عبّئ كل الحقول، وكلمة المرور 6 أحرف على الأقل')
    try:
        c.execute('INSERT INTO Users(full_name,email,phone,password_hash,role) VALUES(?,?,?,?,?)',
                  (name, email.lower(), phone, generate_password_hash(pw), role))
    except sqlite3.IntegrityError: raise AppError('البريد مسجل مسبقاً')
def login(c, email, pw):
    u = one(c, 'SELECT * FROM Users WHERE email=?', email.lower())
    if not u or not check_password_hash(u['password_hash'], pw): raise AppError('بيانات الدخول غير صحيحة')
    return u
def require_admin(u):
    if u['role'] != 'Admin': raise PermissionError('صلاحية المدير مطلوبة')

# Tours
def search(c, dest='', date=''):
    return c.execute("SELECT * FROM Tours WHERE status!='Cancelled' AND (destination LIKE ? OR title LIKE ?) AND (?='' OR tour_date=?) ORDER BY tour_date",
                     (f'%{dest}%', f'%{dest}%', date, date)).fetchall()
def save_tour(c, user, title, dest, desc, date, price, capacity, tid=None):
    require_admin(user)
    price, capacity = float(price), int(capacity)
    if not all([title, dest, desc, date]) or price < 0 or capacity < 1: raise AppError('بيانات الرحلة غير صحيحة')
    with tx(c):
        if tid is None:
            return c.execute('INSERT INTO Tours(title,destination,description,tour_date,price_per_seat,total_capacity,available_seats) VALUES(?,?,?,?,?,?,?)',
                             (title, dest, desc, date, price, capacity, capacity)).lastrowid
        t = one(c, 'SELECT * FROM Tours WHERE id_tour=?', tid)
        free = capacity - (t['total_capacity'] - t['available_seats'])
        if free < 0: raise AppError('السعة أقل من المقاعد المحجوزة')
        c.execute("UPDATE Tours SET title=?,destination=?,description=?,tour_date=?,price_per_seat=?,total_capacity=?,available_seats=?,status=CASE WHEN status='Cancelled' THEN status WHEN ?=0 THEN 'Full' ELSE 'Active' END WHERE id_tour=?",
                  (title, dest, desc, date, price, capacity, free, free, tid))
def delete_tour(c, user, tid):
    require_admin(user)
    with tx(c):
        if one(c, 'SELECT 1 FROM Bookings WHERE id_tour=?', tid):
            c.execute("UPDATE Tours SET status='Cancelled' WHERE id_tour=?", (tid,))
            c.execute("UPDATE Bookings SET booking_status='Cancelled' WHERE id_tour=?", (tid,))
            c.execute('UPDATE Tours SET available_seats=total_capacity WHERE id_tour=?', (tid,))
        else: c.execute('DELETE FROM Tours WHERE id_tour=?', (tid,))

# Bookings
def _take(c, tid, n):
    r = c.execute("UPDATE Tours SET available_seats=available_seats-?, status=CASE WHEN available_seats-?=0 THEN 'Full' ELSE 'Active' END WHERE id_tour=? AND status!='Cancelled' AND available_seats>=?", (n, n, tid, n))
    if r.rowcount != 1: raise AppError('المقاعد المطلوبة غير متوفرة')
def _people(c, bid, people):
    for p in people:
        name, nid, age, phone = (str(x).strip() for x in p)
        if not (name and nid and phone and age.isdigit() and 0 < int(age) <= 120): raise AppError('بيانات المشارك غير صحيحة')
        c.execute('INSERT INTO Participants(id_booking,participant_name,national_id,age,emergency_phone) VALUES(?,?,?,?,?)', (bid, name, nid, int(age), phone))
def book(c, user, tid, seats, people):
    if seats < 1 or seats != len(people): raise AppError('عدد المشاركين لا يطابق عدد المقاعد')
    with tx(c):
        _take(c, tid, seats)
        price = one(c, 'SELECT price_per_seat FROM Tours WHERE id_tour=?', tid)[0]
        bid = c.execute('INSERT INTO Bookings(id_user,id_tour,seats_count,total_price) VALUES(?,?,?,?)', (user['id_user'], tid, seats, seats*price)).lastrowid
        _people(c, bid, people)
    return bid
def _owned(c, user, bid):
    b = one(c, 'SELECT * FROM Bookings WHERE id_booking=?', bid)
    if not b: raise AppError('الحجز غير موجود')
    if user['role'] != 'Admin' and b['id_user'] != user['id_user']: raise PermissionError('هذا الحجز ليس لك')
    if b['booking_status'] == 'Cancelled': raise AppError('الحجز ملغى مسبقاً')
    return b
def _give(c, tid, n):
    c.execute("UPDATE Tours SET available_seats=available_seats+?, status=CASE WHEN status='Cancelled' THEN status ELSE 'Active' END WHERE id_tour=?", (n, tid))
def modify(c, user, bid, people):
    if not people: raise AppError('أدخل مشاركاً واحداً على الأقل')
    with tx(c):
        b = _owned(c, user, bid)
        _give(c, b['id_tour'], b['seats_count']); _take(c, b['id_tour'], len(people))
        price = one(c, 'SELECT price_per_seat FROM Tours WHERE id_tour=?', b['id_tour'])[0]
        c.execute("UPDATE Bookings SET seats_count=?,total_price=?,booking_status='Modified' WHERE id_booking=?", (len(people), len(people)*price, bid))
        c.execute('DELETE FROM Participants WHERE id_booking=?', (bid,)); _people(c, bid, people)
def cancel(c, user, bid):
    with tx(c):
        b = _owned(c, user, bid)
        c.execute("UPDATE Bookings SET booking_status='Cancelled' WHERE id_booking=?", (bid,))
        _give(c, b['id_tour'], b['seats_count'])
def report(c, user):
    require_admin(user)
    return c.execute("SELECT t.*, total_capacity-available_seats AS booked, (SELECT COALESCE(SUM(total_price),0) FROM Bookings b WHERE b.id_tour=t.id_tour AND booking_status!='Cancelled') AS revenue FROM Tours t ORDER BY tour_date").fetchall()
def manifest(c, user, tid):
    require_admin(user)
    return c.execute("SELECT p.*, b.id_booking FROM Participants p JOIN Bookings b USING(id_booking) WHERE b.id_tour=? AND booking_status!='Cancelled'", (tid,)).fetchall()

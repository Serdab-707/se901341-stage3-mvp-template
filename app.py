import os, secrets
from flask import Flask, request, session, redirect, g, flash, abort, render_template_string as R
import services as s
app = Flask(__name__); app.secret_key = os.environ.get('SECRET_KEY') or secrets.token_hex(16)
DB = os.environ.get('DB', 'tours.db')
def db():
    if 'db' not in g: g.db = s.connect(DB)
    return g.db
@app.teardown_appcontext
def close(_):
    if 'db' in g: g.db.close()
def me():
    u = s.one(db(), 'SELECT * FROM Users WHERE id_user=?', session.get('uid'))
    if not u: abort(401)
    return u
@app.before_request
def csrf():
    session.setdefault('t', secrets.token_hex(16))
    if request.method == 'POST' and request.form.get('t') != session['t']: abort(400)
@app.errorhandler(401)
def e401(_): return redirect('/login')
@app.errorhandler(PermissionError)
def e403(e): return page('<p class=err>{{m}}</p>', m=str(e)), 403
@app.errorhandler(s.AppError)
@app.errorhandler(ValueError)
def bad(e):
    flash(str(e) if isinstance(e, s.AppError) else 'قيمة غير صحيحة', 'err')
    return redirect(request.referrer or '/')
BASE = '''<!doctype html><html lang=ar dir=rtl><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>رحلاتنا</title>
<style>body{font-family:sans-serif;max-width:760px;margin:auto;padding:12px}nav a{margin-inline-end:12px}input,button{padding:8px;margin:3px}.card{border:1px solid #ccc;border-radius:8px;padding:10px;margin:8px 0}.ok{background:#dfd;padding:8px}.err{background:#fdd;padding:8px}.low{color:#c60;font-weight:bold}</style>
<nav><a href=/>الرحلات</a><a href=/my>حجوزاتي</a><a href=/admin>الإدارة</a><a href=/login>دخول</a><a href=/logout>خروج</a></nav>
{% for c,m in get_flashed_messages(with_categories=true) %}<p class={{c}}>{{m}}</p>{% endfor %}'''
def page(body, **kw): return R(BASE + body, **kw)
T = '<input type=hidden name=t value="{{session.t}}">'
def people():
    f = request.form
    rows = zip(*(f.getlist(k) for k in ('name','nid','age','phone')))
    return [r for r in rows if any(x.strip() for x in r)]
PEOPLE = '{% for i in range(5) %}<div><input name=name placeholder="الاسم"><input name=nid placeholder="الرقم الوطني"><input name=age placeholder="العمر"><input name=phone placeholder="هاتف الطوارئ"></div>{% endfor %}'
def done(msg, to): flash(msg, 'ok'); return redirect(to)

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        f = request.form
        if f['act'] == 'reg': s.register(db(), f['name'], f['email'], f['mobile'], f['pw']); return done('تم إنشاء الحساب، سجّل دخولك', '/login')
        u = s.login(db(), f['email'], f['pw']); session['uid'] = u['id_user']
        return done('أهلاً ' + u['full_name'], '/admin' if u['role']=='Admin' else '/')
    return page('<h2>دخول</h2><form method=post>'+T+'<input name=act type=hidden value=in><input name=email type=email placeholder="البريد"><input name=pw type=password placeholder="كلمة المرور"><button>دخول</button></form><h3>حساب جديد</h3><form method=post>'+T+'<input name=act type=hidden value=reg><input name=name placeholder="الاسم"><input name=email type=email placeholder="البريد"><input name=mobile placeholder="الهاتف"><input name=pw type=password placeholder="كلمة المرور"><button>تسجيل</button></form>')
@app.route('/logout')
def logout(): session.clear(); return redirect('/login')
@app.route('/')
def tours():
    rows = s.search(db(), request.args.get('q',''), request.args.get('d',''))
    return page('<form><input name=q placeholder="الوجهة أو اسم الرحلة"><input name=d type=date><button>بحث</button></form>{% for r in rows %}<div class=card><b>{{r.title}}</b> — {{r.destination}} — {{r.tour_date}}<p>{{r.description}}</p>{{r.price_per_seat}} دينار | المتبقي {{r.available_seats}} {% if r.available_seats==0 %}<b>مكتملة</b>{% else %}{% if r.available_seats<=5 %}<span class=low>مقاعد محدودة!</span>{% endif %} <a href=/book/{{r.id_tour}}>احجز</a>{% endif %}</div>{% else %}<p>لا توجد رحلات</p>{% endfor %}', rows=rows)
@app.route('/book/<int:tid>', methods=['GET','POST'])
def book(tid):
    u = me()
    if request.method == 'POST':
        n = s.book(db(), u, tid, int(request.form['seats']), people()); return done(f'تم تأكيد الحجز رقم {n}', '/my')
    return page('<h2>حجز</h2><form method=post>'+T+'عدد المقاعد <input name=seats type=number min=1 max=5 value=1>'+PEOPLE+'<button>تأكيد الحجز</button></form>')
@app.route('/my')
def my():
    rows = db().execute('SELECT b.*,t.title FROM Bookings b JOIN Tours t USING(id_tour) WHERE id_user=?', (me()['id_user'],)).fetchall()
    return page('<h2>حجوزاتي</h2>{% for b in rows %}<div class=card>#{{b.id_booking}} {{b.title}} | {{b.seats_count}} مقاعد | {{b.total_price}} دينار | {{b.booking_status}}{% if b.booking_status!="Cancelled" %} <a href=/edit/{{b.id_booking}}>تعديل</a><form method=post action=/cancel/{{b.id_booking}}>'+T+'<button>إلغاء الحجز</button></form>{% endif %}</div>{% endfor %}', rows=rows)
@app.route('/edit/<int:bid>', methods=['GET','POST'])
def edit(bid):
    u = me()
    if request.method == 'POST': s.modify(db(), u, bid, people()); return done('تم تعديل الحجز', '/my')
    return page('<h2>تعديل الحجز</h2><p>أدخل قائمة المشاركين الجديدة كاملة</p><form method=post>'+T+PEOPLE+'<button>حفظ</button></form>')
@app.post('/cancel/<int:bid>')
def cancel(bid): s.cancel(db(), me(), bid); return done('تم الإلغاء وإعادة المقاعد', '/my')
F = '<input name=title placeholder="العنوان" value="{{r.title}}"><input name=dest placeholder="الوجهة" value="{{r.destination}}"><input name=desc placeholder="البرنامج" value="{{r.description}}"><input name=date type=date value="{{r.tour_date}}"><input name=price placeholder="السعر" value="{{r.price_per_seat}}"><input name=cap placeholder="السعة" value="{{r.total_capacity}}">'
@app.route('/admin', methods=['GET','POST'])
def admin():
    u = me(); s.require_admin(u)
    if request.method == 'POST':
        f = request.form
        if f['act'] == 'del': s.delete_tour(db(), u, int(f['id']))
        else: s.save_tour(db(), u, f['title'], f['dest'], f['desc'], f['date'], f['price'], f['cap'], int(f['id']) if f.get('id') else None)
        return done('تم الحفظ', '/admin')
    return page('<h2>إضافة رحلة</h2>{% set r={} %}<form method=post>'+T+'<input type=hidden name=act value=save>'+F+'<button>إضافة</button></form><h2>التقارير</h2>{% for r in rows %}<div class=card>{{r.title}} ({{r.status}}) | الإشغال {{r.booked}}/{{r.total_capacity}} | الإيراد {{r.revenue}} {% if r.available_seats<=5 %}<span class=low>مقاعد محدودة</span>{% endif %} <a href=/manifest/{{r.id_tour}}>المشاركون</a><form method=post>'+T+'<input type=hidden name=id value={{r.id_tour}}><input type=hidden name=act value=save>'+F+'<button>تعديل</button></form><form method=post>'+T+'<input type=hidden name=id value={{r.id_tour}}><button name=act value=del>حذف/إلغاء</button></form></div>{% endfor %}', rows=s.report(db(), u))
@app.route('/manifest/<int:tid>')
def manifest(tid):
    return page('<h2>كشف المشاركين</h2>{% for p in rows %}<div class=card>حجز #{{p.id_booking}} | {{p.participant_name}} | {{p.national_id}} | {{p.age}} | {{p.emergency_phone}}</div>{% else %}<p>لا يوجد</p>{% endfor %}', rows=s.manifest(db(), me(), tid))
if __name__ == '__main__': app.run()

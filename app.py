import sqlite3, uuid, unicodedata
from pathlib import Path
from decimal import Decimal, InvalidOperation
from flask import Flask, request, redirect, render_template_string, abort, make_response, url_for

app = Flask(__name__)
DB = Path(__file__).with_name('aura_design.db')

def key(s):
    return unicodedata.normalize('NFKC', s).strip().casefold()

def connect():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    return c

def init():
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute('CREATE TABLE IF NOT EXISTS materials(id INTEGER PRIMARY KEY, name_ar TEXT NOT NULL, name_en TEXT NOT NULL, unit TEXT NOT NULL, price_minor INTEGER NOT NULL CHECK(price_minor>=0))')
        for table in ('units_of_measure', 'categories'):
            c.execute(f'CREATE TABLE IF NOT EXISTS {table}(code TEXT PRIMARY KEY,name_ar TEXT NOT NULL,name_en TEXT NOT NULL,ar_key TEXT UNIQUE NOT NULL,en_key TEXT UNIQUE NOT NULL,active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)))')
        for table, items in [
            ('units_of_measure', [('sheet','لوح','Board'),('sheet_new','شيت','Sheet'),('piece','قطعة','Piece'),('set','طقم','Set'),('m','متر طولي','Linear metre'),('m2','متر مربع','Square metre'),('hour','ساعة','Hour'),('kg','كيلوجرام','Kilogram'),('profile','عود','Profile')]),
            ('categories', [('other','غير مصنف','Unclassified'),('board','ألواح','Boards'),('hardware','إكسسوارات','Hardware'),('edge','شريط حواف','Edging'),('service','خدمات','Services')])
        ]:
            for code, a, e in items:
                c.execute(f'INSERT OR IGNORE INTO {table}(code,name_ar,name_en,ar_key,en_key) VALUES(?,?,?,?,?)', (code,a,e,key(a),key(e)))
        cols = {r[1] for r in c.execute('PRAGMA table_info(materials)')}
        for name, typ in [('category',"TEXT NOT NULL DEFAULT 'other'"),('length_mm','INTEGER'),('width_mm','INTEGER'),('thickness_mm','INTEGER'),('grain','INTEGER NOT NULL DEFAULT 0'),('active','INTEGER NOT NULL DEFAULT 1')]:
            if name not in cols:
                c.execute(f'ALTER TABLE materials ADD COLUMN {name} {typ}')
        c.execute('CREATE TABLE IF NOT EXISTS price_history(id INTEGER PRIMARY KEY,material_id INTEGER NOT NULL REFERENCES materials(id),price_minor INTEGER NOT NULL,recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)')
        c.execute('INSERT INTO price_history(material_id,price_minor) SELECT id,price_minor FROM materials m WHERE NOT EXISTS(SELECT 1 FROM price_history h WHERE h.material_id=m.id)')
        c.execute("CREATE TABLE IF NOT EXISTS suppliers(id INTEGER PRIMARY KEY,name_ar TEXT NOT NULL,name_en TEXT NOT NULL,phone TEXT NOT NULL DEFAULT '',notes TEXT NOT NULL DEFAULT '',active INTEGER NOT NULL DEFAULT 1)")
        c.execute("CREATE TABLE IF NOT EXISTS manufacturing_services(id INTEGER PRIMARY KEY,name_ar TEXT NOT NULL,name_en TEXT NOT NULL,unit TEXT NOT NULL REFERENCES units_of_measure(code),price_minor INTEGER NOT NULL CHECK(price_minor>=0),supplier_id INTEGER REFERENCES suppliers(id),active INTEGER NOT NULL DEFAULT 1)")
        c.execute("CREATE TABLE IF NOT EXISTS service_price_history(id INTEGER PRIMARY KEY,service_id INTEGER NOT NULL REFERENCES manufacturing_services(id),price_minor INTEGER NOT NULL,recorded_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        if 'supplier_id' not in cols:
            c.execute('ALTER TABLE materials ADD COLUMN supplier_id INTEGER REFERENCES suppliers(id)')

def language():
    return 'en' if request.values.get('lang', request.cookies.get('lang')) == 'en' else 'ar'

def names():
    a = request.form.get('name_ar', '').strip()
    e = request.form.get('name_en', '').strip()
    if not a or not e or max(len(a), len(e)) > 200:
        raise ValueError()
    return a, e

def money(s):
    p = Decimal(s)
    m = p * 100
    if not p.is_finite() or p < 0 or p > 100000000 or m != m.to_integral_value():
        raise ValueError()
    return int(m)

def dimension(s):
    if not s:
        return None
    n = int(s)
    if not 0 < n <= 100000:
        raise ValueError()
    return n

@app.route('/', methods=['GET','POST'])
def index():
    lang = language()
    ar = lang == 'ar'
    error = None
    with connect() as c:
        if request.method == 'POST':
            try:
                a, e = names()
                u = request.form['unit']
                cat = request.form['category']
                p = money(request.form['price'])
                dims = [dimension(request.form.get(k, '')) for k in ('length_mm','width_mm','thickness_mm')]
                grain = int('grain' in request.form)
                mid = request.form.get('id', '')
                c.execute('BEGIN IMMEDIATE')
                for table, code in [('units_of_measure',u),('categories',cat)]:
                    if not c.execute(f'SELECT 1 FROM {table} WHERE code=? AND active=1',(code,)).fetchone():
                        raise ValueError()
                supplier = request.form.get('supplier_id') or None
                if supplier and not c.execute('SELECT 1 FROM suppliers WHERE id=? AND active=1',(supplier,)).fetchone():
                    raise ValueError()
                if cat == 'board' and not all(dims):
                    raise ValueError()
                if mid:
                    old = c.execute('SELECT * FROM materials WHERE id=?',(mid,)).fetchone()
                    if not old:
                        raise ValueError()
                    c.execute('UPDATE materials SET name_ar=?,name_en=?,unit=?,price_minor=?,category=?,length_mm=?,width_mm=?,thickness_mm=?,grain=? WHERE id=?',(a,e,u,p,cat,*dims,grain,mid))
                    if old['price_minor'] != p:
                        c.execute('INSERT INTO price_history(material_id,price_minor) VALUES(?,?)',(mid,p))
                else:
                    mid = c.execute('INSERT INTO materials(name_ar,name_en,unit,price_minor,category,length_mm,width_mm,thickness_mm,grain) VALUES(?,?,?,?,?,?,?,?,?)',(a,e,u,p,cat,*dims,grain)).lastrowid
                    c.execute('INSERT INTO price_history(material_id,price_minor) VALUES(?,?)',(mid,p))
                c.execute('UPDATE materials SET supplier_id=? WHERE id=?',(supplier,mid))
                return redirect(url_for('index',lang=lang))
            except (ValueError,InvalidOperation,KeyError,sqlite3.IntegrityError):
                c.rollback()
                error = 'راجع البيانات والمقاسات والسعر' if ar else 'Check names, dimensions and price.'
        units = c.execute('SELECT * FROM units_of_measure ORDER BY rowid').fetchall()
        cats = c.execute('SELECT * FROM categories ORDER BY rowid').fetchall()
        rows = c.execute('SELECT * FROM materials ORDER BY id DESC').fetchall()
        edit = c.execute('SELECT * FROM materials WHERE id=?',(request.args.get('edit'),)).fetchone()
        history = c.execute('SELECT * FROM price_history WHERE material_id=? ORDER BY id DESC',(request.args.get('history'),)).fetchall()
    with connect() as c:
        suppliers = c.execute('SELECT * FROM suppliers ORDER BY id').fetchall()
    r = make_response(render_template_string(PAGE,suppliers=suppliers,ar=ar,lang=lang,units=units,cats=cats,rows=rows,edit=edit,history=history,error=error or request.args.get('error'),selected=request.args.get('unit'),selected_cat=request.args.get('category'),ul={r['code']:r['name_ar' if ar else 'name_en'] for r in units},cl={r['code']:r['name_ar' if ar else 'name_en'] for r in cats}))
    r.set_cookie('lang',lang,samesite='Lax')
    return r

@app.post('/lookup/<kind>')
def lookup(kind):
    table = {'unit':'units_of_measure','category':'categories'}.get(kind)
    if not table:
        abort(404)
    lang = language()
    try:
        a,e = names()
        code = uuid.uuid4().hex
        with connect() as c:
            c.execute(f'INSERT INTO {table}(code,name_ar,name_en,ar_key,en_key) VALUES(?,?,?,?,?)',(code,a,e,key(a),key(e)))
    except (ValueError,sqlite3.IntegrityError):
        return redirect(url_for('index',lang=lang,error='اسم مكرر أو غير صالح' if lang=='ar' else 'Duplicate or invalid name'))
    return redirect(url_for('index',lang=lang,**{kind:code}))

@app.post('/toggle/<int:mid>')
def toggle(mid):
    with connect() as c:
        c.execute('UPDATE materials SET active=1-active WHERE id=?',(mid,))
    return redirect(url_for('index',lang=language()))

PAGE = '''<!doctype html><html lang="{{lang}}" dir="{{'rtl' if ar else 'ltr'}}"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Aura Design v0.4</title><style>body{font:16px system-ui;background:#f1f4f7;color:#24364b;margin:0}header,button{background:#24364b;color:white}header{padding:22px}main{max-width:1200px;margin:auto;padding:20px}section{background:white;padding:20px;border-radius:12px;margin:12px 0}input,select,button{font:inherit;padding:9px;border:1px solid #ccd3dc;border-radius:6px;margin:4px}label{display:inline-block}table{width:100%;border-collapse:collapse}td,th{padding:10px;text-align:start;border-bottom:1px solid #ddd}a{color:inherit}form.inline{display:inline}.scroll{overflow:auto}</style><header>AURA DESIGN & COSTING · v0.4 · <a href="/?lang=ar">العربية</a> | <a href="/?lang=en">English</a> · <a href="/operations?lang={{lang}}">{{'الموردون والخدمات' if ar else 'Suppliers & services'}}</a></header><main><h1>{{'مكتبة الألواح والإكسسوارات' if ar else 'Boards & hardware library'}}</h1><section>{% if error %}<p role="alert">{{error}}</p>{% endif %}<h2>{{('تعديل صنف' if edit else 'إضافة صنف') if ar else ('Edit item' if edit else 'Add item')}}</h2><form method="post"><input type="hidden" name="lang" value="{{lang}}"><input type="hidden" name="id" value="{{edit.id if edit else ''}}"><input name="name_ar" required maxlength="200" placeholder="الاسم بالعربية" value="{{edit.name_ar if edit else ''}}"><input name="name_en" required maxlength="200" placeholder="English name" value="{{edit.name_en if edit else ''}}"><label>{{'التصنيف' if ar else 'Category'}}<select name="category">{% for r in cats if r.active %}<option value="{{r.code}}" {% if r.code==(edit.category if edit else selected_cat or 'other') %}selected{% endif %}>{{r.name_ar if ar else r.name_en}}</option>{% endfor %}</select></label><button type="button" onclick="document.getElementById('category').showModal()">+</button><label>{{'الوحدة' if ar else 'Unit'}}<select name="unit">{% for r in units if r.active %}<option value="{{r.code}}" {% if r.code==(edit.unit if edit else selected) %}selected{% endif %}>{{r.name_ar if ar else r.name_en}}</option>{% endfor %}</select></label><button type="button" onclick="document.getElementById('unit').showModal()">+</button><label>{{'المورد' if ar else 'Supplier'}}<select name="supplier_id"><option value="">—</option>{% for v in suppliers if v.active or (edit and edit.supplier_id==v.id) %}<option value="{{v.id}}" {% if edit and edit.supplier_id==v.id %}selected{% endif %}>{{v.name_ar if ar else v.name_en}}</option>{% endfor %}</select></label><label>{{'السعر بالجنيه' if ar else 'Price EGP'}}<input name="price" type="number" min="0" max="100000000" step="0.01" required value="{{'%.2f'|format(edit.price_minor/100) if edit else ''}}"></label><div>{% for k,a,e in [('length_mm','الطول','Length'),('width_mm','العرض','Width'),('thickness_mm','السمك','Thickness')] %}<label>{{a if ar else e}} (mm)<input type="number" name="{{k}}" min="1" max="100000" value="{{edit[k] if edit and edit[k] is not none else ''}}"></label>{% endfor %}<label><input type="checkbox" name="grain" {% if edit and edit.grain %}checked{% endif %}>{{'اتجاه عروق ثابت' if ar else 'Fixed grain direction'}}</label></div><button>{{'حفظ' if ar else 'Save'}}</button><a href="/?lang={{lang}}">{{'إلغاء' if ar else 'Cancel'}}</a></form></section>{% for kind,a,e in [('unit','وحدة قياس','Unit'),('category','تصنيف','Category')] %}<dialog id="{{kind}}"><form method="post" action="/lookup/{{kind}}"><h2>{{a if ar else e}}</h2><input type="hidden" name="lang" value="{{lang}}"><input name="name_ar" required placeholder="الاسم بالعربية"><input name="name_en" required placeholder="English name"><button>{{'حفظ' if ar else 'Save'}}</button><button type="button" onclick="this.closest('dialog').close()">{{'إلغاء' if ar else 'Cancel'}}</button></form></dialog>{% endfor %}<section class="scroll"><table><tr>{% for a,e in [('الصنف','Item'),('التصنيف','Category'),('الوحدة','Unit'),('المقاسات مم','Dimensions mm'),('السعر','EGP'),('الحالة','Status'),('إجراءات','Actions')] %}<th>{{a if ar else e}}</th>{% endfor %}</tr>{% for r in rows %}<tr><td>{{r.name_ar if ar else r.name_en}}</td><td>{{cl.get(r.category,r.category)}}</td><td>{{ul.get(r.unit,r.unit)}}</td><td>{{r.length_mm or '–'}} × {{r.width_mm or '–'}} × {{r.thickness_mm or '–'}}</td><td>{{'%.2f'|format(r.price_minor/100)}}</td><td>{{('نشط' if r.active else 'معطل') if ar else ('Active' if r.active else 'Inactive')}}</td><td><a href="/?lang={{lang}}&edit={{r.id}}">{{'تعديل' if ar else 'Edit'}}</a> · <a href="/?lang={{lang}}&history={{r.id}}">{{'الأسعار' if ar else 'History'}}</a><form class="inline" method="post" action="/toggle/{{r.id}}"><input type="hidden" name="lang" value="{{lang}}"><button>{{('تعطيل' if r.active else 'تفعيل') if ar else ('Disable' if r.active else 'Enable')}}</button></form></td></tr>{% endfor %}</table></section>{% if history %}<section><h2>{{'تاريخ الأسعار' if ar else 'Price history'}}</h2>{% for h in history %}<p>{{h.recorded_at}} UTC — {{'%.2f'|format(h.price_minor/100)}} EGP</p>{% endfor %}</section>{% endif %}</main></html>'''

@app.route('/operations',methods=['GET','POST'])
def operations():
    lang = language()
    ar = lang == 'ar'
    error = None
    with connect() as c:
        if request.method == 'POST':
            try:
                kind = request.form['kind']
                table = {'supplier':'suppliers','service':'manufacturing_services'}[kind]
                mid = request.form.get('id') or None
                c.execute('BEGIN IMMEDIATE')
                if request.form.get('toggle'):
                    c.execute(f'UPDATE {table} SET active=1-active WHERE id=?',(mid,))
                else:
                    a,e = names()
                    if kind == 'supplier':
                        vals = (a,e,request.form.get('phone','')[:100],request.form.get('notes','')[:2000])
                        fields = 'name_ar,name_en,phone,notes'
                    else:
                        u = request.form['unit']
                        p = money(request.form['price'])
                        supplier = request.form.get('supplier_id') or None
                        if not c.execute('SELECT 1 FROM units_of_measure WHERE code=? AND active=1',(u,)).fetchone():
                            raise ValueError()
                        if supplier and not c.execute('SELECT 1 FROM suppliers WHERE id=? AND active=1',(supplier,)).fetchone():
                            raise ValueError()
                        vals = (a,e,u,p,supplier)
                        fields = 'name_ar,name_en,unit,price_minor,supplier_id'
                    old = c.execute(f'SELECT * FROM {table} WHERE id=?',(mid,)).fetchone() if mid else None
                    if mid and not old:
                        raise ValueError()
                    if mid:
                        c.execute(f'UPDATE {table} SET '+','.join(f+'=?' for f in fields.split(','))+' WHERE id=?',(*vals,mid))
                    else:
                        mid = c.execute(f'INSERT INTO {table}({fields}) VALUES('+','.join('?' for _ in vals)+')',vals).lastrowid
                    if kind=='service' and (not old or old['price_minor'] != p):
                        c.execute('INSERT INTO service_price_history(service_id,price_minor) VALUES(?,?)',(mid,p))
                return redirect(url_for('operations',lang=lang))
            except (ValueError,KeyError,InvalidOperation,sqlite3.IntegrityError):
                c.rollback()
                error = 'راجع البيانات' if ar else 'Check input values'
        suppliers = c.execute('SELECT * FROM suppliers').fetchall()
        services = c.execute('SELECT * FROM manufacturing_services').fetchall()
        units = c.execute('SELECT * FROM units_of_measure').fetchall()
        kind = request.args.get('kind')
        table = {'supplier':'suppliers','service':'manufacturing_services'}.get(kind)
        edit = c.execute(f'SELECT * FROM {table} WHERE id=?',(request.args.get('edit'),)).fetchone() if table else None
        history = c.execute('SELECT * FROM service_price_history WHERE service_id=? ORDER BY id DESC',(request.args.get('history'),)).fetchall()
    return render_template_string(OPS,ar=ar,lang=lang,suppliers=suppliers,services=services,units=units,kind=kind,edit=edit,error=error,history=history,ul={u['code']:u['name_ar' if ar else 'name_en'] for u in units},sl={v['id']:v['name_ar' if ar else 'name_en'] for v in suppliers})

OPS = '''<!doctype html><html lang="{{lang}}" dir="{{'rtl' if ar else 'ltr'}}"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Aura Design v0.4</title><style>body{font:16px system-ui;background:#f1f4f7;color:#24364b;margin:24px}section{background:white;padding:20px;margin:15px 0;border-radius:12px}input,select,button{font:inherit;padding:8px;margin:4px}td,th{padding:8px;text-align:start}table{width:100%}</style><a href="/?lang={{lang}}">{{'مكتبة الخامات' if ar else 'Materials library'}}</a> · <a href="?lang=ar">العربية</a> · <a href="?lang=en">English</a>{% if error %}<p role="alert">{{error}}</p>{% endif %}{% for k,rows,a,e in [('supplier',suppliers,'الموردون','Suppliers'),('service',services,'خدمات التصنيع','Manufacturing services')] %}<section><h2>{{a if ar else e}}</h2>{% set v=edit if kind==k else none %}<form method="post"><input type="hidden" name="lang" value="{{lang}}"><input type="hidden" name="kind" value="{{k}}"><input type="hidden" name="id" value="{{v.id if v else ''}}"><input required name="name_ar" placeholder="الاسم بالعربية" value="{{v.name_ar if v else ''}}"><input required name="name_en" placeholder="English name" value="{{v.name_en if v else ''}}">{% if k=='supplier' %}<input name="phone" placeholder="{{'الهاتف' if ar else 'Phone'}}" value="{{v.phone if v else ''}}"><input name="notes" placeholder="{{'ملاحظات' if ar else 'Notes'}}" value="{{v.notes if v else ''}}">{% else %}<select name="unit" required>{% for u in units if u.active %}<option value="{{u.code}}" {% if v and v.unit==u.code %}selected{% endif %}>{{ul[u.code]}}</option>{% endfor %}</select><input name="price" type="number" min="0" step="0.01" required placeholder="EGP" value="{{'%.2f'|format(v.price_minor/100) if v else ''}}"><select name="supplier_id"><option value="">{{'تنفيذ داخلي / بدون مورد' if ar else 'Internal / no supplier'}}</option>{% for x in suppliers if x.active %}<option value="{{x.id}}" {% if v and v.supplier_id==x.id %}selected{% endif %}>{{sl[x.id]}}</option>{% endfor %}</select>{% endif %}<button>{{'حفظ' if ar else 'Save'}}</button><a href="?lang={{lang}}">{{'إلغاء' if ar else 'Cancel'}}</a></form><table>{% for r in rows %}<tr><td>{{r.name_ar if ar else r.name_en}}</td><td>{% if k=='service' %}{{'%.2f'|format(r.price_minor/100)}} EGP / {{ul.get(r.unit,r.unit)}} · {{sl.get(r.supplier_id,'—')}}{% else %}{{r.phone}} · {{r.notes}}{% endif %}</td><td>{{('نشط' if r.active else 'معطل') if ar else ('Active' if r.active else 'Inactive')}}</td><td><a href="?lang={{lang}}&kind={{k}}&edit={{r.id}}">{{'تعديل' if ar else 'Edit'}}</a>{% if k=='service' %} · <a href="?lang={{lang}}&history={{r.id}}">{{'تاريخ السعر' if ar else 'History'}}</a>{% endif %}<form method="post" style="display:inline"><input type="hidden" name="kind" value="{{k}}"><input type="hidden" name="lang" value="{{lang}}"><input type="hidden" name="id" value="{{r.id}}"><button name="toggle" value="1">{{('تعطيل' if r.active else 'تفعيل') if ar else ('Disable' if r.active else 'Enable')}}</button></form></td></tr>{% endfor %}</table></section>{% endfor %}{% if history %}<section>{% for h in history %}<p>{{h.recorded_at}} UTC — {{'%.2f'|format(h.price_minor/100)}} EGP</p>{% endfor %}</section>{% endif %}</html>'''

init()
if __name__ == '__main__':
    app.run(host='127.0.0.1',port=5050)

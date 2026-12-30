from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from functools import wraps
from pathlib import Path
import sqlite3, uuid, os
import qrcode

BASE = Path(__file__).resolve().parent
DB = BASE / 'aggni.db'
QR_DIR = BASE / 'static' / 'qr'
UPLOAD_DIR = BASE / 'static' / 'uploads'
QR_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'change-this-secret-key-before-deployment')
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024
ALLOWED = {'png','jpg','jpeg','webp'}


def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with db() as con:
        con.executescript('''
        CREATE TABLE IF NOT EXISTS admins(id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT);
        CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, name TEXT NOT NULL, model TEXT, serial TEXT, token TEXT UNIQUE, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS complaints(id INTEGER PRIMARY KEY, complaint_no TEXT UNIQUE, product_id INTEGER, customer_name TEXT, phone TEXT, email TEXT, address TEXT, issue TEXT, details TEXT, photo TEXT, status TEXT DEFAULT 'Pending', technician TEXT DEFAULT '', admin_note TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(product_id) REFERENCES products(id));
        ''')
        if not con.execute('SELECT 1 FROM admins').fetchone():
            con.execute('INSERT INTO admins(username,password) VALUES (?,?)', ('admin', generate_password_hash('Admin@123')))


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get('admin_id'):
            return redirect(url_for('login'))
        return fn(*args, **kwargs)
    return wrapper


@app.route('/')
def home():
    return render_template('home.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        with db() as con:
            user = con.execute('SELECT * FROM admins WHERE username=?', (request.form.get('username','').strip(),)).fetchone()
        if user and check_password_hash(user['password'], request.form.get('password','')):
            session['admin_id'] = user['id']
            session['username'] = user['username']
            return redirect(url_for('dashboard'))
        flash('Invalid username or password.', 'error')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

@app.route('/admin')
@admin_required
def dashboard():
    with db() as con:
        products = con.execute('SELECT * FROM products ORDER BY id DESC').fetchall()
        complaints = con.execute('SELECT c.*,p.name AS product_name,p.model FROM complaints c LEFT JOIN products p ON p.id=c.product_id ORDER BY c.id DESC').fetchall()
        counts = {s: con.execute('SELECT COUNT(*) FROM complaints WHERE status=?',(s,)).fetchone()[0] for s in ['Pending','In Progress','Resolved','Rejected']}
        total_complaints = con.execute('SELECT COUNT(*) FROM complaints').fetchone()[0]
    return render_template('dashboard.html', products=products, complaints=complaints, counts=counts, total_complaints=total_complaints)

@app.route('/admin/product', methods=['POST'])
@admin_required
def add_product():
    name = request.form.get('name','').strip()
    if not name:
        flash('Product name is required.', 'error'); return redirect(url_for('dashboard'))
    token = uuid.uuid4().hex
    with db() as con:
        cur = con.execute('INSERT INTO products(name,model,serial,token) VALUES (?,?,?,?)', (name, request.form.get('model','').strip(), request.form.get('serial','').strip(), token))
        product_id = cur.lastrowid
    scan_url = request.url_root.rstrip('/') + url_for('customer_form', token=token)
    img = qrcode.make(scan_url)
    img.save(QR_DIR / f'{token}.png')
    flash('Product and QR code created successfully.', 'success')
    return redirect(url_for('dashboard') + f'#product-{product_id}')

@app.route('/admin/product/<int:product_id>/delete', methods=['POST'])
@admin_required
def delete_product(product_id):
    with db() as con:
        product = con.execute('SELECT * FROM products WHERE id=?',(product_id,)).fetchone()
        if product:
            used = con.execute('SELECT COUNT(*) FROM complaints WHERE product_id=?',(product_id,)).fetchone()[0]
            if used:
                flash('This product has complaints and cannot be deleted.', 'error')
            else:
                con.execute('DELETE FROM products WHERE id=?',(product_id,))
                (QR_DIR / f"{product['token']}.png").unlink(missing_ok=True)
                flash('Product deleted.', 'success')
    return redirect(url_for('dashboard'))

@app.route('/qr/<token>.png')
def qr_image(token):
    return send_from_directory(QR_DIR, f'{token}.png')

@app.route('/product/<token>', methods=['GET','POST'])
def customer_form(token):
    with db() as con:
        product = con.execute('SELECT * FROM products WHERE token=?',(token,)).fetchone()
    if not product: abort(404)
    if request.method == 'POST':
        required = ['customer_name','phone','issue']
        if any(not request.form.get(x,'').strip() for x in required):
            flash('Please fill in your name, phone number and complaint type.', 'error')
            return render_template('customer.html', product=product)
        photo_name = ''
        photo = request.files.get('photo')
        if photo and photo.filename:
            ext = photo.filename.rsplit('.',1)[-1].lower()
            if ext not in ALLOWED:
                flash('Photo must be PNG, JPG or WEBP.', 'error')
                return render_template('customer.html', product=product)
            photo_name = uuid.uuid4().hex + '.' + ext
            photo.save(UPLOAD_DIR / secure_filename(photo_name))
        complaint_no = 'AGG-' + uuid.uuid4().hex[:8].upper()
        with db() as con:
            con.execute('INSERT INTO complaints(complaint_no,product_id,customer_name,phone,email,address,issue,details,photo) VALUES (?,?,?,?,?,?,?,?,?)', (complaint_no, product['id'], request.form['customer_name'].strip(), request.form['phone'].strip(), request.form.get('email','').strip(), request.form.get('address','').strip(), request.form['issue'], request.form.get('details','').strip(), photo_name))
        return render_template('success.html', complaint_no=complaint_no, product=product)
    return render_template('customer.html', product=product)

@app.route('/admin/complaint/<int:complaint_id>', methods=['POST'])
@admin_required
def update_complaint(complaint_id):
    status = request.form.get('status','Pending')
    if status not in {'Pending','In Progress','Resolved','Rejected'}: abort(400)
    with db() as con:
        con.execute('UPDATE complaints SET status=?, technician=?, admin_note=?, updated_at=CURRENT_TIMESTAMP WHERE id=?', (status, request.form.get('technician','').strip(), request.form.get('admin_note','').strip(), complaint_id))
    flash('Complaint updated.', 'success')
    return redirect(url_for('dashboard') + '#complaints')

@app.route('/track', methods=['GET','POST'])
def track():
    complaint = None
    if request.method == 'POST':
        with db() as con:
            complaint = con.execute('SELECT c.*,p.name AS product_name,p.model FROM complaints c JOIN products p ON p.id=c.product_id WHERE c.complaint_no=? AND c.phone=?', (request.form.get('complaint_no','').strip().upper(), request.form.get('phone','').strip())).fetchone()
        if not complaint: flash('No complaint found. Check your complaint ID and phone number.', 'error')
    return render_template('track.html', complaint=complaint)

@app.errorhandler(404)
def not_found(_):
    return render_template('not_found.html'), 404

if __name__ == '__main__':
    init_db()
    app.run(debug=True)

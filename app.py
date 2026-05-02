import os
import sqlite3
import pandas as pd
from flask import Flask, render_template, request, redirect, url_for, session, flash
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

# --- KONFIGURASI APLIKASI ---
app = Flask(__name__)
app.secret_key = 'kunci_rahasia_super_aman_sekali'
UPLOAD_FOLDER = os.path.join(os.getcwd(), 'uploads')
ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
EXCEL_FILE = 'data_pendaftaran.xlsx'

# --- FUNGSI DATABASE DAN UTILITIES ---

def init_db():
    """Fungsi untuk membuat database dan tabel jika belum ada."""
    conn = sqlite3.connect('database.db')
    print("Database siap.")
    # Tabel untuk pendaftaran kendaraan
    conn.execute('''
        CREATE TABLE IF NOT EXISTS pendaftaran (
            id INTEGER PRIMARY KEY AUTOINCREMENT, tgl_pendaftaran TEXT NOT NULL,
            hari_request TEXT NOT NULL, no_antrian INTEGER NOT NULL,
            nama_pemilik TEXT NOT NULL, alamat_pemilik TEXT NOT NULL, no_hp TEXT NOT NULL,
            no_kendaraan TEXT NOT NULL, no_uji TEXT NOT NULL, merk_tipe TEXT NOT NULL,
            jenis_kendaraan TEXT NOT NULL, tahun_buat TEXT NOT NULL,
            no_rangka TEXT NOT NULL UNIQUE, no_mesin TEXT NOT NULL, bahan_bakar TEXT NOT NULL,
            nama_file_bukti TEXT NOT NULL, nik_pemilik TEXT
        );
    ''')
    # Tabel BARU untuk petugas
    conn.execute('''
        CREATE TABLE IF NOT EXISTS petugas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL
        );
    ''')
    # Cek jika belum ada petugas, buat satu petugas default
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM petugas WHERE username = 'admin'")
    if cursor.fetchone() is None:
        # Password default adalah 'admin123', tapi disimpan dalam bentuk hash
        hashed_password = generate_password_hash('admin123')
        cursor.execute("INSERT INTO petugas (username, password_hash) VALUES (?, ?)", ('admin', hashed_password))
        conn.commit()
        print("Petugas default 'admin' dengan password 'admin123' telah dibuat.")
    
    conn.close()

# ... (Fungsi allowed_file, get_next_queue_number, save_to_excel tetap sama) ...
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_next_queue_number(request_date):
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute("SELECT MAX(no_antrian) FROM pendaftaran WHERE hari_request = ?", (request_date,))
    last_queue = cursor.fetchone()[0]
    conn.close()
    return (last_queue or 0) + 1

def save_to_excel():
    try:
        conn = sqlite3.connect('database.db')
        df = pd.read_sql_query("SELECT * FROM pendaftaran", conn)
        conn.close()
        df.to_excel(EXCEL_FILE, index=False, engine='openpyxl')
        print(f"Data berhasil disimpan ke {EXCEL_FILE}")
    except Exception as e:
        print(f"Gagal menyimpan ke Excel: {e}")

# --- DECORATOR UNTUK MELINDUNGI RUTE ADMIN ---
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get('role') != 'admin':
            flash('Anda harus login sebagai petugas untuk mengakses halaman ini.', 'danger')
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated_function

# --- RUTE-RUTE APLIKASI ---

# Rute Login untuk Pengguna Biasa
@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        nik = request.form['nik']
        if nik and nik.isdigit() and len(nik) == 16:
            session.clear() # Hapus session lama
            session['nik'] = nik
            session['role'] = 'user' # Atur peran sebagai pengguna
            flash(f'Selamat datang, pengguna dengan NIK {nik}!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('NIK harus 16 digit angka.', 'danger')
            return redirect(url_for('login'))
    return render_template('login.html')

# Rute Login BARU untuk Petugas
@app.route('/admin', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM petugas WHERE username = ?", (username,))
        petugas = cursor.fetchone()
        conn.close()

        if petugas and check_password_hash(petugas[2], password):
            session.clear() # Hapus session lama
            session['user_id'] = petugas[0]
            session['username'] = petugas[1]
            session['role'] = 'admin' # Atur peran sebagai admin
            flash('Login sebagai petugas berhasil!', 'success')
            return redirect(url_for('daftar')) # Langsung ke halaman daftar pendaftar
        else:
            flash('Username atau password salah.', 'danger')
            return redirect(url_for('admin_login'))

    return render_template('admin_login.html')

@app.route('/dashboard')
def dashboard():
    if session.get('role') != 'user':
        return redirect(url_for('login'))
    return render_template('dashboard.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Anda telah berhasil logout.', 'success')
    return redirect(url_for('login'))

# Halaman daftar sekarang dilindungi, hanya admin yang bisa akses
@app.route('/daftar')
@admin_required
def daftar():
    conn = sqlite3.connect('database.db')
    semua_pendaftar = conn.execute('SELECT * FROM pendaftaran ORDER BY hari_request, no_antrian').fetchall()
    conn.close()
    return render_template('daftar.html', data=semua_pendaftar)

# ... (Semua rute lain seperti /cari, /registrasi, /edit, /sukses, dll tetap sama) ...
# Pastikan rute-rute ini memeriksa session['role'] == 'user'
@app.route('/cari', methods=['GET', 'POST'])
def cari():
    if session.get('role') != 'user': return redirect(url_for('login'))
    if request.method == 'POST':
        no_rangka = request.form['no_rangka'].strip().upper()
        conn = sqlite3.connect('database.db')
        data = conn.execute('SELECT * FROM pendaftaran WHERE no_rangka = ?', (no_rangka,)).fetchone()
        conn.close()
        if data: return redirect(url_for('edit_data', id=data[0]))
        else:
            flash(f'Nomor Rangka "{no_rangka}" tidak ditemukan. Silakan lakukan pendaftaran baru (Mutasi Masuk).', 'warning')
            return redirect(url_for('registrasi'))
    return render_template('cari.html')

@app.route('/registrasi')
def registrasi():
    if session.get('role') != 'user': return redirect(url_for('login'))
    min_date = datetime.now().strftime('%Y-%m-%d')
    return render_template('registrasi.html', min_date=min_date)
    
# Rute lainnya (submit_new, edit_data, sukses, panduan, uploads) tidak perlu diubah
# karena sudah bergantung pada logika sebelumnya yang memerlukan login NIK.

@app.route('/submit_new', methods=['POST'])
def submit_new():
    if session.get('role') != 'user': return redirect(url_for('login'))
    no_rangka = request.form['no_rangka'].strip().upper()
    conn = sqlite3.connect('database.db')
    if conn.execute('SELECT id FROM pendaftaran WHERE no_rangka = ?', (no_rangka,)).fetchone():
        conn.close()
        flash('Nomor Rangka sudah terdaftar. Gunakan menu "Cari & Edit Data".', 'danger')
        return redirect(url_for('registrasi'))
    hari_request = request.form['hari_request']
    no_antrian = get_next_queue_number(hari_request)
    file_bukti = request.files['file_bukti']
    if not (file_bukti and allowed_file(file_bukti.filename)):
        flash('File bukti tidak valid atau belum diunggah!', 'danger')
        return redirect(url_for('registrasi'))
    filename = f"{no_rangka}_{datetime.now().strftime('%Y%m%d%H%M%S')}.{file_bukti.filename.rsplit('.', 1)[1].lower()}"
    file_bukti.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
    cursor = conn.cursor()
    cursor.execute('''INSERT INTO pendaftaran (tgl_pendaftaran, hari_request, no_antrian, nama_pemilik, alamat_pemilik, no_hp, no_kendaraan, no_uji, merk_tipe, jenis_kendaraan, tahun_buat, no_rangka, no_mesin, bahan_bakar, nama_file_bukti, nik_pemilik) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''', (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), hari_request, no_antrian, request.form['nama_pemilik'], request.form['alamat_pemilik'], request.form['no_hp'], request.form['no_kendaraan'].upper(), request.form['no_uji'], request.form['merk_tipe'], request.form['jenis_kendaraan'], request.form['tahun_buat'], no_rangka, request.form['no_mesin'], request.form['bahan_bakar'], filename, session.get('nik')))
    conn.commit()
    id_pendaftaran = cursor.lastrowid
    conn.close()
    save_to_excel()
    return redirect(url_for('sukses', id=id_pendaftaran))

@app.route('/edit/<int:id>', methods=['GET', 'POST'])
def edit_data(id):
    if session.get('role') != 'user': return redirect(url_for('login'))
    conn = sqlite3.connect('database.db')
    if request.method == 'POST':
        hari_request = request.form['hari_request']
        no_antrian = get_next_queue_number(hari_request)
        filename = request.form['nama_file_bukti_lama']
        if 'file_bukti' in request.files:
            file_bukti = request.files['file_bukti']
            if file_bukti.filename != '' and allowed_file(file_bukti.filename):
                try: os.remove(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                except OSError as e: print(f"Error hapus file lama: {e}")
                filename = f"{request.form['no_rangka'].strip().upper()}_UPD_{datetime.now().strftime('%Y%m%d%H%M%S')}.{file_bukti.filename.rsplit('.', 1)[1].lower()}"
                file_bukti.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        cursor = conn.cursor()
        cursor.execute('''UPDATE pendaftaran SET tgl_pendaftaran=?, hari_request=?, no_antrian=?, nama_pemilik=?, alamat_pemilik=?, no_hp=?, no_kendaraan=?, no_uji=?, merk_tipe=?, jenis_kendaraan=?, tahun_buat=?, no_mesin=?, bahan_bakar=?, nama_file_bukti=?, nik_pemilik=? WHERE id=?''', (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), hari_request, no_antrian, request.form['nama_pemilik'], request.form['alamat_pemilik'], request.form['no_hp'], request.form['no_kendaraan'].upper(), request.form['no_uji'], request.form['merk_tipe'], request.form['jenis_kendaraan'], request.form['tahun_buat'], request.form['no_mesin'], request.form['bahan_bakar'], filename, session.get('nik'), id))
        conn.commit()
        conn.close()
        save_to_excel()
        return redirect(url_for('sukses', id=id))
    data = conn.execute('SELECT * FROM pendaftaran WHERE id = ?', (id,)).fetchone()
    conn.close()
    if data:
        min_date = datetime.now().strftime('%Y-%m-%d')
        return render_template('edit_data.html', data=data, min_date=min_date)
    return "Data tidak ditemukan", 404

@app.route('/sukses/<int:id>')
def sukses(id):
    if not session.get('nik') and not session.get('role') == 'admin': return redirect(url_for('login'))
    conn = sqlite3.connect('database.db')
    pendaftar = conn.execute('SELECT * FROM pendaftaran WHERE id = ?', (id,)).fetchone()
    conn.close()
    if pendaftar: return render_template('sukses.html', data=pendaftar)
    return "Data pendaftaran tidak ditemukan!", 404

@app.route('/panduan')
def panduan():
    if session.get('role') != 'user': return redirect(url_for('login'))
    return render_template('panduan.html')

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return redirect(url_for('static', filename='uploads/' + filename), code=301)


# --- BLOK UNTUK MENJALANKAN APLIKASI ---
if __name__ == '__main__':
    with app.app_context():
        init_db()
    if not os.path.exists(UPLOAD_FOLDER):
        os.makedirs(UPLOAD_FOLDER)
    
    # Jalankan server agar bisa diakses dari jaringan lokal
    app.run(host='0.0.0.0', debug=True)

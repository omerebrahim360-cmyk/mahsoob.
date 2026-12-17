import sqlite3, json, os, hashlib, secrets
from datetime import datetime

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, 'mahsoob.db')

def now(): return datetime.now().isoformat(timespec='seconds')

def pin_hash(pin, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', str(pin).encode(), salt.encode(), 180000).hex()
    return salt, digest

class Database:
    def __init__(self, path=DB_PATH):
        self.path = path
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute('PRAGMA foreign_keys=ON')
        self.init_db()

    def init_db(self):
        self.conn.executescript('''
        CREATE TABLE IF NOT EXISTS shops(id INTEGER PRIMARY KEY, name TEXT NOT NULL, address TEXT DEFAULT '', phones TEXT DEFAULT '[]', logo_path TEXT DEFAULT '', invoice_note TEXT DEFAULT '', created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, shop_id INTEGER, username TEXT UNIQUE NOT NULL, full_name TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('owner','worker')), salt TEXT NOT NULL, pin_hash TEXT NOT NULL, active INTEGER DEFAULT 1, created_at TEXT NOT NULL, FOREIGN KEY(shop_id) REFERENCES shops(id));
        CREATE TABLE IF NOT EXISTS currencies(id INTEGER PRIMARY KEY, shop_id INTEGER NOT NULL, code TEXT NOT NULL, label TEXT NOT NULL, symbol TEXT DEFAULT '', is_base INTEGER DEFAULT 0, UNIQUE(shop_id,code), FOREIGN KEY(shop_id) REFERENCES shops(id));
        CREATE TABLE IF NOT EXISTS exchange_rates(id INTEGER PRIMARY KEY, shop_id INTEGER NOT NULL, from_code TEXT NOT NULL, to_code TEXT NOT NULL, rate REAL NOT NULL, effective_at TEXT NOT NULL, FOREIGN KEY(shop_id) REFERENCES shops(id));
        CREATE TABLE IF NOT EXISTS parties(id INTEGER PRIMARY KEY, shop_id INTEGER NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('customer','supplier')), name TEXT NOT NULL, phone TEXT DEFAULT '', address TEXT DEFAULT '', photo_path TEXT DEFAULT '', opening_balance REAL DEFAULT 0, opening_currency TEXT DEFAULT '', created_at TEXT NOT NULL, FOREIGN KEY(shop_id) REFERENCES shops(id));
        CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, shop_id INTEGER NOT NULL, name TEXT NOT NULL, sku TEXT DEFAULT '', unit TEXT DEFAULT 'قطعة', quantity REAL DEFAULT 0, cost REAL DEFAULT 0, cost_currency TEXT DEFAULT '', sale_price REAL DEFAULT 0, sale_currency TEXT DEFAULT '', created_at TEXT NOT NULL, FOREIGN KEY(shop_id) REFERENCES shops(id));
        CREATE TABLE IF NOT EXISTS invoices(id INTEGER PRIMARY KEY, shop_id INTEGER NOT NULL, invoice_no TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('sale','purchase')), party_id INTEGER, receiver_name TEXT DEFAULT '', receiver_phone TEXT DEFAULT '', delivered_by TEXT DEFAULT '', currency TEXT NOT NULL, original_total REAL NOT NULL, base_currency TEXT DEFAULT '', exchange_rate REAL DEFAULT 1, base_total REAL DEFAULT 0, payment_method TEXT DEFAULT 'cash', note TEXT DEFAULT '', created_by INTEGER, created_at TEXT NOT NULL, immutable INTEGER DEFAULT 1, UNIQUE(shop_id,invoice_no), FOREIGN KEY(shop_id) REFERENCES shops(id), FOREIGN KEY(party_id) REFERENCES parties(id), FOREIGN KEY(created_by) REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS invoice_lines(id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL, item_id INTEGER, item_name TEXT NOT NULL, quantity REAL NOT NULL, unit_price REAL NOT NULL, line_total REAL NOT NULL, FOREIGN KEY(invoice_id) REFERENCES invoices(id), FOREIGN KEY(item_id) REFERENCES items(id));
        CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY, shop_id INTEGER NOT NULL, party_id INTEGER, direction TEXT NOT NULL, amount REAL NOT NULL, currency TEXT NOT NULL, exchange_rate REAL DEFAULT 1, base_amount REAL DEFAULT 0, method TEXT DEFAULT '', receipt_path TEXT DEFAULT '', note TEXT DEFAULT '', created_by INTEGER, created_at TEXT NOT NULL, FOREIGN KEY(shop_id) REFERENCES shops(id), FOREIGN KEY(party_id) REFERENCES parties(id));
        CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY, shop_id INTEGER NOT NULL, title TEXT NOT NULL, amount REAL NOT NULL, currency TEXT NOT NULL, exchange_rate REAL DEFAULT 1, base_amount REAL DEFAULT 0, recurring TEXT DEFAULT '', created_by INTEGER, created_at TEXT NOT NULL, FOREIGN KEY(shop_id) REFERENCES shops(id));
        CREATE TABLE IF NOT EXISTS stock_moves(id INTEGER PRIMARY KEY, shop_id INTEGER NOT NULL, item_id INTEGER NOT NULL, move_type TEXT NOT NULL, quantity REAL NOT NULL, reference TEXT DEFAULT '', created_by INTEGER, created_at TEXT NOT NULL, FOREIGN KEY(item_id) REFERENCES items(id));
        CREATE TABLE IF NOT EXISTS shifts(id INTEGER PRIMARY KEY, shop_id INTEGER NOT NULL, user_id INTEGER NOT NULL, opening_cash REAL DEFAULT 0, closing_cash REAL, expected_cash REAL, started_at TEXT NOT NULL, ended_at TEXT, note TEXT DEFAULT '', FOREIGN KEY(shop_id) REFERENCES shops(id), FOREIGN KEY(user_id) REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS audit_logs(id INTEGER PRIMARY KEY, shop_id INTEGER, user_id INTEGER, action TEXT NOT NULL, entity TEXT NOT NULL, entity_id INTEGER, details TEXT DEFAULT '', created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY, shop_id INTEGER NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, UNIQUE(shop_id,key));
        CREATE TABLE IF NOT EXISTS sync_queue(id INTEGER PRIMARY KEY, table_name TEXT NOT NULL, record_id INTEGER NOT NULL, operation TEXT NOT NULL, created_at TEXT NOT NULL, synced INTEGER DEFAULT 0);
        ''')
        self.conn.commit()
        # Demo owner only on first launch. Replace PIN after initial setup.
        if not self.conn.execute('SELECT 1 FROM users LIMIT 1').fetchone():
            salt, digest = pin_hash('1111')
            self.conn.execute('INSERT INTO users(shop_id,username,full_name,role,salt,pin_hash,created_at) VALUES(NULL,?,?,?,?,?,?)', ('owner','المالك','owner',salt,digest,now()))
            self.conn.commit()

    def log(self, shop_id, user_id, action, entity, entity_id=None, details=''):
        self.conn.execute('INSERT INTO audit_logs(shop_id,user_id,action,entity,entity_id,details,created_at) VALUES(?,?,?,?,?,?,?)', (shop_id,user_id,action,entity,entity_id,details,now()))
        self.conn.commit()

    def authenticate(self, username, pin):
        row = self.conn.execute('SELECT * FROM users WHERE username=? AND active=1', (username.strip(),)).fetchone()
        if not row: return None
        _, digest = pin_hash(pin, row['salt'])
        return dict(row) if secrets.compare_digest(digest, row['pin_hash']) else None

    def create_shop(self, name, address='', phones='', note='', user_id=None):
        cur = self.conn.execute('INSERT INTO shops(name,address,phones,invoice_note,created_at) VALUES(?,?,?,?,?)', (name,address,json.dumps([x.strip() for x in phones.split(',') if x.strip()],ensure_ascii=False),note,now()))
        sid = cur.lastrowid
        self.conn.execute('INSERT OR IGNORE INTO currencies(shop_id,code,label,symbol,is_base) VALUES(?,?,?,?,1)', (sid,'SDG','جنيه سوداني','ج.س'))
        self.log(sid,user_id,'إنشاء محل','shop',sid,name)
        self.conn.commit(); return sid

    def add_party(self, shop_id, kind, name, phone='', address='', opening=0, currency='SDG', user_id=None):
        cur = self.conn.execute('INSERT INTO parties(shop_id,kind,name,phone,address,opening_balance,opening_currency,created_at) VALUES(?,?,?,?,?,?,?,?)', (shop_id,kind,name,phone,address,float(opening or 0),currency,now()))
        self.log(shop_id,user_id,'إضافة '+kind,'party',cur.lastrowid,name); self.conn.commit(); return cur.lastrowid

    def add_item(self, shop_id, name, qty=0, cost=0, cost_currency='SDG', price=0, sale_currency='SDG', user_id=None):
        cur = self.conn.execute('INSERT INTO items(shop_id,name,quantity,cost,cost_currency,sale_price,sale_currency,created_at) VALUES(?,?,?,?,?,?,?,?)', (shop_id,name,float(qty or 0),float(cost or 0),cost_currency,float(price or 0),sale_currency,now()))
        self.conn.execute('INSERT INTO stock_moves(shop_id,item_id,move_type,quantity,created_by,created_at) VALUES(?,?,?,?,?,?)', (shop_id,cur.lastrowid,'opening',float(qty or 0),user_id,now()))
        self.log(shop_id,user_id,'إضافة صنف','item',cur.lastrowid,name); self.conn.commit(); return cur.lastrowid

    def add_expense(self, shop_id, title, amount, currency='SDG', user_id=None):
        cur=self.conn.execute('INSERT INTO expenses(shop_id,title,amount,currency,created_by,created_at) VALUES(?,?,?,?,?,?)',(shop_id,title,float(amount),currency,user_id,now()))
        self.log(shop_id,user_id,'تسجيل مصروف','expense',cur.lastrowid,title); self.conn.commit(); return cur.lastrowid

    def add_currency(self, shop_id, code, label, symbol=''):
        self.conn.execute('INSERT OR IGNORE INTO currencies(shop_id,code,label,symbol) VALUES(?,?,?,?)',(shop_id,code.upper(),label,symbol)); self.conn.commit()

    def set_rate(self, shop_id, from_code, to_code, rate):
        self.conn.execute('INSERT INTO exchange_rates(shop_id,from_code,to_code,rate,effective_at) VALUES(?,?,?,?,?)',(shop_id,from_code,to_code,float(rate),now())); self.conn.commit()

    def list_rows(self, table, shop_id):
        allowed={'shops':'id,name,address,created_at','parties':'id,kind,name,phone,opening_balance,opening_currency','items':'id,name,quantity,cost,cost_currency,sale_price,sale_currency','expenses':'id,title,amount,currency,created_at','invoices':'id,invoice_no,kind,original_total,currency,created_at','currencies':'id,code,label,symbol'}
        if table not in allowed: return []
        if table=='shops': return [dict(r) for r in self.conn.execute(f'SELECT {allowed[table]} FROM shops ORDER BY id DESC')]
        return [dict(r) for r in self.conn.execute(f'SELECT {allowed[table]} FROM {table} WHERE shop_id=? ORDER BY id DESC',(shop_id,))]

    def backup_json(self, destination):
        data={}
        tables=['shops','users','currencies','exchange_rates','parties','items','invoices','invoice_lines','payments','expenses','stock_moves','shifts','audit_logs','settings']
        for table in tables:
            data[table]=[dict(r) for r in self.conn.execute(f'SELECT * FROM {table}')]
        with open(destination,'w',encoding='utf-8') as f: json.dump({'app':'Mahsoob','version':2,'created_at':now(),'data':data},f,ensure_ascii=False,indent=2)
        return destination

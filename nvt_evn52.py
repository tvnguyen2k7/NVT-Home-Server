# Adapted from EVN INFO 1.4.4 (tongtbgl/cskh_evn_info), MIT, commit 770f1cd4367d28e4804462cd9df009844a0df8ed.
# Copyright (c) 2026 tongtb. See EVN-LICENSE.txt.
import json,os,re,sqlite3,time,urllib.error,urllib.parse,urllib.request
from datetime import date,datetime,timedelta
from pathlib import Path
API='https://cskh.evn.com.vn/cskh/v1'
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36'
ROOT=Path('/var/lib/nvt-evn')
DB_PATH=str(ROOT/'evninfo.db')
OPTS={'bill_years':3}
def log(*args): pass
def hide(s): return 'EVN response error'
def db():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with db() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS accounts (code TEXT PRIMARY KEY, name TEXT, org TEXT, meter_point TEXT, station TEXT, station_name TEXT, meter_no TEXT, updated TEXT);
        CREATE TABLE IF NOT EXISTS daily (code TEXT, day TEXT, kwh REAL, reading REAL, read_at TEXT, src TEXT, PRIMARY KEY (code, day));
        CREATE TABLE IF NOT EXISTS bills (code TEXT, year INTEGER, month INTEGER, kwh REAL, amount REAL, vat REAL, total REAL, bill_id TEXT, issued TEXT, kind TEXT, src TEXT, PRIMARY KEY (code, year, month));
        CREATE TABLE IF NOT EXISTS outages (code TEXT, start TEXT, end TEXT, reason TEXT, station TEXT, type TEXT, status TEXT, PRIMARY KEY (code, start, station));
        CREATE TABLE IF NOT EXISTS info (code TEXT, key TEXT, value TEXT, PRIMARY KEY (code, key));
        CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS periods (code TEXT, year INTEGER, month INTEGER, start TEXT, end TEXT, kwh REAL, PRIMARY KEY (code, year, month));
        CREATE TABLE IF NOT EXISTS payments (code TEXT, year INTEGER, month INTEGER, status TEXT, paid TEXT, channel TEXT, due TEXT, debt REAL, PRIMARY KEY (code, year, month));
        ''')
        if 'login' not in [r['name'] for r in c.execute('PRAGMA table_info(accounts)')]: c.execute('ALTER TABLE accounts ADD COLUMN login TEXT')
        if 'open' not in [r['name'] for r in c.execute('PRAGMA table_info(periods)')]:   # thêm chỉ số đầu, cuối kỳ; xóa để tải lại đủ từ EVN
            c.execute('ALTER TABLE periods ADD COLUMN open REAL'); c.execute('ALTER TABLE periods ADD COLUMN close REAL'); c.execute('DELETE FROM periods')


def meta(key, value=None):
    with db() as c:
        if value is None:
            r = c.execute('SELECT value FROM meta WHERE key=?', (key,)).fetchone()
            return r[0] if r else None
        c.execute('INSERT OR REPLACE INTO meta VALUES (?,?)', (key, str(value)))


def num(s):
    """'3.107,48' / '3107.48' / '307.800 đ' / 5.06 → float (None nếu không đọc được)."""
    if s is None: return None
    if isinstance(s, (int, float)): return float(s)
    t = re.sub(r'[^\d,.\-]', '', str(s))
    if not t or not re.search(r'\d', t): return None
    if ',' in t and '.' in t: t = t.replace('.', '').replace(',', '.')          # kiểu VN: 3.107,48
    elif ',' in t: t = t.replace(',', '.')
    elif re.fullmatch(r'-?\d{1,3}(\.\d{3})+', t): t = t.replace('.', '')         # 307.800 = 307800
    try: return float(t)
    except ValueError: return None


class AuthError(RuntimeError): pass


class CSKH:
    """Đăng nhập cổng chung → /user/switch/<mã KH> lấy token của mã đó → đọc số liệu ở máy chủ của miền (/public/allconfig, URL_API) qua /api/evn/…"""
    def __init__(self, user, pw):
        self.user, self.pw, self.token, self.hosts = user, pw, None, None
        self.device = meta('device')
        if not self.device:
            self.device = os.urandom(8).hex(); meta('device', self.device)

    def _req(self, method, url, body=None):
        h = {'User-Agent': UA, 'Accept': 'application/json', 'X-deviceId': self.device}
        if self.token: h['Authorization'] = 'Bearer ' + self.token
        data = b'' if method == 'POST' else None
        if body is not None: h['Content-Type'] = 'application/json'; data = json.dumps(body).encode()
        for i in range(3):
            try:
                with OPEN.open(urllib.request.Request(checked_url(url), data=data, headers=h, method=method), timeout=40) as f: st, b = f.status, f.read(8*1024*1024+1)
                if len(b)>8*1024*1024: raise RuntimeError('EVN response too large')
            except urllib.error.HTTPError as e: st, b = e.code, e.read(65536)
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                if i == 2: raise
                time.sleep(5 * (i + 1)); continue
            try: j = json.loads(b)
            except ValueError: j = {}
            return st, j if isinstance(j, dict) else {}

    def _data(self, method, url, body=None):
        st, j = self._req(method, url, body); time.sleep(0.3)
        if st != 200 or j.get('success') is not True:
            raise RuntimeError(f'{urllib.parse.urlparse(url).path} → {st}')
        return j.get('data')

    def rows(self, method, url, body=None):
        r = self._data(method, url, body)
        return [x for x in r if isinstance(x, dict)] if isinstance(r, list) else []

    def start(self):
        """Dùng lại phiên cũ để không phải đăng nhập mỗi lần; hết hạn thì đăng nhập."""
        old = meta('session:' + self.user)
        if old:
            st, j = self._req('POST', API + '/auth/refresh', {'refreshToken': old, 'maKhachhang': None, 'donviquanly': None})
            d = j.get('data') or {}
            if st == 200 and d.get('accessToken'):
                self.token = d['accessToken']; meta('session:' + self.user, d.get('refreshToken') or old); return
        self.login()

    def login(self):
        self.token = None
        st, j = self._req('POST', API + '/auth/checkAccInUse', {'phone': self.user})   # đổi SĐT / mã KH sang tên đăng nhập thật
        if st >= 500 or st == 429: raise RuntimeError(f'Máy chủ EVN đang bận ({st})')
        a = j.get('data')
        if j.get('success') is True and a is None: raise AuthError('Tài khoản này chưa có trên EVN CSKH – đăng ký / chuyển đổi trong app EVN CSKH trước')
        a = a or {}
        if a.get('isDefaultPassVneid'): raise AuthError('Tài khoản còn mật khẩu mặc định – đặt mật khẩu trong app EVN CSKH trước')
        st, j = self._req('POST', API + '/auth/login', {'username': a.get('username') or self.user, 'password': self.pw, 'deviceInfo': {'deviceId': self.device, 'deviceType': 'Web'}})
        if st >= 500 or st == 429: raise RuntimeError(f'Máy chủ EVN đang bận ({st})')
        d = j.get('data') or {}
        if not d.get('accessToken'):
            m = str(j.get('message') or '')
            raise AuthError('captcha' if 'CAPTCHA' in m.upper() else 'login')
        self.token = d['accessToken']; meta('session:' + self.user, d.get('refreshToken') or '')

    def customers(self):
        return list({c['maKhang']: {'code': c['maKhang'], 'name': c.get('tenKhang'), 'org': c['maDviqly']} for c in self.rows('GET', API + '/user/me')}.values())

    def choose(self, code):
        """Chọn mã khách hàng, trả địa chỉ API của miền."""
        if self.hosts is None:
            self.hosts = {r.get('subdivisionid'): r['value'].rstrip('/') for r in self.rows('GET', API + '/public/allconfig')
                          if r.get('key') == 'URL_API' and re.match(r'https://[a-z0-9.-]+\.(cpc\.vn|npc\.com\.vn|evnspc\.vn|evnhanoi\.vn|evnhcmc\.vn|evn\.com\.vn)(/|$)', str(r.get('value')))}
        s = self._data('GET', API + '/user/switch/' + urllib.parse.quote(code, safe='')) or {}
        if not s.get('accessToken'): raise RuntimeError('EVN không cho chọn mã khách hàng')
        self.token = s['accessToken']
        base = self.hosts.get((s.get('data') or {}).get('maDviCaptct'))
        if not base: raise RuntimeError('Không rõ máy chủ EVN của mã khách hàng')
        return base + '/api/evn'


def when(s, out):
    """'01/01/2027 01:21[:00]' → ISO (None nếu không đọc được)."""
    for f in ('%d/%m/%Y %H:%M:%S', '%d/%m/%Y %H:%M', '%d/%m/%Y'):
        try: return datetime.strptime(str(s).strip(), f).strftime(out)
        except ValueError: pass
    return None


def by_day(rows, field):
    """Gộp theo ngày: có dòng tổng (KT) thì lấy KT, công tơ 3 giá thì cộng BT + CD + TD."""
    o = {}
    for r in rows:
        d, v = when(r.get('NGAY'), '%Y-%m-%d'), num(r.get(field))
        if d and v is not None: o.setdefault(d, {})[str(r.get('BCS') or 'KT').upper()] = v
    res = {}
    for d, b in o.items():
        p = [b[k] for k in ('BT', 'CD', 'TD') if k in b]
        if 'KT' in b or p: res[d] = b['KT'] if 'KT' in b else round(sum(p), 3)
    return res


def periods(rows):
    """Kỳ hóa đơn thật của EVN: {(năm, tháng): (ngày đầu, ngày cuối, kWh, chỉ số đầu, chỉ số cuối)}. Một tháng nhiều dòng (đổi công tơ, đổi giá) thì gộp."""
    o = {}
    for r in rows:
        a, b = when(r.get('NGAY_DKY'), '%Y-%m-%d'), when(r.get('NGAY_CKY'), '%Y-%m-%d'); k = str(r.get('BCS') or 'KT').upper()
        if not a or not b or a > b or k not in ('KT', 'BT', 'CD', 'TD'): continue
        try: p = o.setdefault((int(r['NAM']), int(r['THANG'])), [a, b, {}, []])
        except (KeyError, TypeError, ValueError): continue
        p[0], p[1] = min(p[0], a), max(p[1], b); p[2][k] = p[2].get(k, 0) + (num(r.get('DIEN_TTHU')) or 0)
        if k == 'KT': p[3].append((a, b, num(r.get('CHISO_CU')), num(r.get('CHISO_MOI')), r.get('SO_CTO')))
    one = lambda l: l and len({x[4] for x in l}) == 1   # kỳ có đổi công tơ thì không ghép chỉ số của hai công tơ
    return {k: (a, b, v['KT'] if 'KT' in v else round(sum(v.values()), 3), min(l, key=lambda x: x[0])[2] if one(l) else None, max(l, key=lambda x: x[1])[3] if one(l) else None) for k, (a, b, v, l) in o.items()}


def fetch_account(api, c, cust):   # commit trước mỗi lượt gọi mạng để không giữ khóa CSDL
    code, org = cust['code'], cust['org']
    base, today = api.choose(code), date.today()
    pts = api.rows('GET', base + '/customers/diemdo')
    point = (pts[0].get('MA_DDO') if pts else None) or code + '001'
    c.execute('''INSERT INTO accounts (code, name, org, meter_point, updated, login) VALUES (?,?,?,?,?,?) ON CONFLICT(code) DO UPDATE SET name=COALESCE(excluded.name, name), org=excluded.org,
                 meter_point=excluded.meter_point, updated=excluded.updated, login=excluded.login''', (code, cust['name'], org, point, datetime.now().isoformat(timespec='seconds'), api.user))
    c.commit()
    dm = lambda d: d.strftime('%d/%m/%Y')

    # sản lượng theo ngày: EVN chốt lúc khoảng 1h sáng hôm sau, chỉ trả khoảng 31 ngày gần nhất
    b = {'MA_DVIQLY': org, 'MA_DDO': point, 'TU_NGAY': dm(today - timedelta(days=30)), 'DEN_NGAY': dm(today)}
    kwh = by_day(api.rows('POST', base + '/tracuu/diennangngay', b), 'DIEN_TTHU')
    cs = api.rows('POST', base + '/tracuu/chisongay', b)
    reading, at = by_day(cs, 'CHISO_MOI'), {when(r.get('NGAY'), '%Y-%m-%d'): when(r.get('THOI_DIEM'), '%Y-%m-%dT%H:%M:%S') for r in cs}
    for d in sorted(set(kwh) | set(reading)):
        c.execute('''INSERT INTO daily (code, day, kwh, reading, read_at, src) VALUES (?,?,?,?,?,'cskh')
                     ON CONFLICT(code, day) DO UPDATE SET kwh=COALESCE(excluded.kwh, daily.kwh), reading=COALESCE(excluded.reading, daily.reading),
                     read_at=COALESCE(excluded.read_at, daily.read_at), src='cskh' ''', (code, d, kwh.get(d), reading.get(d), at.get(d)))

    # hóa đơn: lịch sử (không có tiền trước thuế) + 3 kỳ gần nhất (đủ tiền, thuế, tình trạng); gộp theo số hóa đơn. Lần đầu lấy bill_years năm
    known = c.execute("SELECT COUNT(*) FROM bills WHERE code=? AND src IN ('cpc','cskh')", (code,)).fetchone()[0]
    c.commit()
    i = today.year * 12 + today.month - 1 - (3 if known else int(OPTS.get('bill_years', 3)) * 12 - 1)
    cur = api.rows('POST', base + '/tracuu/hoadon')
    his = api.rows('POST', base + '/tracuu/lichsu-hoadon', {'TU_THANG_NAM': f'{i % 12 + 1:02d}/{i // 12}', 'DEN_THANG_NAM': today.strftime('%m/%Y')})
    inv, months = {}, {}
    for r in his + cur: inv.setdefault(str(r.get('ID_HDON') or ''), {}).update(r)
    for r in inv.values():
        if (r.get('LOAI_HDON') or 'TD') == 'TD' and r.get('LOAI_PSINH') != 'TH': months.setdefault((int(r['NAM']), int(r['THANG'])), []).append(r)
    for (y, m), l in months.items():
        def total(k):
            v = [num(r.get(k)) for r in l]
            return None if None in v else sum(v)
        if total('TONG_TIEN') is None: continue
        # tình trạng trả tiền: còn một hóa đơn chưa trả thì cả tháng là chưa trả; lịch sử cũ không ghi tình trạng thì coi như đã trả (trang EVN cũng vậy)
        s = [str(r.get('TTRANG_TTOAN') or 'DATT').strip() for r in l if r.get('LOAI_PSINH') != 'TH']; st = next((x for x in ('CHUATT', 'TTOANMOTPHAN') if x in s), next((x for x in s if x != 'DATT'), 'DATT'))
        last = lambda k: max((d for d in (when(r.get(k), '%Y-%m-%d') for r in l) if d), default=None)
        c.execute('INSERT OR REPLACE INTO payments VALUES (?,?,?,?,?,?,?,?)', (code, y, m, st, None if st in ('CHUATT', 'TTOANMOTPHAN') else last('NGAY_TTOAN'), next((r['KENH_THANH_TOAN'] for r in l if r.get('KENH_THANH_TOAN')), None), last('HAN_TTOAN'), sum(abs(num(r.get('TONG_NO')) or 0) for r in l)))
        c.execute('''INSERT INTO bills VALUES (?,?,?,?,?,?,?,?,'','Tiền điện','cskh') ON CONFLICT(code, year, month) DO UPDATE SET kwh=excluded.kwh,
                     amount=COALESCE(excluded.amount, bills.amount), vat=COALESCE(excluded.vat, bills.vat), total=excluded.total, bill_id=excluded.bill_id, src='cskh' ''',
                  (code, y, m, total('DIEN_TTHU'), total('SO_TIEN'), total('TIEN_GTGT'), total('TONG_TIEN'), str(l[-1].get('ID_HDON') or '')))

    # ngày đầu, ngày cuối từng kỳ: mỗi nơi chốt một ngày khác nhau, không phải lúc nào cũng cuối tháng
    try:
        have = c.execute('SELECT COUNT(*) FROM periods WHERE code=?', (code,)).fetchone()[0]; j = today.year * 12 + today.month - 1 - (3 if have else int(OPTS.get('bill_years', 3)) * 12 - 1)
        c.commit()
        for (y, m), (s, e, k, o, z) in periods(api.rows('POST', base + '/tracuu/chisothang', {'MA_DVIQLY': org, 'MA_DDO': point, 'MA_KHANG': code, 'TU_THANG_NAM': f'{j % 12 + 1:02d}/{j // 12}', 'DEN_THANG_NAM': today.strftime('%m/%Y')})).items():
            c.execute('INSERT OR REPLACE INTO periods (code, year, month, start, end, kwh, open, close) VALUES (?,?,?,?,?,?,?,?)', (code, y, m, s, e, k, o, z))
        p = c.execute('SELECT start, end, kwh FROM periods WHERE code=? ORDER BY end DESC LIMIT 1', (code,)).fetchone()
        if p:
            n, s = c.execute('SELECT COUNT(kwh), ROUND(COALESCE(SUM(kwh), 0), 2) FROM daily WHERE code=? AND day BETWEEN ? AND ?', (code, p['start'], p['end'])).fetchone()
            log(f"…{code[-4:]}: hóa đơn mới nhất {max(((int(x['THANG']), int(x['NAM']), x.get('TTRANG_TTOAN')) for x in cur), key=lambda v: (v[1], v[0]), default='chưa có')}, kỳ gần nhất {p['start']} → {p['end']}, EVN tính {p['kwh']:g} kWh, cộng theo ngày {s:g} kWh ({n} ngày)")
    except AuthError: raise
    except Exception as x: log('Chưa lấy được ngày chốt kỳ:', hide(str(x)))

    # tiền nợ, chỉ số mới nhất, tháng này
    debt = [r for r in cur if r.get('TTRANG_TTOAN') == 'CHUATT' or (r.get('TTRANG_TTOAN') == 'TTOANMOTPHAN' and r.get('LOAI_PSINH') != 'TH')]
    msum = lambda d: c.execute('SELECT ROUND(SUM(kwh), 2) FROM daily WHERE code=? AND substr(day,1,7)=?', (code, d.strftime('%Y-%m'))).fetchone()[0] or 0
    kv = {'hom_nay': None, 'hom_qua': kwh.get((today - timedelta(days=1)).isoformat()), 'tien_no': sum(abs(num(r.get('TONG_NO')) or 0) for r in debt),
          'thang_nay': msum(today), 'thang_truoc': msum(today.replace(day=1) - timedelta(days=1))}
    kv['san_luong_ky'] = kv['thang_nay']; p = c.execute('SELECT MAX(end) FROM periods WHERE code=?', (code,)).fetchone()[0]
    if p and (today - date.fromisoformat(p)).days <= 45:   # kỳ này = từ sau ngày chốt gần nhất
        kv['san_luong_ky'] = c.execute('SELECT ROUND(SUM(kwh), 2) FROM daily WHERE code=? AND day>?', (code, p)).fetchone()[0] or 0
    if cur:
        l = max(cur, key=lambda r: (int(r['NAM']), int(r['THANG']), int(r['KY'])))
        kv.update(ky_hoa_don=f"Kỳ {l['KY']} tháng {l['THANG']}, {l['NAM']}", tien_hoa_don=num(l.get('TONG_TIEN')), tinh_trang='Chưa thanh toán' if debt else 'Đã thanh toán')
    if reading:
        d = max(reading); kv['chi_so'] = reading[d]
        if at.get(d): kv['thoi_diem'] = datetime.fromisoformat(at[d]).strftime('%Hh%M - %d/%m/%Y')
    for k, v in kv.items(): c.execute('INSERT OR REPLACE INTO info VALUES (?,?,?)', (code, k, None if v is None else str(v)))

    c.commit()
    # lịch ngừng cấp điện: 7 ngày trước → 30 ngày tới
    try:
        l = api.rows('POST', base + '/tracuu/ngungcapdien', {'TU_NGAY': dm(today - timedelta(days=7)), 'DEN_NGAY': dm(today + timedelta(days=30))})
        c.execute('DELETE FROM outages WHERE code=? AND start>=?', (code, (today - timedelta(days=7)).isoformat()))   # lịch bị hoãn hay đổi giờ thì không để lại bản cũ
        c.execute("INSERT OR REPLACE INTO info VALUES (?, 'cat_dien_luc', ?)", (code, datetime.now().isoformat(timespec='minutes')))
        for o in l:
            a = when(o.get('TGIAN_BDAU'), '%Y-%m-%dT%H:%M')
            if a and str(o.get('TTHAI_HOAN') or '').strip().lower() not in ('1', 'true', 'y', 'yes', 'hoãn', 'đã hoãn'):
                c.execute("INSERT OR REPLACE INTO outages VALUES (?,?,?,?,?,'','')", (code, a, when(o.get('TGIAN_KTHUC'), '%Y-%m-%dT%H:%M') or '', o.get('LY_DO') or '', o.get('KHUVUCMATDIEN') or ''))
    except RuntimeError as e: log(code, 'lịch cắt điện', e)



# NVT integration: no HA, telemetry, externally reachable listener or payment calls.
import math, secrets, tempfile
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None
OPEN=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
def checked_url(url):
    p=urllib.parse.urlsplit(url)
    host=p.hostname or ''
    domains=('cpc.vn','npc.com.vn','evnspc.vn','evnhanoi.vn','evnhcmc.vn','evn.com.vn')
    if p.scheme!='https' or p.username or p.password or p.port not in (None,443) or not any(host.endswith('.'+d) for d in domains):
        raise RuntimeError('Unapproved EVN API host')
    return url

def read(name,default=None):
    try:
        with (ROOT/name).open('r') as f:return json.load(f)
    except (OSError,ValueError):return default

def write(name,data):
    fd,p=tempfile.mkstemp(prefix='.evn-',dir=ROOT)
    try:
        with os.fdopen(fd,'w') as f:
            json.dump(data,f,ensure_ascii=False,allow_nan=False);f.flush();os.fsync(f.fileno())
        os.replace(p,ROOT/name)
    finally:
        if os.path.exists(p):os.unlink(p)

def config():
    return read('config.json',{}) or {}

def status():
    c=config();v=read('status.json',{}) or {}
    if v.get('rev')!=c.get('rev'):v={}
    return dict(configured=bool(c.get('username')),username=c.get('username',''),customer=c.get('customer',''),share=c.get('share',''),interval=c.get('interval',180),running=v.get('running',False),error=v.get('error'),updated=v.get('updated'),customers=v.get('customers',[]),data=v.get('data'),pending=bool(c.get('username')) and not v)

def admin(d):
    op=d.get('op')
    old=config()
    if op=='status':return status()
    if op=='save':
        u=d.get('username','');p=d.get('evnPassword','');customer=d.get('customer','');share=d.get('share','');interval=d.get('interval',180)
        if not isinstance(u,str) or not 1<=len(u.strip())<=100 or not isinstance(p,str) or len(p)>256 or not isinstance(customer,str) or not re.fullmatch('[A-Za-z0-9_-]{0,40}',customer) or not isinstance(share,str) or len(share)>500 or type(interval)!=int or interval not in (60,180,360,720):
            raise ValueError('Kiểm tra tài khoản, mã khách hàng và chu kỳ.')
        u=u.strip(); names=sorted(set(x.strip().lower() for x in share.split(',') if x.strip()))
        if any(not re.fullmatch('[a-z0-9][a-z0-9_.-]{2,31}',x) for x in names):raise ValueError('Danh sách quyền xem: nhập tên Dashboard, phân cách bằng dấu phẩy.')
        if not p and u==old.get('username'):p=old.get('password','')
        if not p:raise ValueError('Nhập mật khẩu EVN.')
        same_credentials=u==old.get('username') and p==old.get('password')
        write('config.json',dict(username=u,password=p,customer=customer,share=','.join(names),interval=interval,rev=secrets.token_hex(12),authrev=old.get('authrev') if same_credentials else secrets.token_hex(12)))
    elif op=='refresh':
        if not old.get('username'):raise ValueError('Chưa thiết lập tài khoản EVN.')
        write('request.json',dict(id=secrets.token_hex(12),at=time.time()))
    elif op=='disable':
        # Retain historical readings locally, remove access and credentials.
        write('config.json',dict(rev=secrets.token_hex(12)))
        write('request.json',dict(id=secrets.token_hex(12),at=time.time()))
    else:raise ValueError('Thao tác EVN không hợp lệ.')
    return status()

def viewer(name):
    c=config()
    if not c.get('username') or (name!='@admin' and name not in c.get('share','').split(',')):return {'available':False}
    v=read('status.json',{}) or {}
    if v.get('rev')!=c.get('rev'):return {'available':True,'pending':True}
    # No login, password, meter/customer identifiers or private customer metadata.
    return {'available':True,'error':v.get('error'),'running':v.get('running',False),'updated':v.get('updated'),'data':v.get('data')}

def finite(v):
    return v if isinstance(v,(float,int)) and math.isfinite(v) else None

def stored_num(v):
    try:return finite(float(v))
    except (TypeError,ValueError):return None

def summarize(code):
    with db() as c:
        today=date.today();ym=today.strftime('%Y-%m')
        last=c.execute('SELECT day,kwh,reading FROM daily WHERE code=? AND day<? AND kwh IS NOT NULL ORDER BY day DESC LIMIT 1',(code,today.isoformat())).fetchone()
        month=c.execute('SELECT SUM(kwh),COUNT(kwh) FROM daily WHERE code=? AND substr(day,1,7)=? AND day<?',(code,ym,today.isoformat())).fetchone()
        days=[dict(r) for r in c.execute('SELECT day,kwh FROM daily WHERE code=? AND day<? AND kwh IS NOT NULL ORDER BY day DESC LIMIT 31',(code,today.isoformat()))]
        bills=[dict(r) for r in c.execute('SELECT b.year,b.month,b.kwh,b.total,p.status,p.due FROM bills b LEFT JOIN payments p ON p.code=b.code AND p.year=b.year AND p.month=b.month WHERE b.code=? ORDER BY b.year DESC,b.month DESC LIMIT 12',(code,))]
        info={r['key']:r['value'] for r in c.execute('SELECT key,value FROM info WHERE code=?',(code,))}
        nxt=[dict(r) for r in c.execute('SELECT start,end FROM outages WHERE code=? AND start>=? ORDER BY start LIMIT 10',(code,datetime.now().isoformat(timespec='minutes')))]
        period=c.execute('SELECT start,end,kwh FROM periods WHERE code=? ORDER BY end DESC LIMIT 1',(code,)).fetchone()
        if last:last=dict(last)
        for row in days+bills+([last] if last else []):
            for k in ('kwh','total','reading'):
                if k in row:row[k]=finite(row[k])
        # Distinguish missing from zero and known days from calendar-month total.
        return dict(last=last,month=finite(month[0]),monthDays=month[1],monthLabel=ym,days=days,bills=bills,debt=stored_num(info.get('tien_no')),reading=stored_num(info.get('chi_so')),period=dict(start=period['start'],end=period['end'],kwh=finite(period['kwh'])) if period else None,outages=nxt,outageChecked=info.get('cat_dien_luc'))

def collect(c,prev):
    rev=c['rev']; same=prev.get('rev')==rev
    v=dict(rev=rev,running=True,updated=prev.get('updated') if same else None,data=prev.get('data') if same else None,customers=prev.get('customers',[]) if same else [])
    def publish():
        if config().get('rev')==rev:write('status.json',v)
    publish()
    try:
        api=CSKH(c['username'],c['password'])
        if meta('nvt-authrev')!=c.get('authrev'):
            with db() as conn:conn.execute("DELETE FROM meta WHERE key LIKE 'session:%'")
            api.login();meta('nvt-authrev',c['authrev'])
        else:api.start()
        customers=api.customers()
        v['customers']=[x['code'] for x in customers]
        chosen=next((x for x in customers if x['code']==c.get('customer')),None) if c.get('customer') else (customers[0] if len(customers)==1 else None)
        if not chosen:
            v['error']='Chọn mã khách hàng trong NVT Admin.' if customers else 'Tài khoản chưa có mã khách hàng.'
            v['data']=None
        else:
            with db() as conn:fetch_account(api,conn,chosen)
            v['data']=summarize(chosen['code']);v['updated']=datetime.now().astimezone().isoformat(timespec='seconds');v['error']=None
    except AuthError as e:
        v['error']='EVN cần xác nhận CAPTCHA trên cổng CSKH.' if str(e)=='captcha' else 'Không đăng nhập được EVN. Kiểm tra tài khoản trên cổng CSKH.'
    except Exception:
        v['error']='Không lấy được dữ liệu EVN. Kiểm tra kết nối hoặc thử lại sau.'
    finally:
        v['running']=False;publish()

def main():
    os.umask(0o077)
    init_db()
    seen=None;wake=None;next_at=0;last=0
    while True:
        c=config();r=read('request.json',{}) or {};rev=c.get('rev')
        if not c.get('username'):
            if rev!=seen:
                with db() as conn:conn.execute("DELETE FROM meta WHERE key LIKE 'session:%' OR key='nvt-authrev'")
                write('status.json',dict(rev=rev,running=False))
            seen=rev;wake=r.get('id');time.sleep(5);continue
        now=time.monotonic()
        if rev!=seen or now>=next_at or (r.get('id')!=wake and now-last>=60):
            seen=rev;wake=r.get('id');last=now
            collect(c,read('status.json',{}) or {})
            next_at=time.monotonic()+c.get('interval',180)*60
        time.sleep(5)

if __name__=='__main__':main()

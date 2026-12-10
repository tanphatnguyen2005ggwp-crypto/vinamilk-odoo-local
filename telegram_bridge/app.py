"""Odoo Won -> Telegram -> Odoo internal note; standard library only.

HTTP returns 202 after durable enqueue because Odoo's webhook timeout is 1s.
The worker reads the committed Won record, posts to Telegram, persists the
message ID, then writes the note. Repeated webhooks do not send another message.
Credentials and the optional ingress secret are environment variables only.
"""
from contextlib import contextmanager
import hmac
import json
import os
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get('BRIDGE_PORT', '18091'))
RPC_URL = os.environ.get('ODOO_BRIDGE_URL', 'http://odoo:8069').rstrip('/') + '/jsonrpc'
DB = os.environ.get('ODOO_API_DB', 'vinamilk_crm')
LOGIN = os.environ.get('ODOO_TELEGRAM_LOGIN') or os.environ.get('ODOO_API_LOGIN', 'api.crm')
PASSWORD = os.environ.get('ODOO_TELEGRAM_PASSWORD') or os.environ.get('ODOO_API_PASSWORD', '')
BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN', '')
CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID', '')
SECRET = os.environ.get('TELEGRAM_WEBHOOK_SECRET', '')
QUEUE_DB = os.environ.get('TELEGRAM_QUEUE_DB', '/data/telegram.sqlite3')
PREFIX = 'Đã gửi chúc mừng Telegram: '
WAKE = threading.Event()


def log(event, **values):
    # Never log request URLs, Telegram responses, credentials, or chat identifiers.
    print(json.dumps(dict(event=event, **values), ensure_ascii=False), flush=True)


def rpc(service, method, args):
    payload = {'jsonrpc': '2.0', 'method': 'call', 'id': 1,
               'params': {'service': service, 'method': method, 'args': args}}
    req = urllib.request.Request(RPC_URL, data=json.dumps(payload).encode(),
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=15) as response:
        result = json.load(response)
    if 'error' in result:
        # Tracebacks and raw RPC arguments may contain sensitive information.
        data = result['error'].get('data', {})
        detail = str(data.get('message', ''))[:500]
        for secret in [PASSWORD, BOT_TOKEN, CHAT_ID, SECRET]:
            if secret:
                detail = detail.replace(secret, '[redacted]')
        raise RuntimeError('Odoo RPC rejected callback: ' + data.get('name', 'RPCError') + ': ' + detail)
    return result.get('result')


def model(uid, name, method, args, kwargs=None):
    return rpc('object', 'execute_kw', [DB, uid, PASSWORD, name, method, args, kwargs or {}])


@contextmanager
def connect():
    db = sqlite3.connect(QUEUE_DB, timeout=20)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def init_queue():
    os.makedirs(os.path.dirname(os.path.abspath(QUEUE_DB)), exist_ok=True)
    with connect() as db:
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('''CREATE TABLE IF NOT EXISTS jobs (
            lead_id INTEGER PRIMARY KEY, status TEXT NOT NULL DEFAULT 'pending',
            telegram_status TEXT, telegram_message_id INTEGER, note_id INTEGER,
            attempts INTEGER NOT NULL DEFAULT 0, next_try REAL NOT NULL DEFAULT 0)''')


def send_telegram(text):
    if not BOT_TOKEN or not CHAT_ID:
        log('WARNING_TELEGRAM_NOT_CONFIGURED', detail='Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID; writing Odoo test note')
        return 'skipped_missing_config', None
    req = urllib.request.Request('https://api.telegram.org/bot' + BOT_TOKEN + '/sendMessage',
        data=json.dumps({'chat_id': CHAT_ID, 'text': text}, ensure_ascii=False).encode('utf-8'),
        headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            result = json.load(response)
        if not result.get('ok'):
            log('WARNING_TELEGRAM_DELIVERY_FAILED')
            return 'failed', None
        return 'sent', result['result']['message_id']
    except (urllib.error.URLError, TimeoutError, ValueError):
        # A timeout can mean Telegram accepted the message. Do not blindly retry
        # delivery and spam the chat; still write an honest status in the note.
        log('WARNING_TELEGRAM_DELIVERY_UNCONFIRMED')
        return 'unconfirmed', None


def process(job):
    uid = rpc('common', 'authenticate', [DB, LOGIN, PASSWORD, {}])
    if not uid:
        raise RuntimeError('Odoo callback authentication unavailable')
    lead_id = job['lead_id']
    rows = model(uid, 'crm.lead', 'search_read', [[('id', '=', lead_id)]],
        {'fields': ['name', 'partner_id', 'expected_revenue', 'create_uid', 'stage_id', 'active']})
    if not rows:
        # The outbound HTTP hook may arrive before Odoo commits its transaction.
        raise RuntimeError('Won record not yet committed or accessible')
    lead = rows[0]
    stage = model(uid, 'crm.stage', 'read', [[lead['stage_id'][0]], ['is_won']])[0]
    if not stage['is_won'] or not lead['active']:
        raise RuntimeError('Record is not an active Won opportunity')
    creator = lead['create_uid'][1]
    customer = lead['partner_id'][1] if lead['partner_id'] else 'Chưa gắn khách hàng'
    revenue = format(lead['expected_revenue'], ',.0f').replace(',', '.')
    text = f"Chúc mừng {creator} đã chốt thành công cơ hội {lead['name']}, khách hàng {customer}, doanh thu {revenue} VND!"
    existing = model(uid, 'mail.message', 'search_read', [[('model', '=', 'crm.lead'),
        ('res_id', '=', lead_id), ('body', 'ilike', PREFIX)]], {'fields': ['id'], 'limit': 1})
    if existing:
        with connect() as db:
            db.execute("UPDATE jobs SET status='done',note_id=? WHERE lead_id=?", (existing[0]['id'], lead_id))
        return
    telegram_status, message_id = job['telegram_status'], job['telegram_message_id']
    if not telegram_status:
        telegram_status, message_id = send_telegram(text)
        with connect() as db:
            db.execute('UPDATE jobs SET telegram_status=?,telegram_message_id=? WHERE lead_id=?',
                       (telegram_status, message_id, lead_id))
    note = PREFIX + text + '\nTrạng thái Telegram: ' + telegram_status
    if telegram_status != 'sent':
        note += ' (chưa xác nhận gửi thật; ghi chú kiểm thử)'
    note_id = model(uid, 'crm.lead', 'message_post', [[lead_id]],
        {'body': note, 'subtype_xmlid': 'mail.mt_note',
         'context': {'mail_notify_force_send': False, 'mail_post_autofollow': False}})
    with connect() as db:
        db.execute("UPDATE jobs SET status='done',note_id=? WHERE lead_id=?", (note_id, lead_id))
    log('lead_won_processed', lead_id=lead_id, telegram_status=telegram_status,
        telegram_message_id=message_id, note_id=note_id)


def worker():
    while True:
        with connect() as db:
            jobs = db.execute("SELECT * FROM jobs WHERE status='pending' AND next_try<=? ORDER BY lead_id LIMIT 10", (time.time(),)).fetchall()
        for job in jobs:
            try:
                process(job)
            except Exception as error:
                attempts = job['attempts'] + 1
                with connect() as db:
                    db.execute('UPDATE jobs SET attempts=?,next_try=? WHERE lead_id=?',
                               (attempts, time.time() + min(60, 2 ** min(attempts, 6)), job['lead_id']))
                log('callback_retry', lead_id=job['lead_id'], attempt=attempts, error_type=type(error).__name__,
                    reason=str(error) if type(error) is RuntimeError else 'Transport or processing error')
        WAKE.wait(1)
        WAKE.clear()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, values):
        body = json.dumps(values, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if urllib.parse.urlsplit(self.path).path != '/health':
            return self.reply(404, {'error': 'Not found'})
        with connect() as db:
            pending = db.execute("SELECT count(*) FROM jobs WHERE status='pending'").fetchone()[0]
        self.reply(200, {'status': 'ok', 'service': 'telegram_bridge', 'pending': pending,
                         'telegram_configured': bool(BOT_TOKEN and CHAT_ID)})

    def do_POST(self):
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path != '/webhook/lead-won':
            return self.reply(404, {'error': 'Not found'})
        key = self.headers.get('X-Bridge-Secret') or urllib.parse.parse_qs(parsed.query).get('key', [''])[0]
        if SECRET and not hmac.compare_digest(key, SECRET):
            return self.reply(403, {'error': 'Forbidden'})
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 65536:
                raise ValueError('Invalid body size')
            payload = json.loads(self.rfile.read(size))
            lead_id = payload.get('_id')
            if type(lead_id) is not int or lead_id <= 0 or payload.get('_model', 'crm.lead') != 'crm.lead':
                raise ValueError('Expected a crm.lead _id')
        except (ValueError, TypeError, AttributeError):
            return self.reply(400, {'error': 'Invalid webhook payload'})
        with connect() as db:
            db.execute('INSERT OR IGNORE INTO jobs(lead_id) VALUES (?)', (lead_id,))
        WAKE.set()
        self.reply(202, {'status': 'queued', 'lead_id': lead_id})


if __name__ == '__main__':
    if not PASSWORD or not SECRET:
        raise SystemExit('Missing callback credential or TELEGRAM_WEBHOOK_SECRET; run setup_integrations.py')
    init_queue()
    threading.Thread(target=worker, daemon=True).start()
    log('bridge_started', port=PORT, telegram_configured=bool(BOT_TOKEN and CHAT_ID))
    ThreadingHTTPServer(('0.0.0.0', PORT), Handler).serve_forever()

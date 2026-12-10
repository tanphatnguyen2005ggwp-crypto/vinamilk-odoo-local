#!/usr/bin/env python3
"""Lightweight WordPress & WooCommerce -> Odoo 18 JSON-RPC Bridge (A4.8)."""

import datetime
import html
import json
import math
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BRIDGE_HOST = "0.0.0.0"
BRIDGE_PORT = int(os.environ.get("BRIDGE_PORT", "18081"))
ODOO_BASE_URL = (
    os.environ.get("ODOO_BRIDGE_URL")
    or os.environ.get("ODOO_API_URL")
    or "http://odoo:8069"
).rstrip("/")
ODOO_JSONRPC_URL = f"{ODOO_BASE_URL}/jsonrpc"
ODOO_DB = os.environ.get("ODOO_API_DB", "vinamilk_crm")
ODOO_LOGIN = os.environ.get("ODOO_API_LOGIN", "api.crm")
ODOO_PASSWORD = os.environ.get("ODOO_API_PASSWORD", "")
LOG_FILE = os.environ.get("BRIDGE_LOG_FILE", "/logs/a48_bridge.log")
SYNC_LOCK = threading.RLock()


def normalized_email(value):
    email = str(value or "").strip().lower()
    if not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", email):
        raise ValueError("A valid customer email is required")
    return email


def natural_lead_name(need, customer):
    """Keep customer-facing titles free of old grading/test prefixes."""
    title = re.sub(r"\[(?:WP-LEAD|TEST-WEBHOOK)\]", "", str(need), flags=re.I)
    title = re.sub(r"\b(?:A47|A[4578](?:[a-f])?|B[59])(?:[.-][A-Za-z0-9]+)*\b", "", title, flags=re.I)
    title = re.sub(r"\s*\|\s*Đợt\s+\d+\s*$", "", title, flags=re.I)
    title = re.sub(r"\s+", " ", title).strip(" |·—-:") or "Đăng ký tư vấn Website"
    customer = str(customer).strip()
    return (f"{title} - {customer}" if customer and not title.casefold().endswith(customer.casefold()) else title)[:180]


def write_log(event: str, detail: dict) -> None:
    record = {
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "event": event,
        **detail,
    }
    line = json.dumps(record, ensure_ascii=False)
    print(line, flush=True)
    log_dir = os.path.dirname(LOG_FILE)
    if log_dir and os.path.isdir(log_dir):
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass


class OdooRpcError(RuntimeError):
    pass


class OdooClient:
    def __init__(self, url: str, db: str, login: str, password: str) -> None:
        self.url = url
        self.db = db
        self.login = login
        self.password = password
        self._req_id = 0

    def _rpc(self, service: str, method: str, args: list):
        self._req_id += 1
        body = json.dumps(
            {
                "jsonrpc": "2.0",
                "method": "call",
                "params": {"service": service, "method": method, "args": args},
                "id": self._req_id,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            self.url,
            data=body,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            reply = json.loads(resp.read().decode("utf-8"))
        if "error" in reply:
            err_data = reply["error"].get("data") or {}
            err_name = err_data.get("name", "OdooRpcError")
            err_msg = err_data.get("message") or reply["error"].get("message", "RPC error")
            raise OdooRpcError(f"{err_name}: {err_msg}")
        return reply.get("result")

    def authenticate(self) -> int:
        if not self.password:
            raise OdooRpcError("Missing ODOO_API_PASSWORD in environment")
        uid = self._rpc("common", "authenticate", [self.db, self.login, self.password, {}])
        if not isinstance(uid, int) or uid <= 0:
            raise OdooRpcError(f"Authentication failed for {self.login} on {self.db}")
        return uid

    def execute_kw(self, uid: int, model: str, method: str, args: list, kwargs: dict | None = None):
        return self._rpc(
            "object",
            "execute_kw",
            [self.db, uid, self.password, model, method, args, kwargs or {}],
        )


def first_non_empty(data: dict, keys: list[str]) -> str:
    for key in keys:
        val = data.get(key)
        if val is not None:
            text = str(val).strip()
            if text:
                return text
    return ""


def parse_form_urlencoded(raw_text: str) -> dict:
    parsed = urllib.parse.parse_qs(raw_text, keep_blank_values=True)
    return {k: (v[0] if len(v) == 1 else v) for k, v in parsed.items()}


def parse_flexible_payload(content_type: str, raw_text: str) -> tuple[str, dict]:
    """Return (detected_format, payload_dict) supporting JSON and x-www-form-urlencoded."""
    ctype = (content_type or "").split(";")[0].strip().lower()
    stripped = raw_text.strip()
    if not stripped:
        return ("empty", {})
    if ctype == "application/json" or (not ctype and stripped.startswith("{")):
        data = json.loads(stripped)
        if not isinstance(data, dict):
            raise ValueError("JSON payload must be an object")
        return ("json", data)
    if ctype == "application/x-www-form-urlencoded" or ("=" in stripped and not stripped.startswith("{")):
        return ("form", parse_form_urlencoded(raw_text))
    # Fallback attempt JSON then form
    try:
        data = json.loads(stripped)
        if isinstance(data, dict):
            return ("json", data)
    except json.JSONDecodeError:
        pass
    return ("form", parse_form_urlencoded(raw_text))


class BridgeHandler(BaseHTTPRequestHandler):
    server_version = "VinamilkA48Bridge/1.0"

    def log_message(self, fmt: str, *args) -> None:
        # Handled via structured write_log
        return

    def _send_json(self, status_code: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_body(self) -> str:
        length = int(self.headers.get("Content-Length") or "0")
        if length < 0 or length > 1048576:
            raise ValueError("Request body exceeds 1 MB")
        if length <= 0:
            return ""
        return self.rfile.read(length).decode("utf-8", errors="replace")

    def do_GET(self) -> None:
        path = urllib.parse.urlsplit(self.path).path.rstrip("/") or "/"
        if path in ("/", "/health"):
            self._send_json(
                200,
                {
                    "status": "ok",
                    "service": "wp_odoo_bridge",
                    "odoo_url": ODOO_BASE_URL,
                    "odoo_db": ODOO_DB,
                    "odoo_login": ODOO_LOGIN,
                    "endpoints": ["/webhook/wp-lead", "/webhook/woo-order"],
                },
            )
            return
        self._send_json(404, {"status": "error", "message": f"Unknown path: {path}"})

    def do_POST(self) -> None:
        path = urllib.parse.urlsplit(self.path).path.rstrip("/")
        content_type = self.headers.get("Content-Type", "")
        try:
            raw_text = self._read_body()
            if path == "/webhook/wp-lead":
                self._handle_wp_lead(content_type, raw_text)
            elif path == "/webhook/woo-order":
                # One declared bridge replica: serialize lookup/create across
                # HTTP threads to prevent duplicate partners and order retries.
                with SYNC_LOCK:
                    self._handle_woo_order(content_type, raw_text)
            else:
                self._send_json(404, {"status": "error", "message": f"Unknown endpoint: {path}"})
        except ValueError as exc:
            write_log("bad_request", {"path": path, "error": str(exc)})
            self._send_json(400, {"status": "error", "message": str(exc)})
        except OdooRpcError as exc:
            write_log("odoo_rpc_error", {"path": path, "error": str(exc)})
            self._send_json(502, {"status": "error", "message": str(exc)})
        except Exception as exc:
            write_log("internal_error", {"path": path, "error_type": type(exc).__name__})
            self._send_json(500, {"status": "error", "message": "Internal bridge error"})

    def _handle_wp_lead(self, content_type: str, raw_text: str) -> None:
        fmt, data = parse_flexible_payload(content_type, raw_text)

        # Handle verification ping if a plugin sends webhook_id only
        if "webhook_id" in data and len(data) == 1:
            write_log("wp_lead_ping", {"webhook_id": data.get("webhook_id"), "format": fmt})
            self._send_json(200, {"status": "ok", "ping": True, "webhook_id": data.get("webhook_id")})
            return

        full_name = first_non_empty(
            data,
            ["ho_ten", "full_name", "contact_name", "name", "your-name", "fields[name][value]", "fields[ho_ten][value]"],
        )
        phone = first_non_empty(
            data,
            ["sdt", "so_dien_thoai", "phone", "tel", "your-phone", "fields[phone][value]", "fields[sdt][value]"],
        )
        email = first_non_empty(
            data,
            ["email", "email_from", "your-email", "fields[email][value]"],
        )
        need = first_non_empty(
            data,
            [
                "nhu_cau",
                "need",
                "message",
                "description",
                "subject",
                "note",
                "your-message",
                "fields[message][value]",
                "fields[nhu_cau][value]",
            ],
        )

        if not all([full_name, phone, email, need]):
            raise ValueError("Name, phone, email and description are required")
        email = normalized_email(email)

        lead_name = natural_lead_name(need, full_name)

        description = (
            "Tiếp nhận nhu cầu tư vấn từ Website WordPress\n"
            f"- Họ tên: {full_name or 'N/A'}\n"
            f"- Số điện thoại: {phone or 'N/A'}\n"
            f"- Email: {email or 'N/A'}\n"
            f"- Nhu cầu: {need or 'N/A'}"
        )

        client = OdooClient(ODOO_JSONRPC_URL, ODOO_DB, ODOO_LOGIN, ODOO_PASSWORD)
        uid = client.authenticate()
        sources = client.execute_kw(uid, "utm.source", "search_read",
            [[["name", "=", "Website WordPress"]]], {"fields": ["id"], "limit": 1})
        source_id = sources[0]["id"] if sources else client.execute_kw(
            uid, "utm.source", "create", [{"name": "Website WordPress"}])
        teams = client.execute_kw(uid, "crm.team", "search_read",
            [[["name", "=", "Team Bán hàng Online"], ["active", "=", True]]],
            {"fields": ["id"], "limit": 1})
        if not teams:
            raise ValueError("Team Bán hàng Online is not configured")
        lead_vals = {
            "name": lead_name,
            "type": "lead",
            "user_id": uid,
            "contact_name": full_name or False,
            "phone": phone or False,
            "email_from": email or False,
            "description": "<p>" + html.escape(description).replace("\n", "<br/>") + "</p>",
            "source_id": source_id,
            "team_id": teams[0]["id"],
        }
        lead_id = client.execute_kw(uid, "crm.lead", "create", [lead_vals])

        result = {
            "status": "ok",
            "action": "created_lead",
            "input_format": fmt,
            "lead_id": lead_id,
            "lead_name": lead_name,
            "uid": uid,
            "source_id": source_id,
            "team_id": teams[0]["id"],
        }
        write_log("wp_lead_created", result)
        self._send_json(200, result)

    def _handle_woo_order(self, content_type: str, raw_text: str) -> None:
        ctype = (content_type or "").split(";")[0].strip().lower()
        wc_event = (self.headers.get("X-WC-Webhook-Event") or "").strip().lower()
        wc_topic = (self.headers.get("X-WC-Webhook-Topic") or "").strip().lower()

        # 1. WooCommerce validation ping (application/x-www-form-urlencoded with webhook_id)
        if ctype == "application/x-www-form-urlencoded" or wc_event == "ping":
            form_data = parse_form_urlencoded(raw_text) if raw_text.strip() else {}
            if "webhook_id" in form_data or wc_event == "ping" or not raw_text.strip():
                ping_reply = {
                    "status": "ok",
                    "ping": True,
                    "webhook_id": form_data.get("webhook_id", ""),
                    "message": "WooCommerce webhook ping accepted",
                }
                write_log("woo_webhook_ping", ping_reply)
                self._send_json(200, ping_reply)
                return

        fmt, payload = parse_flexible_payload(content_type, raw_text)
        if fmt == "empty" or ("webhook_id" in payload and "line_items" not in payload):
            ping_reply = {
                "status": "ok",
                "ping": True,
                "webhook_id": payload.get("webhook_id", ""),
                "message": "WooCommerce webhook ping accepted",
            }
            write_log("woo_webhook_ping", ping_reply)
            self._send_json(200, ping_reply)
            return

        order_status = str(payload.get("status") or "").strip().lower()
        line_items = payload.get("line_items")
        if (
            order_status in ("checkout-draft", "wc-checkout-draft", "auto-draft")
            or not isinstance(line_items, list)
            or len(line_items) == 0
        ):
            ignored_reply = {
                "status": "ignored",
                "reason": "draft_or_empty",
                "woo_order_ref": str(payload.get("number") or payload.get("id") or ""),
                "woo_status": order_status,
            }
            write_log("woo_order_ignored", ignored_reply)
            self._send_json(200, ignored_reply)
            return

        order_ref = str(payload.get("number") or payload.get("id") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", order_ref):
            raise ValueError("A valid WooCommerce order number is required")
        billing = payload.get("billing") if isinstance(payload.get("billing"), dict) else {}
        shipping = payload.get("shipping") if isinstance(payload.get("shipping"), dict) else {}

        email = normalized_email(billing.get("email") or payload.get("email"))
        phone = str(billing.get("phone") or shipping.get("phone") or payload.get("phone") or "").strip()
        first_name = str(billing.get("first_name") or shipping.get("first_name") or "").strip()
        last_name = str(billing.get("last_name") or shipping.get("last_name") or "").strip()
        customer_name = (
            str(billing.get("full_name") or billing.get("name") or payload.get("customer_name") or "").strip()
            or f"{first_name} {last_name}".strip()
            or (email.split("@")[0] if email else "")
            or "Khách hàng WooCommerce"
        )
        street = str(billing.get("address_1") or shipping.get("address_1") or "").strip()
        city = str(billing.get("city") or shipping.get("city") or "").strip()

        client = OdooClient(ODOO_JSONRPC_URL, ODOO_DB, ODOO_LOGIN, ODOO_PASSWORD)
        uid = client.authenticate()

        # Idempotency guard: avoid creating duplicate sale.order for the same WooCommerce order_ref
        existing_orders = client.execute_kw(
            uid,
            "sale.order",
            "search_read",
            [["|", ["client_order_ref", "=", f"WC-{order_ref}"], ["origin", "=", f"[WOO-ORDER] WC-{order_ref}"]]],
            {"fields": ["id", "name", "state", "amount_total", "partner_id"], "limit": 1, "context": {"active_test": False}},
        )
        if existing_orders:
            ex = existing_orders[0]
            dup_reply = {
                "status": "ok",
                "action": "already_synced",
                "woo_order_ref": order_ref,
                "order_id": ex["id"],
                "order_name": ex.get("name"),
                "state": ex.get("state"),
                "amount_total": ex.get("amount_total"),
                "partner_id": ex["partner_id"][0] if isinstance(ex.get("partner_id"), list) else ex.get("partner_id"),
                "uid": uid,
            }
            write_log("woo_order_already_synced", dup_reply)
            self._send_json(200, dup_reply)
            return

        # Validate every SKU BEFORE creating a partner, avoiding orphan contacts
        # when the product mapping or quantities are invalid.
        prepared_items = []
        for item in line_items:
            if not isinstance(item, dict):
                raise ValueError("Invalid line item")
            sku = str(item.get("sku") or "").strip()
            products = client.execute_kw(uid, "product.product", "search_read",
                [[["default_code", "=", sku]]], {"fields": ["id", "name", "default_code", "list_price"], "limit": 2})
            if len(products) != 1:
                raise ValueError("SKU must match exactly one Odoo product: " + sku)
            quantity = float(item.get("quantity", 1))
            price = float(item.get("price") if item.get("price") not in [None, ""] else products[0]["list_price"])
            if not math.isfinite(quantity) or quantity <= 0 or not math.isfinite(price) or price < 0:
                raise ValueError("Invalid product quantity or price")
            prepared_items.append((products[0], quantity, price))

        # 2. Match normalized email, INCLUDING archived contacts. Never match a
        # different customer merely because a shared phone number happens to match.
        partner_id = None
        partner_created = False
        if email:
            found = client.execute_kw(
                uid,
                "res.partner",
                "search_read",
                [[["email", "=ilike", email]]],
                {"fields": ["id", "name", "email", "phone", "active"], "limit": 2, "context": {"active_test": False}},
            )
            if len(found) > 1:
                raise ValueError("Multiple existing partners share this email; resolve before syncing")
            if found:
                if not found[0]["active"]:
                    raise ValueError("Customer email belongs to an archived contact; restore it before syncing")
                partner_id = found[0]["id"]

        if not partner_id:
            partner_vals = {
                "name": customer_name,
                "email": email or False,
                "phone": phone or False,
                "street": street or False,
                "city": city or False,
                "customer_rank": 1,
                "comment": f"[WOO-ORDER] Tạo tự động từ đơn hàng WooCommerce #{order_ref}",
            }
            partner_id = client.execute_kw(uid, "res.partner", "create", [partner_vals])
            partner_created = True

        # 3. Map SKU -> product.product
        order_lines = []
        mapped_items = []
        for prod, qty, price_unit in prepared_items:
            sku = prod["default_code"]

            order_lines.append(
                [
                    0,
                    0,
                    {
                        "product_id": prod["id"],
                        "product_uom_qty": qty,
                        "price_unit": price_unit,
                    },
                ]
            )
            mapped_items.append(
                {
                    "sku": sku,
                    "product_id": prod["id"],
                    "product_name": prod["name"],
                    "qty": qty,
                    "price_unit": price_unit,
                }
            )

        # 4. Create sale.order in Draft/Quotation state with [WOO-ORDER] note
        customer_note = str(payload.get("customer_note") or "").strip()
        note_text = f"[WOO-ORDER] Đơn hàng đồng bộ từ WooCommerce #{order_ref}"
        if customer_note:
            note_text += f" | Ghi chú KH: {customer_note}"

        order_vals = {
            "partner_id": partner_id,
            "user_id": uid,
            "origin": f"[WOO-ORDER] WC-{order_ref}",
            "client_order_ref": f"WC-{order_ref}",
            "note": "<p>" + html.escape(note_text) + "</p>",
            "order_line": order_lines,
        }
        order_id = client.execute_kw(uid, "sale.order", "create", [order_vals])
        created_orders = client.execute_kw(
            uid,
            "sale.order",
            "read",
            [[order_id]],
            {"fields": ["id", "name", "state", "amount_total", "partner_id", "origin", "client_order_ref"]},
        )
        order_info = created_orders[0] if created_orders else {"id": order_id}

        result = {
            "status": "ok",
            "action": "created_sale_order",
            "topic": wc_topic or "order.created",
            "woo_order_ref": order_ref,
            "order_id": order_id,
            "order_name": order_info.get("name"),
            "state": order_info.get("state"),
            "amount_total": order_info.get("amount_total"),
            "partner_id": partner_id,
            "partner_created": partner_created,
            "mapped_items": mapped_items,
            "uid": uid,
        }
        write_log("woo_order_created", result)
        self._send_json(200, result)


def main() -> None:
    server = ThreadingHTTPServer((BRIDGE_HOST, BRIDGE_PORT), BridgeHandler)
    write_log(
        "bridge_started",
        {
            "listen": f"{BRIDGE_HOST}:{BRIDGE_PORT}",
            "odoo_url": ODOO_JSONRPC_URL,
            "odoo_db": ODOO_DB,
            "odoo_login": ODOO_LOGIN,
        },
    )
    server.serve_forever()


if __name__ == "__main__":
    main()

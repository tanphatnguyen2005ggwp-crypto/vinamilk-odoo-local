# Vinamilk Shop — Odoo 18 Community

## Cấu trúc
```text
addons/            Custom addon và plugin chấm điểm
config/            odoo.conf và mẫu cấu hình tích hợp
scripts/           control.py, project.py: runtime, backup/restore
telegram_bridge/   Callback Telegram
wp_bridge/         WordPress/WooCommerce bridge
vendor/            OCA dependencies
compose.yaml       Odoo, DB, bridge và Cloudflare Tunnel
compose.wp.yaml    WordPress/WooCommerce
deps.cmd, deps.sh  Chuẩn bị dependencies
```

## Chạy local
```bash
docker compose up -d
```

## Public HTTPS
Public nhanh, URL được in trong log:
```bash
docker compose --profile quick-public up -d cloudflared_quick
docker compose logs cloudflared_quick
```
URL cố định: điền `CLOUDFLARE_TUNNEL_TOKEN` trong `.env` và đặt origin của tunnel là `http://odoo:8069`.
```bash
docker compose --profile public up -d cloudflared
```

## Plugin chấm điểm
Thả thư mục module của giảng viên vào `./addons`, rồi chạy:
```bash
docker compose restart odoo
```
Trong Odoo, bật chế độ nhà phát triển, cập nhật danh sách ứng dụng và cài module.

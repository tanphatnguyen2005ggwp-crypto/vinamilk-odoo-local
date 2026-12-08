---

---

## Hướng dẫn cài đặt & cập nhật lên bản bàn giao mới nhất (cho thành viên nhóm)

> **Chuẩn bị trước khi làm (bắt buộc cho cả 2 trường hợp):**
> 1. Cài sẵn **Git**, **Python 3** và **Docker Desktop** (mở sẵn Docker Desktop trước khi chạy lệnh).
> 2. Tải tệp sao lưu **`vinamilk-final-ban-giao-20261208.zip`** (25,67 MB) từ Google Drive chung của nhóm (tệp không lưu trên GitHub vì chứa cấu hình SMTP và dung lượng lớn).

---

### Trường hợp 1: Chưa từng tải/pull code bao giờ (Cài mới từ đầu)

Mở **PowerShell / Terminal** tại ổ đĩa muốn lưu dự án (ví dụ `D:\`) và chạy lần lượt:

**Bước 1 — Tải mã nguồn mới nhất từ GitHub:**
```powershell
git clone [https://github.com/tanphatnguyen2005ggwp-crypto/vinamilk-odoo-local.git](https://github.com/tanphatnguyen2005ggwp-crypto/vinamilk-odoo-local.git)
cd vinamilk-odoo-local
```

**Bước 2 — Chuẩn bị môi trường & tệp sao lưu:**
1. Chạy `.\deps.cmd` để tải các addon phụ thuộc (như OCA Helpdesk).
2. Sao chép tệp `.env.example` thành `.env` và điền mật khẩu hợp lệ (nếu muốn mở Odoo ở cổng `18070` thay vì `8069`, chỉnh lại cổng trong `.env`).
3. Tạo thư mục `backups` (nếu chưa có) và chép tệp `vinamilk-final-ban-giao-20261208.zip` vào `backups\vinamilk-final-ban-giao-20261208.zip`.

**Bước 3 — Khởi động PostgreSQL, nạp bản bàn giao & mở Odoo:**
Chạy lần lượt 3 lệnh sau (dùng tên project `vinamilk-odoo-lab-team` theo chốt an toàn của `control.py` để nạp đủ HR, 11 lý do Lost, SMTP, layout chứng từ, Webhook A4.7 và 2 module tùy chỉnh):
```powershell
docker compose -p vinamilk-odoo-lab-team up -d db
docker compose -p vinamilk-odoo-lab-team run --rm --no-deps -v "${PWD}/backups:/archive" -e VINAMILK_COMPOSE_PROJECT=vinamilk-odoo-lab-team -e VINAMILK_SNAPSHOT=vinamilk-final-ban-giao-20261208.zip --entrypoint python3 odoo /opt/vinamilk/scripts/control.py restore
docker compose -p vinamilk-odoo-lab-team up -d odoo
```

**Bước 4 — Đăng nhập kiểm tra:**
Mở trình duyệt tại `http://127.0.0.1:8069` (hoặc cổng bạn cấu hình trong `.env`), chọn DB `vinamilk_crm` và đăng nhập bằng tài khoản MSSV của bạn.

---

### Trường hợp 2: Đã từng pull code cũ (có hoặc không có chỉnh sửa trên máy)

Mở **PowerShell / Terminal** ngay bên trong thư mục `vinamilk-odoo-local` đang có sẵn:

**Bước 1 — Cất gọn các chỉnh sửa cũ để tránh xung đột Git:**
```powershell
git add -A
git stash push -m "luu-tam-ban-cu"
```
*(Nếu không cần giữ lại bất kỳ chỉnh sửa cũ nào trên máy và muốn ép giống hệt GitHub 100%, bỏ qua 2 lệnh trên và chạy: `git fetch origin` rồi `git reset --hard origin/main`.)*

**Bước 2 — Kéo code mới nhất và cập nhật phụ thuộc:**
```powershell
git checkout main
git pull origin main
.\deps.cmd
```
*(Đảm bảo trong thư mục dự án đã có tệp `.env` hợp lệ và đã chép `vinamilk-final-ban-giao-20261208.zip` vào thư mục `backups/`.)*

**Bước 3 — Nạp lại bản bàn giao mới nhất (khuyến nghị dừng stack cũ nếu đang chiếm cùng cổng):**
```powershell
docker compose -p vinamilk-odoo-lab-team up -d db
docker compose -p vinamilk-odoo-lab-team run --rm --no-deps -v "${PWD}/backups:/archive" -e VINAMILK_COMPOSE_PROJECT=vinamilk-odoo-lab-team -e VINAMILK_SNAPSHOT=vinamilk-final-ban-giao-20261208.zip --entrypoint python3 odoo /opt/vinamilk/scripts/control.py restore
docker compose -p vinamilk-odoo-lab-team up -d --force-recreate odoo
```

**Bước 4 — Kiểm tra sau khi cập nhật:**
Truy cập `http://127.0.0.1:8069` (hoặc cổng cấu hình trong `.env`), nhấn `Ctrl + F5` để tải sạch bộ nhớ đệm và kiểm tra có đủ **Báo cáo quản trị CRM**, **Helpdesk → Phục hồi dịch vụ**, **Giá trị khách hàng → Chăm sóc mua lại** cùng doanh thu gốc `58.765.000 VND`.

---

### Lưu ý vận hành & Tùy chọn A4.8 (WordPress / WooCommerce)
* **Chế độ an toàn (`--neutralize`):** Lệnh `control.py restore` mặc định bật `--neutralize` của Odoo để khóa gửi mail và bắn webhook thật khi thử nghiệm; chỉ bật lại trong *Settings / Technical* nếu cần test gửi thật.
* **Tắt/mở Docker an toàn:** Khi nghỉ chỉ bấm **Stop (hình vuông)** trên Docker Desktop, **không bấm Thùng rác** và **không chạy `docker system prune` / `docker volume prune`** để tránh mất dữ liệu hoặc ảnh hưởng dự án Docker khác.
* **Bật thêm WordPress & WooCommerce cho A4.8 (nếu cần demo lại):** Đảm bảo Odoo đang mở ở cổng `18070`, sau đó chạy `docker compose -p vinamilk-wp-a48 -f compose.wp.yaml up -d` (Form: `http://127.0.0.1:18080/dang-ky-tu-van-vinamilk/`, Shop: `http://127.0.0.1:18080/shop/`). Sau khi test xong, chạy `powershell -ExecutionPolicy Bypass -File .\scripts\cleanup_a48_demo.ps1` để giữ nguyên mốc dữ liệu 6 tháng.
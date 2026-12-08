---

## Hướng dẫn cài đặt & cập nhật lên phiên bản mới nhất cho thành viên nhóm

> **Chuẩn bị trước khi làm (áp dụng cho cả 2 trường hợp):**
> 1. Cài sẵn **Git**, **Python 3** và **Docker Desktop** (mở Docker Desktop chạy sẵn trước khi gõ lệnh).
> 2. Tải tệp sao lưu cơ sở dữ liệu mới nhất **`vinamilk-final-ban-giao-20261208.zip`** (25,67 MB) từ thư mục Google Drive chung của nhóm (tệp này không lưu trên GitHub vì chứa cấu hình SMTP và dung lượng lớn).
> 3. Tạo thư mục `backups` bên trong thư mục dự án `vinamilk-odoo-local` (nếu chưa có) và chép tệp `vinamilk-final-ban-giao-20261208.zip` vào đó.

---

### Trường hợp 1: Người CHƯA TỪNG tải/pull code bao giờ (Cài mới từ đầu)

Mở **PowerShell** hoặc **Terminal** tại ổ đĩa muốn lưu dự án (ví dụ `D:\`), chạy lần lượt từng bước:

**Bước 1 — Tải toàn bộ mã nguồn mới nhất từ GitHub:**
```powershell
git clone [https://github.com/tanphatnguyen2005ggwp-crypto/vinamilk-odoo-local.git](https://github.com/tanphatnguyen2005ggwp-crypto/vinamilk-odoo-local.git)
cd vinamilk-odoo-local
```

**Bước 2 — Chép tệp backup vào đúng vị trí:**
Tạo thư mục `backups` trong `vinamilk-odoo-local` và dán tệp `vinamilk-final-ban-giao-20261208.zip` vào bên trong (`vinamilk-odoo-local\backups\vinamilk-final-ban-giao-20261208.zip`).

**Bước 3 — Khởi chạy hệ thống Odoo 18 bằng Docker:**
```powershell
docker compose up -d
```
*(Đợi khoảng 15–30 giây để PostgreSQL và Odoo khởi động hoàn tất.)*

**Bước 4 — Khôi phục cơ sở dữ liệu & cấu hình bàn giao chuẩn 100%:**
Chạy đúng lệnh `control.py restore` đã ghi bên dưới (sẽ nạp trọn bộ dữ liệu 6 tháng, 2 module tùy chỉnh `vinamilk_crm_helpdesk` & `vinamilk_crm_reporting`, phòng ban HR, 11 nguyên nhân thất bại, SMTP Gmail, layout chứng từ và quy tắc Webhook A4.7):
```powershell
# DÁN ĐÚNG LỆNH control.py restore TỪ 14 DÒNG ANTIGRAVITY VỪA TẠO VÀO ĐÂY
```

**Bước 5 — Kiểm tra truy cập:**
Mở trình duyệt tại `http://127.0.0.1:18070` (DB: `vinamilk_crm`) và đăng nhập bằng tài khoản MSSV của bạn.

---

### Trường hợp 2: Người ĐÃ TỪNG pull code cũ (có hoặc không có chỉnh sửa cục bộ)

Mở **Terminal / PowerShell** ngay bên trong thư mục `vinamilk-odoo-local` đang có sẵn trên máy:

**Bước 1 — Cất gọn các chỉnh sửa cũ để tránh lỗi xung đột Git:**
*Nếu bạn muốn lưu giữ tạm những gì mình từng sửa cục bộ trước khi cập nhật:*
```powershell
git add -A
git stash push -m "luu-tam-ban-cu"
```
*(Nếu bạn không cần giữ lại bất kỳ chỉnh sửa cũ nào trên máy và muốn ép code giống hệt GitHub 100%, bỏ qua 2 lệnh trên và chạy: `git fetch origin` rồi `git reset --hard origin/main`.)*

**Bước 2 — Kéo phiên bản code mới nhất từ GitHub:**
```powershell
git checkout main
git pull origin main
```

**Bước 3 — Cập nhật lại container Docker để nhận cấu hình & module báo cáo mới:**
```powershell
docker compose up -d --force-recreate
```
*(Lệnh này chỉ cập nhật riêng stack `vinamilk-odoo-local`, không ảnh hưởng các dự án Docker khác trên máy.)*

**Bước 4 — Khôi phục cơ sở dữ liệu bàn giao mới nhất:**
Chép tệp `vinamilk-final-ban-giao-20261208.zip` tải từ Google Drive vào thư mục `backups/`, sau đó chạy đúng lệnh khôi phục:
```powershell
# DÁN ĐÚNG LỆNH control.py restore TỪ 14 DÒNG ANTIGRAVITY VỪA TẠO VÀO ĐÂY
```

**Bước 5 — Mở lại hệ thống và kiểm tra nhanh:**
Truy cập `http://127.0.0.1:18070`, bấm `Ctrl + F5` để tải sạch bộ nhớ đệm trình duyệt và kiểm tra có đủ ứng dụng **Báo cáo quản trị CRM**, **Helpdesk → Phục hồi dịch vụ**, **Giá trị khách hàng → Chăm sóc mua lại** cùng doanh thu gốc `58.765.000 VND`.

---

### (Tùy chọn) Bật thêm môi trường WordPress & WooCommerce cho A4.8

Chỉ chạy khi cần demo hoặc chụp ảnh tích hợp Lead Form & đơn hàng WooCommerce (stack tách riêng hoàn toàn khỏi Odoo):
```powershell
docker compose -p vinamilk-wp-a48 -f compose.wp.yaml up -d
```
* **Trang Form tư vấn:** `http://127.0.0.1:18080/dang-ky-tu-van-vinamilk/`
* **Cửa hàng WooCommerce:** `http://127.0.0.1:18080/shop/`
* **Quản trị WordPress:** `http://127.0.0.1:18080/wp-admin/` (lấy mật khẩu từ tệp hướng dẫn nhóm)
* **Bắt buộc dọn dữ liệu thử sau khi test A4.8** để giữ nguyên mốc đối soát 6 tháng:
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\cleanup_a48_demo.ps1
```

### Lưu ý khi tắt máy / dùng xong
* Không bấm biểu tượng **Thùng rác (Delete)** trên Docker Desktop để tránh mất dữ liệu đã khôi phục; chỉ cần bấm **Stop (hình vuông)** khi nghỉ và bấm **Play** để bật lại lần sau.
* Không chạy các lệnh dọn rác toàn cục như `docker system prune` hay `docker volume prune` nếu máy đang cài thêm các dự án Docker khác.

## Khôi phục bản bàn giao đồng bộ 100% (A4.2.1 + A4.7)

Để dựng nhanh hệ thống giống hệt máy chính (đủ HR, 11 lý do Lost, SMTP, layout chứng từ, Webhook A4.7 và 2 module tùy chỉnh) từ gói `vinamilk-final-ban-giao-20261208.zip` (nhận riêng qua kênh nội bộ, đặt vào thư mục `backups/`):

1. **Chuẩn bị mã nguồn & môi trường**: Chạy `deps.cmd`, sao chép `.env.example` thành `.env` (điền mật khẩu hợp lệ) và đặt file zip vào `./backups/vinamilk-final-ban-giao-20261208.zip`.
2. **Khởi động PostgreSQL & nạp backup qua `control.py`** (chạy trong project `vinamilk-odoo-lab-*` theo chốt an toàn của `control.py`):
   ```powershell
   docker compose -p vinamilk-odoo-lab-team up -d db
   docker compose -p vinamilk-odoo-lab-team run --rm --no-deps -v "${PWD}/backups:/archive" -e VINAMILK_COMPOSE_PROJECT=vinamilk-odoo-lab-team -e VINAMILK_SNAPSHOT=vinamilk-final-ban-giao-20261208.zip --entrypoint python3 odoo /opt/vinamilk/scripts/control.py restore
   ```
   *(Lưu ý: `control.py restore` bật cờ `--neutralize` của Odoo để khóa gửi mail/webhook thật khi thử nghiệm; bật lại trong Settings / Technical nếu cần bắn thật).*
3. **Mở hệ thống Web**: Chạy `docker compose -p vinamilk-odoo-lab-team up -d odoo` và đăng nhập tại `http://127.0.0.1:8069`.

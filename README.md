# Odoo Vinamilk Shop

Cần **Git**, **VS Code** và **Docker Desktop** đang chạy Linux containers với tùy chọn **Use containerd for pulling and storing images**. Lần cài đầu cần Internet để Docker và Git lấy các thành phần của Odoo.

## 1. Mở repo trong VS Code

Thay `TEN_GITHUB` bằng tài khoản GitHub của Phát rồi clone repo.

```powershell
git clone https://github.com/TEN_GITHUB/vinamilk-odoo-local.git
```

Trong VS Code, chọn **File → Open Folder** và mở thư mục `vinamilk-odoo-local`. Chọn **Terminal → New Terminal** và dùng PowerShell. Nếu đã clone repo, chạy `git pull --ff-only` trong terminal đó.

## 2. Cài lần đầu

Tạo cấu hình local và mở trong VS Code.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
code .env
```

Giữ các giá trị có sẵn và điền các dòng sau.

| Biến trong .env | Giá trị |
| --- | --- |
| `POSTGRES_PASSWORD`, `ODOO_MASTER_PASSWORD` | Hai mật khẩu tự đặt khác nhau, mỗi mật khẩu ít nhất 16 ký tự chữ và số |
| `TEAM_ADMIN_PASSWORD` | Mật khẩu ban đầu của bốn tài khoản MSSV, nhận từ Phát |
| `STAFF_PASSWORD` | Mật khẩu chung ban đầu của năm tài khoản nhân viên, ít nhất 8 ký tự và khác các mật khẩu trên |

Lưu `.env` rồi chạy một lệnh.

```powershell
.\setup.cmd
```

Lệnh tự nạp gói dữ liệu đi kèm repo, nhập vào Odoo và mở dịch vụ. Mở [Odoo local](http://127.0.0.1:18070/web/login). Nếu cổng 18070 bận, đổi `ODOO_PORT` trong `.env` sang một cổng trống và mở đúng cổng mới.

Odoo có sẵn logo Vinamilk, **18 sản phẩm kèm ảnh, 40 khách hàng, 25 lead, 72 đơn, 14 ticket và 36 ghi chú CSKH**. Mỗi máy có database demo riêng, lưu trong volume Docker.

## 3. Đăng nhập và làm demo

| Tài khoản | Người dùng hoặc vai trò |
| --- | --- |
| `24521307@gm.uit.edu.vn` | Phát |
| `24521215@gm.uit.edu.vn` | Ngọc Nguyên |
| `24521156@gm.uit.edu.vn` | Ngọc |
| `24521180@gm.uit.edu.vn` | Thanh Nguyên |
| `phat.sales`, `ngoc.sales` | Nhân viên Sales |
| `nguyen.cskh`, `thanhnguyen.cskh` | Nhân viên CSKH và Helpdesk |
| `ketoan.invoicing` | Nhân viên kế toán |

Bốn tài khoản MSSV dùng `TEAM_ADMIN_PASSWORD`. Năm tài khoản nhân viên dùng `STAFF_PASSWORD`. Xem [hướng dẫn các quy trình demo](docs/HUONG_DAN_QUY_TRINH_CRM.md).

Ứng dụng **Giá trị khách hàng** có hoạt động chi phí ABC, kỳ phân tích đóng góp, CLV theo giả định và chăm sóc chu kỳ mua lại. Xem [hướng dẫn chi phí và CLV](docs/HUONG_DAN_CHI_PHI_CLV.md). Ngoài ra, hệ thống có **Phục hồi dịch vụ SLA, cảnh báo chất lượng lô** (module `vinamilk_crm_helpdesk` – A4.9.1 & A4.10) và ứng dụng **Báo cáo quản trị CRM** 4 màn hình (module `vinamilk_crm_reporting` – A4.9.2); xem chi tiết tại [hướng dẫn phục hồi, mua lại và báo cáo quản trị](docs/HUONG_DAN_PHUC_HOI_MUA_LAI_BAO_CAO.md). Lần cài mới tự tạo 36 khoản chi phí lịch sử, chính sách SLA mẫu, kỳ chu kỳ mua lại và kỳ báo cáo quản trị 06–11/2026. Giá vốn nguồn được ghi nhãn ước tính, còn kỳ hạn và các tỷ lệ dự báo là đầu vào có thể điều chỉnh.

Nếu máy đã cài bản cũ, sao lưu database và filestore trước khi cập nhật. Sau khi lấy code mới, chạy các lệnh trong PowerShell tại repo.

```powershell
.\deps.cmd
docker compose stop odoo
docker compose run --rm -T --no-deps odoo upgrade
docker compose up -d --wait
```

## Mở lại Odoo sau khi cài

```powershell
docker compose up -d --wait
```

Gói dữ liệu ở `docker/seed/vinamilk-odoo-data-ec213-v1.tar` đã nằm đúng chỗ khi clone hoặc pull.

## API nhóm A4.7 trên máy trình bày

Máy trình bày của Phát đã có tài khoản `api.crm` và cấu hình local để chạy ví dụ tiếp nhận lead bằng API Odoo 18. Xem [hướng dẫn API nhóm A4.7](docs/HUONG_DAN_API_NHOM_A47.md).

```powershell
.\scripts\demo_group_api.ps1
```

Để xuất environment local dùng với collection Postman trong thư mục `api`:

```powershell
.\scripts\demo_group_api.ps1 -ExportPostman
```

Cấu hình xác thực và environment local nằm trong `output`, được Git bỏ qua. Bộ API nhóm được chuẩn bị riêng cho máy trình bày; các thành viên làm quy trình cá nhân trên bản đang dùng của họ.

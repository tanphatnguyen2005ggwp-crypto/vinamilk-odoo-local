# Hướng dẫn vận hành & Minh chứng Tiêu chí A4.8 — Tích hợp WordPress Lead Form & WooCommerce với Odoo 18

## 1. Thông tin truy cập & Tài khoản cục bộ

Toàn bộ stack WordPress + MariaDB + Bridge chạy độc lập trong project Docker **`vinamilk-wp-a48`** (`compose.wp.yaml`), tách biệt hoàn toàn khỏi stack Odoo **`vinamilk-odoo-local`** (`compose.yaml`).

| Thành phần | Đường dẫn truy cập (Localhost) | Tài khoản / Cấu hình |
| --- | --- | --- |
| **Trang chủ WordPress** | `http://127.0.0.1:18080/` | Tên site: **Vinamilk Shop Demo** |
| **WordPress Admin (WP Admin)** | `http://127.0.0.1:18080/wp-admin/` | User: `wp.admin` / Pass: `VinamilkA48@2026` *(lưu tại `output/wp-local.env`)* |
| **Trang Form tư vấn (CF7 #14)** | `http://127.0.0.1:18080/dang-ky-tu-van-vinamilk/` | Contact Form 7 → tự động bắn sang `/webhook/wp-lead` |
| **Cửa hàng WooCommerce** | `http://127.0.0.1:18080/shop/` | Tiền tệ `VND`, thanh toán **COD**, 3 sản phẩm `SP001`–`SP003` |
| **Cầu nối Python (`wp_odoo_bridge`)** | `http://127.0.0.1:18081/health` | DNS nội bộ Docker: `http://wp_odoo_bridge:18081` |
| **Odoo 18 CRM & Bán hàng** | `http://127.0.0.1:18070/web/login` | DB: `vinamilk_crm` · API user: `api.crm` (`uid=17`) · Admin UI: `24521307@gm.uit.edu.vn` |

### Danh mục sản phẩm đồng bộ SKU giữa WooCommerce và Odoo 18

| Mã SKU (`default_code`) | Tên sản phẩm trên WooCommerce & Odoo 18 | Đơn giá (VND) |
| --- | --- | ---: |
| `SP001` | Sữa tươi tiệt trùng Vinamilk 100% Có đường (Thùng 48x180ml) | 365.000 |
| `SP002` | Sữa tươi tiệt trùng Vinamilk 100% Không đường (Thùng 48x180ml) | 365.000 |
| `SP003` | Sữa tươi tiệt trùng Vinamilk 100% Ít đường (Lốc 4x180ml) | 32.000 |

---

## 2. Kiến trúc kết nối WordPress / WooCommerce → Bridge → Odoo 18 JSON-RPC

### 2.1. Sơ đồ luồng tích hợp

```mermaid
flowchart LR
    subgraph WP["Stack Docker: vinamilk-wp-a48"]
        CF7["WordPress + Contact Form 7<br/>(Cổng 18080 · /dang-ky-tu-van-vinamilk/)"]
        WOO["WooCommerce Storefront<br/>(Cổng 18080 · /shop/ · COD)"]
        DBWP[("MariaDB 11.4<br/>wp_db")]
        BR["wp_odoo_bridge (Python 3.12)<br/>(Cổng 18081)"]
        CF7 -->|"Hook wpcf7_mail_sent<br/>POST /webhook/wp-lead"| BR
        WOO -->|"WC Webhook #1 (order.created)<br/>POST /webhook/woo-order"| BR
        CF7 --- DBWP
        WOO --- DBWP
    end

    subgraph ODOO["Stack Docker: vinamilk-odoo-local"]
        OD["Odoo 18 Community<br/>(Cổng 18070 · /jsonrpc)"]
        PG[("PostgreSQL 16<br/>vinamilk_crm")]
        OD --- PG
    end

    BR -->|"JSON-RPC (api.crm, uid=17)<br/>host.docker.internal:18070"| OD
```

### 2.2. Vai trò từng thành phần kỹ thuật

1. **MU-Plugin `wp-content/mu-plugins/vinamilk-odoo-webhook.php`**:
   - Mở khóa bộ lọc bảo mật URL nội bộ của WordPress (`http_request_host_is_external`, `http_allowed_safe_ports`, `http_request_reject_unsafe_urls`) cho host `wp_odoo_bridge` cổng `18081`.
   - Bắt sự kiện `wpcf7_mail_sent` ngay khi khách gửi biểu mẫu Contact Form 7 và gửi `HTTP POST` JSON tới `http://wp_odoo_bridge:18081/webhook/wp-lead`.
   - Đảm bảo WooCommerce Webhook `order.created` được giao đồng bộ ở cuối chu kỳ request (`shutdown`, sau khi `WC_Order::save_items()` đã ghi đủ `line_items` và mã SKU vào cơ sở dữ liệu) mà không phải chờ tiến trình nền WP-Cron.
2. **Dịch vụ cầu nối `wp_bridge/wp_odoo_bridge.py` (cổng `18081`)**:
   - `POST /webhook/wp-lead`: Chấp nhận cả `application/json` lẫn `application/x-www-form-urlencoded`, chuẩn hóa thông tin liên hệ và gọi `crm.lead.create` qua JSON-RPC với tiền tố **`[WP-LEAD]`** và `user_id = 17` (`api.crm`).
   - `POST /webhook/woo-order`: Tự động phản hồi `HTTP 200 OK` cho gói ping kiểm tra của WooCommerce (`application/x-www-form-urlencoded` chứa `webhook_id`); khi nhận sự kiện `order.created`, tự động tra cứu hoặc tạo mới `res.partner` theo Email/SĐT, đối chiếu `sku` (`SP001`–`SP003`) sang `product.product.default_code`, rồi tạo báo giá `sale.order` ở trạng thái **`draft`** gắn nhãn **`[WOO-ORDER]`**.
3. **Phân quyền tối thiểu (`Least Privilege`) cho tài khoản `api.crm`**:
   - Chỉ cấp nhóm `Vinamilk API · Tiếp nhận lead của chính mình` + `Sales / User: Own Documents Only` (`sales_team.group_sale_salesman`). Tài khoản `api.crm` chỉ thấy lead/đơn hàng do chính mình tạo, không có quyền xóa (`unlink = False`) và bị từ chối truy cập cấu hình hệ thống (`ir.config_parameter`) cũng như báo cáo phân tích giá trị (`vinamilk.value.analysis`).

### 2.3. Kiểm tra (hoặc cấu hình lại) WooCommerce Webhook trên WP Admin

Hệ thống đã **tạo sẵn và kích hoạt `Webhook #1`**. Nếu muốn kiểm tra trực quan hoặc tự dán lại trên giao diện:

1. Đăng nhập `http://127.0.0.1:18080/wp-admin/` (`wp.admin` / `VinamilkA48@2026`).
2. Mở **WooCommerce → Cài đặt (Settings) → Nâng cao (Advanced) → Webhooks**.
3. Mở **`A4.8 - Đồng bộ Đơn hàng WooCommerce sang Odoo 18`** (hoặc bấm **Thêm webhook**):
   - **Trạng thái (Status)**: `Hoạt động (Active)`
   - **Chủ đề (Topic)**: `Đơn hàng đã tạo (Order created)`
   - **URL nhận (Delivery URL)**: `http://wp_odoo_bridge:18081/webhook/woo-order`
   - **Phiên bản API**: `WP REST API Integration v3`
4. Bấm **Lưu webhook (Save webhook)** — Bridge tự động phản hồi `HTTP 200 OK` cho gói ping xác thực.

---

## 3. Hướng dẫn tự chạy Demo End-to-End & Chụp ảnh màn hình báo cáo

### 3.1. Khởi động stack (nếu máy vừa khởi động lại)

Mở PowerShell tại thư mục `d:\Vinamilk_Odoo\vinamilk-odoo-local`:

```powershell
docker compose up -d
docker compose -p vinamilk-wp-a48 -f compose.wp.yaml up -d
```

### 3.2. Kịch bản 1 — Khách gửi Form tư vấn trên WordPress → Tạo Lead CRM trên Odoo

1. Mở trình duyệt vào `http://127.0.0.1:18080/dang-ky-tu-van-vinamilk/`.
2. Nhập thông tin mẫu:
   - **Họ và tên**: `Nguyễn Minh Khôi`
   - **Số điện thoại**: `0909234567`
   - **Email liên hệ**: `minhkhoi.demo@example.invalid`
   - **Nhu cầu tư vấn**: `Tư vấn thùng sữa tươi Vinamilk 100% Có đường giao định kỳ hàng tháng`
3. Bấm **Gửi yêu cầu tư vấn** → Màn hình hiện thông báo xanh: *"Cảm ơn bạn! Yêu cầu tư vấn Vinamilk đã được ghi nhận và chuyển sang hệ thống CRM Odoo 18."*
4. Sang Odoo tại `http://127.0.0.1:18070/web/login` (đăng nhập tài khoản quản trị `24521307@gm.uit.edu.vn`), mở **CRM → Lead**, **gỡ bộ lọc "Lead của tôi"** trên thanh tìm kiếm → Mở bản ghi có tiêu đề **`[WP-LEAD] Tư vấn thùng sữa tươi... - Nguyễn Minh Khôi`**.

### 3.3. Kịch bản 2 — Khách đặt đơn hàng COD trên WooCommerce → Tạo Khách hàng & Báo giá trên Odoo

1. Mở cửa hàng `http://127.0.0.1:18080/shop/`.
2. Chọn **Thêm vào giỏ hàng** cho `Sữa tươi tiệt trùng Vinamilk 100% Có đường (Thùng 48x180ml)` (`SP001`) và `Sữa tươi tiệt trùng Vinamilk 100% Ít đường (Lốc 4x180ml)` (`SP003`).
3. Chuyển tới trang **Thanh toán (`http://127.0.0.1:18080/checkout/`)**, điền họ tên, địa chỉ, SĐT, email (ví dụ `khachwoo.demo@example.invalid`), chọn phương thức **Trả tiền mặt khi nhận hàng (COD)** và bấm **Đặt hàng (Place Order)**.
4. Sang Odoo mở **Bán hàng (Sales) → Đơn hàng → Báo giá**, **gỡ bộ lọc "Báo giá của tôi"** → Mở báo giá mới nhất ở trạng thái **Báo giá (`Draft`)**:
   - Trường **Tài liệu gốc (`Origin`)** / **Tham chiếu khách hàng** / **Ghi chú** gắn nhãn **`[WOO-ORDER]`**.
   - Chi tiết đơn hàng khớp đúng mã sản phẩm **`[SP001]`**, **`[SP003]`**, số lượng và đơn giá từ WooCommerce.
   - Thông tin khách hàng (`res.partner`) đã được tự động tạo/gắn theo Email/SĐT đặt hàng.

### 3.4. Danh sách 6 ảnh màn hình cần chụp cho báo cáo nhóm

1. **Ảnh 1**: Giao diện trang **Đăng ký tư vấn Vinamilk** (`http://127.0.0.1:18080/dang-ky-tu-van-vinamilk/`) sau khi bấm gửi hiện thông báo thành công.
2. **Ảnh 2**: Giao diện Odoo 18 **CRM → Lead** hiển thị bản ghi mới mang tiền tố **`[WP-LEAD]`**, người phụ trách `api.crm` và đầy đủ Họ tên, SĐT, Email, Nhu cầu.
3. **Ảnh 3**: Giao diện **WP Admin → WooCommerce → Webhooks** hiển thị Webhook `Order created` trỏ về `http://wp_odoo_bridge:18081/webhook/woo-order` ở trạng thái **Active** kèm danh sách 3 sản phẩm có mã SKU `SP001`, `SP002`, `SP003`.
4. **Ảnh 4**: Màn hình **Xác nhận đặt hàng thành công (Order received — COD)** trên cửa hàng WooCommerce (`http://127.0.0.1:18080/checkout/order-received/...`).
5. **Ảnh 5**: Giao diện Odoo 18 **Bán hàng → Báo giá** mở chi tiết đơn nháp **`[WOO-ORDER]`** hiển thị khách hàng mới, các dòng sản phẩm `SP001` / `SP003` và tổng tiền khớp 100% với WooCommerce.
6. **Ảnh 6**: Cửa sổ Terminal chạy log `logs/a48_bridge.log` và lệnh dọn dẹp đối soát cơ sở dữ liệu nguyên vẹn `40 KH | 25 Lead gốc | 72 Đơn hàng | 58.765.000 VND`.

---

## 4. Lệnh 1 dòng xóa sạch dữ liệu Demo sau khi chụp ảnh (Bảo toàn số liệu 6 tháng)

Ngay sau khi chụp ảnh minh chứng xong, mở PowerShell tại thư mục `d:\Vinamilk_Odoo\vinamilk-odoo-local` và chạy **đúng 1 lệnh**:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\cleanup_a48_demo.ps1
```

Script tự động xóa sạch toàn bộ `sale.order` gắn `[WOO-ORDER]`, `crm.lead` gắn `[WP-LEAD]` và `res.partner` mới sinh từ `[WOO-ORDER]`, sau đó kiểm tra đối soát tự động:

```text
DOI SOAT DB vinamilk_crm: 40 KH | 25 Lead goc | 72 Don hang | Doanh thu: 58,765,000 VND
OK: Du lieu 6 thang nguyen ven 100%.
```

*(Ngoài ra, có thể chạy kiểm thử tự động toàn trình không cần thao tác tay bằng lệnh: `powershell -ExecutionPolicy Bypass -File .\scripts\test_a48_bridge.ps1`.)*

---

## 5. Đoạn nội dung chuẩn để copy trực tiếp vào `Report - Nhóm XX.docx`

> ### Tiêu chí A4.8 — Tích hợp Website WordPress (Lead Form & WooCommerce) với Hệ thống CRM Odoo 18
>
> **1. Mục tiêu và kiến trúc tích hợp**
> Nhằm tự động hóa quy trình thu thập khách hàng tiềm năng (Lead Capture) và tiếp nhận đơn đặt hàng trực tuyến (E-Commerce Order Sync) mà không phải nhập liệu thủ công hai lần, nhóm triển khai kiến trúc tích hợp 3 tầng hoàn toàn cục bộ trên Docker giữa **WordPress / WooCommerce** (`vinamilk-wp-a48`, cổng `18080`), **Dịch vụ cầu nối trung gian `wp_odoo_bridge`** (Python 3.12, cổng `18081`) và **Odoo 18 Community** (`vinamilk_crm`, cổng `18070`). Kiến trúc sử dụng giao thức chuẩn **HTTP Webhook (Event-driven Push)** ở phía WordPress/WooCommerce kết hợp với **External API JSON-RPC (`POST /jsonrpc`)** ở phía Odoo 18, không can thiệp sửa mã nguồn lõi của Odoo hay cài thêm module bên thứ ba không chính thống.
>
> **2. Cơ chế đồng bộ hai luồng nghiệp vụ**
> - **Luồng 1 — Tiếp nhận nhu cầu tư vấn (Contact Form 7 → Odoo `crm.lead`)**: Khách hàng điền Họ tên, Số điện thoại, Email và Nhu cầu tư vấn tại trang *Đăng ký tư vấn Vinamilk*. Ngay khi biểu mẫu được gửi thành công, MU-Plugin `vinamilk-odoo-webhook.php` bắt sự kiện `wpcf7_mail_sent` và gửi `HTTP POST` JSON sang endpoint `http://wp_odoo_bridge:18081/webhook/wp-lead`. Dịch vụ cầu nối xác thực vào Odoo 18 qua tài khoản tích hợp `api.crm` (`uid = 17`) và gọi `crm.lead.create` tạo bản ghi Lead gắn tiền tố nhận diện `[WP-LEAD]` để bộ phận tư vấn tiếp nhận xử lý trên pipeline CRM.
> - **Luồng 2 — Đồng bộ đơn hàng trực tuyến (WooCommerce COD → Odoo `res.partner` & `sale.order`)**: Cửa hàng WooCommerce được cấu hình tiền tệ `VND`, phương thức thanh toán *Trả tiền mặt khi nhận hàng (COD)* và danh mục sản phẩm sữa Vinamilk đồng bộ mã tham chiếu nội bộ (`default_code`: `SP001`, `SP002`, `SP003`) với Odoo 18. Khi phát sinh đơn hàng mới, WooCommerce kích hoạt Webhook `order.created` gửi toàn bộ thông tin thanh toán và chi tiết giỏ hàng sang `http://wp_odoo_bridge:18081/webhook/woo-order`. Dịch vụ cầu nối tự động tra cứu `res.partner` theo Email hoặc Số điện thoại (tái sử dụng nếu khách đã tồn tại hoặc tạo mới nếu là khách lần đầu), ánh xạ mã SKU từng dòng hàng sang `product.product` trên Odoo và khởi tạo đơn hàng `sale.order` ở trạng thái *Báo giá nháp (`Draft`)* kèm nhãn truy vết `[WOO-ORDER]` để nhân viên kinh doanh kiểm duyệt trước khi xác nhận doanh thu.
>
> **3. An toàn phân quyền và bảo toàn dữ liệu đối soát**
> Tài khoản tích hợp `api.crm` được áp dụng nguyên tắc đặc quyền tối thiểu (*Least Privilege*): chỉ được thao tác trên Lead và Báo giá do chính tài khoản tích hợp tạo ra, không có quyền xóa dữ liệu (`perm_unlink = False`) và bị chặn hoàn toàn quyền đọc cấu hình hệ thống (`ir.config_parameter`) cũng như báo cáo phân tích giá trị khách hàng (`vinamilk.value.analysis`). Kết quả kiểm thử End-to-End thực tế ghi nhận cả hai luồng Contact Form 7 và WooCommerce COD đều phản hồi `HTTP 200 OK` và tạo bản ghi tức thì trên Odoo 18 (`logs/a48_bridge.log`, `output/a48-bridge-test-result.json`). Sau khi hoàn tất thu thập minh chứng, kịch bản dọn dẹp tự động `scripts/cleanup_a48_demo.ps1` loại bỏ toàn bộ bản ghi thử nghiệm `[WP-LEAD]` / `[WOO-ORDER]`, bảo toàn tuyệt đối bộ dữ liệu chuẩn 6 tháng của doanh nghiệp (**40 khách hàng, 25 lead gốc, 72 đơn hàng, tổng doanh thu xác nhận 58.765.000 VND**).

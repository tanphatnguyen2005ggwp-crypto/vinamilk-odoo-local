# Tìm hiểu và gọi API CRM Vinamilk Shop

## 1. Phạm vi tiêu chí nhóm A4.7

Ví dụ thực hiện trên Odoo 18 local của nhóm, địa chỉ `http://127.0.0.1:18070`, database `vinamilk_crm`. Nội dung gồm khám phá API, xác thực, khám phá cấu trúc trường, tạo một lead demo, đọc lại, cập nhật nội dung và kiểm tra quyền. Đây là phần API chung của nhóm; không phân chia API cá nhân và không yêu cầu thay đổi bản Odoo của các thành viên.

Odoo cung cấp API RPC gọi phương thức của model. Bộ minh chứng hiện thực đầy đủ hai cơ chế tích hợp trên Odoo 18 Community: (1) **Inbound API** dùng **JSON-RPC có sẵn tại `POST /jsonrpc`** (`Content-Type: application/json`), không tạo REST API tùy chỉnh; và (2) **Outbound Webhook** dùng module chuẩn `base_automation` chủ động bắn `HTTP POST` JSON sang dịch vụ nhận cục bộ khi phát sinh sự kiện trên `crm.lead`. Bộ minh chứng chạy hoàn toàn cục bộ, không đồng bộ trực tiếp với WordPress/WooCommerce bên ngoài.

Tài liệu chính thức [External API của Odoo 18](https://www.odoo.com/documentation/18.0/developer/reference/external_api.html) giải thích xác thực, `execute_kw`, khám phá trường và thao tác model. Cấu trúc JSON-RPC được kiểm tra trực tiếp với phiên bản Odoo đang chạy; không dùng JSON-2 của Odoo 19.

## 2. Tài khoản và hồ sơ demo

| Thành phần | Vai trò |
| --- | --- |
| `api.crm` | Tài khoản tích hợp, thực hiện lời gọi API trong phạm vi lead được giao |
| `24521307@gm.uit.edu.vn` | Quản trị viên Nguyễn Tấn Phát, kiểm tra cấu hình và hồ sơ từ giao diện |
| `output/api-local.env` | Cấu hình xác thực local đã chuẩn bị trên máy nhóm; script tự đọc |
| `A47-GROUP-20261207-01` | Mã nhận diện ca minh chứng chung |

Lead demo có tên bắt đầu bằng mã trên, người phụ trách là `api.crm` và thông tin liên hệ minh họa dùng miền `.invalid`. Các lời gọi demo không sửa sản phẩm, khách hàng, đơn hàng, ticket hay lead nguồn đã nhập.

## 3. Chạy bộ minh chứng bằng PowerShell

Mở folder dự án trong VS Code, mở Terminal PowerShell ở thư mục chứa `compose.yaml`. Docker Desktop và Odoo cần đang chạy.

```powershell
.\scripts\demo_group_api.ps1
```

Script lần lượt kiểm tra phiên bản, xác thực, khám phá trường, tìm lead theo mã, tạo nếu chưa có, đọc, cập nhật mô tả rồi đọc lại. Sau đó thực hiện các ca sai xác thực và truy cập ngoài quyền. Kết quả đã loại thông tin xác thực được lưu ở `output/api-group-result.json`.

Máy nhóm đã được cấu hình tài khoản API. Khi cần chuẩn bị lại cấu hình local trên chính bản cài này, dùng `scripts/setup_group_api.ps1` theo hướng dẫn của script; không chạy lại chỉ để trình diễn API.

Chạy lại script trên cùng mã ca sẽ dùng hồ sơ đã có. Đây là cách tránh tạo lặp khi trình diễn tuần tự, không phải cơ chế chống trùng giao dịch đồng thời của một hệ thống tích hợp vận hành.

## 4. Khám phá API

Trong chế độ nhà phát triển của Odoo, mở một lead, dùng menu kỹ thuật của trường hoặc chế độ xem để nhận diện model `crm.lead` và tên trường. Sau đó gọi `fields_get` để đối chiếu kiểu dữ liệu, nhãn, yêu cầu nhập và thuộc tính chỉ đọc. Không suy luận tên kỹ thuật từ nhãn tiếng Việt.

| Mục đích | Service / phương thức | Kết quả cần đọc |
| --- | --- | --- |
| Nhận diện server | `common.version` | Phiên bản máy chủ |
| Xác thực | `common.authenticate` | UID dạng số khi hợp lệ |
| Khám phá trường | `object.execute_kw` → `crm.lead.fields_get` | Metadata của trường được yêu cầu |
| Tìm hồ sơ demo | `crm.lead.search_read` | Danh sách hồ sơ khớp điều kiện |
| Tạo lead | `crm.lead.create` | ID của lead mới |
| Đọc lead | `crm.lead.read` | Giá trị các trường được chọn |
| Cập nhật | `crm.lead.write` | `true`, sau đó phải đọc lại |

Các trường chính của ca gồm `name`, `type`, `user_id`, `email_from` và `description`. `user_id` là quan hệ Many2one nhận ID số. `name` là tên nhu cầu; `type = "lead"` xác định lead chưa chuyển thành cơ hội. Email minh họa không được dùng làm nơi nhận thư thực tế.

`fields_get` xác nhận `description` có kiểu `html`. Khi đọc lại, Odoo có thể bọc nội dung trong thẻ `<p>...</p>`; kiểm tra nội dung văn bản sau khi xử lý thẻ và thực thể HTML, thay vì yêu cầu chuỗi thô giống từng ký tự với đầu vào.

## 5. Cấu trúc lời gọi và ví dụ

Mọi yêu cầu bên dưới gửi tới cùng endpoint `http://127.0.0.1:18070/jsonrpc`. Các biến `{{db}}`, `{{login}}`, `{{password}}`, `{{uid}}`, `{{lead_id}}` được Postman thay từ environment. UID và lead ID phải xuất hiện dưới dạng số JSON.

### Xác thực

```json
{
  "jsonrpc": "2.0",
  "method": "call",
  "params": {
    "service": "common",
    "method": "authenticate",
    "args": ["{{db}}", "{{login}}", "{{password}}", {}]
  },
  "id": 1
}
```

Kết quả hợp lệ có `result` là UID. Xác thực không hợp lệ có thể trả về `false` hoặc lỗi RPC; không tiếp tục bước tạo hồ sơ khi chưa có UID hợp lệ.

### Khám phá trường

```json
{
  "jsonrpc": "2.0",
  "method": "call",
  "params": {
    "service": "object",
    "method": "execute_kw",
    "args": [
      "{{db}}", {{uid}}, "{{password}}",
      "crm.lead", "fields_get",
      [["name", "type", "user_id", "description"]],
      {"attributes": ["string", "type", "required", "readonly"]}
    ]
  },
  "id": 2
}
```

### Tạo lead

```json
{
  "jsonrpc": "2.0",
  "method": "call",
  "params": {
    "service": "object",
    "method": "execute_kw",
    "args": [
      "{{db}}", {{uid}}, "{{password}}", "crm.lead", "create",
      [{
        "name": "A47-GROUP-20261207-01 - Lead demo API",
        "type": "lead",
        "user_id": {{uid}},
        "email_from": "api-demo@example.invalid",
        "description": "Du lieu minh chung API nhom A4.7"
      }],
      {}
    ]
  },
  "id": 3
}
```

`result` của thao tác tạo là ID. Lưu ID đó vào `lead_id` để đọc lại và cập nhật đúng hồ sơ. Ví dụ trên mô tả hợp đồng API; collection đi kèm thực hiện thêm bước tìm và tái sử dụng hồ sơ demo trước khi tạo.

### Đọc và cập nhật cùng ID

Giữ nguyên envelope và ba tham số xác thực của `execute_kw`. Thay model, phương thức, danh sách tham số và tùy chọn theo bảng sau.

| Thao tác | Model / phương thức | Tham số vị trí | Tùy chọn |
| --- | --- | --- | --- |
| Đọc | `crm.lead` / `read` | `[[{{lead_id}}]]` | `{"fields":["id","name","user_id","description"]}` |
| Sửa | `crm.lead` / `write` | `[[{{lead_id}}],{"description":"Da doi chieu nhu cau qua API nhom A4.7"}]` | `{}` |
| Đọc lại | `crm.lead` / `read` | `[[{{lead_id}}]]` | Chọn lại các trường trên |

ID trong envelope chỉ đối chiếu yêu cầu/phản hồi; nó không phải ID hồ sơ Odoo. Kết quả `write = true` chỉ xác nhận thao tác đã được chấp nhận. Bước đọc lại xác nhận dữ liệu thực tế.

## 6. Thực hiện bằng Postman

1. Chạy lệnh dưới đây để chuẩn bị environment local đã điền thông tin máy nhóm.

```powershell
.\scripts\demo_group_api.ps1 -ExportPostman
```

2. Trong Postman, chọn **Import** và mở `api/Vinamilk_A47.postman_collection.json`.
3. Import `output/Vinamilk_A47.postman_environment.local.json`, rồi chọn environment vừa nhập. File `api/Vinamilk_A47.postman_environment.example.json` dùng làm mẫu, chưa chứa mật khẩu thật.
4. Chạy các request theo thứ tự được đánh số trong collection. Bước xác thực lưu `uid`; bước tìm/tạo hồ sơ xác định `lead_id` cho các bước sau.
5. Với từng request, xem **Body** và **Test Results**, giải thích phương thức, model, tham số và `result` hoặc `error`.
6. Chạy các request kiểm tra sai xác thực và vượt quyền. Truy cập cấu hình hệ thống hoặc báo cáo tài chính phải bị từ chối.

Environment local và cấu hình xác thực nằm trong thư mục bị Git bỏ qua; khi trình bày chỉ hiển thị request/response cần thiết, không đưa giá trị mật khẩu vào báo cáo.

## 7. Kiểm tra hồ sơ trên giao diện Odoo

1. Đăng nhập bằng tài khoản Phát tại `http://127.0.0.1:18070/web/login`.
2. Mở **CRM → Lead**. Bỏ bộ lọc **Lead của tôi** nếu đang có, vì hồ sơ được giao cho tài khoản tích hợp.
3. Tìm `A47-GROUP-20261207-01`, mở đúng lead demo.
4. Kiểm tra mã ca, người phụ trách `api.crm`, email minh họa và mô tả sau cập nhật.
5. Đối chiếu ID trên URL hoặc chế độ nhà phát triển với `lead_id` trong kết quả API.
6. Khi trình diễn lại, chạy script và kiểm tra ID giữ nguyên, không tăng thêm một lead có cùng mã ca.

## 8. Kiểm tra lỗi và diễn giải kết quả

HTTP 200 không tự chứng minh nghiệp vụ thành công. JSON-RPC có thể trả HTTP 200 nhưng chứa `error`. Cần kiểm tra lớp HTTP, cấu trúc JSON-RPC, giá trị `result` và dữ liệu đọc lại.

| Tình huống | Điều kiện đạt |
| --- | --- |
| Đúng tài khoản | Nhận UID hợp lệ |
| Sai mật khẩu | Không nhận UID hợp lệ hoặc lỗi xác thực |
| Trường cần khám phá | Có metadata đúng tên kỹ thuật và kiểu dữ liệu |
| Tạo lead | Có ID và đọc lại đúng tên, chủ sở hữu |
| Cập nhật | `write` thành công và `read` phản ánh nội dung mới |
| Chạy lại cùng mã | Dùng lại đúng ID demo đã có |
| Vượt quyền | Tài khoản API bị từ chối đọc cấu hình và báo cáo tài chính |

Kết quả kiểm thử thực tế được lưu trong `output/api-group-result.json`. Tài liệu Word đi kèm ghi nhận mốc kiểm thử trên máy nhóm. Việc gửi yêu cầu tạo lead qua API là bước có thể dùng làm nền cho tích hợp tiếp nhận nhu cầu sau này; bộ minh chứng hiện tại chưa phải một hệ thống đồng bộ thương mại điện tử vận hành.

Mốc kiểm thử ngày **07/12/2026**, Odoo **18.0-20261124**, tài khoản `api.crm` có UID **17**, lead demo có ID **30**. Bộ kiểm tra đã đạt **11/11** điều kiện. Lần chạy lại ghi `created_new = false` và giữ ID **30**. Đây là ID quan sát trên máy nhóm ở mốc kiểm thử, không phải ID cố định cần nhập cứng trong các request.

Collection Postman cũng đã được chạy thực tế bằng Newman với mã ca `A47-GROUP-20261207-POSTMAN`: **12 request, 32 assertion, 0 lỗi**. Lần này có thực hiện nhánh tạo mới hồ sơ; kết quả chạy được lưu tại `output/api-postman-run.log`.

## 9. Giải thích giá trị nghiệp vụ khi bảo vệ

Ca minh chứng mô phỏng một ứng dụng bên ngoài gửi nhu cầu tư vấn vào CRM. Lead có mã nhận diện, người chịu trách nhiệm và nội dung tư vấn; người quản lý tra cứu được kết quả trên Odoo. Việc khám phá trường giúp bên tích hợp dùng đúng hợp đồng dữ liệu, còn xác thực và phân quyền giới hạn dữ liệu được phép thao tác.

Phần nhóm chứng minh được việc hiểu API của hệ thống đang dùng và gọi một ví dụ nghiệp vụ có đầu vào, kết quả, lỗi và bằng chứng kiểm tra. Các nội dung API cá nhân được thực hiện riêng theo kế hoạch của từng thành viên.

## 10. Khám phá cơ chế Webhook trong Odoo 18 & Ví dụ thực tế

### 10.1. Cơ chế Outbound Webhook trong Odoo 18 Community

Khác với JSON-RPC (ứng dụng ngoài chủ động gửi request vào `/jsonrpc` theo mô hình **Pull / Request-Response**), **Webhook** trong Odoo 18 là cơ chế **Push / Event-driven**: khi bản ghi trên một model thỏa điều kiện kích hoạt, Odoo tự động đóng gói dữ liệu trường đã chọn thành JSON và gửi `HTTP POST` tới URL đích thông qua thư viện `requests` của máy chủ Odoo.

Trong Odoo 18 Community, tính năng này có sẵn miễn phí trong module chuẩn **`base_automation`** (*Quy tắc tự động hóa / Automated Actions*), kết hợp bản ghi **`base.automation`** (định nghĩa sự kiện kích hoạt và bộ lọc domain) với **`ir.actions.server`** ở trạng thái `state = "webhook"` (định nghĩa `webhook_url` và danh sách trường `webhook_field_ids`).

### 10.2. Cấu hình Automated Action thực tế trên `vinamilk_crm`

Quy tắc được giữ nguyên trên hệ thống (`http://127.0.0.1:18070`, menu **Cài đặt → Kỹ thuật → Tự động hóa → Quy tắc tự động hóa**) để phục vụ kiểm tra giao diện:

| Thuộc tính | Cấu hình thực tế trên Odoo 18 |
| --- | --- |
| Module sử dụng | `base_automation` (`installed`) |
| Tên quy tắc (`base.automation` #1) | `A4.7 - Webhook thông báo Lead mới ([TEST-WEBHOOK])` |
| Hành động (`ir.actions.server` #461) | `A4.7 - Gửi HTTP POST JSON tới Webhook Receiver` (`state = webhook`) |
| Model áp dụng | `crm.lead` (*Lead/Cơ hội*) |
| Điều kiện kích hoạt (`trigger`) | `on_create_or_write` (*Khi tạo hoặc cập nhật*) |
| Bộ lọc an toàn (`filter_domain`) | `[('name', 'ilike', '[TEST-WEBHOOK]')]` (chỉ bắn với bản ghi gắn nhãn test, không ảnh hưởng dữ liệu kinh doanh) |
| Target URL (`webhook_url`) | `http://host.docker.internal:18090/webhook/crm-lead` |
| Trường dữ liệu gửi (`webhook_field_ids`) | `name`, `contact_name`, `email_from`, `phone`, `expected_revenue`, `stage_id` |

Vì Odoo chạy trong Docker container còn dịch vụ nhận chạy trên máy host Windows, URL sử dụng DNS nội bộ `host.docker.internal:18090` để container gọi thẳng ra cổng `18090` của máy host mà không cần dịch vụ trung gian bên ngoài.

### 10.3. Khởi chạy Webhook Receiver cục bộ

Script `scripts/webhook_receiver.py` dùng thư viện chuẩn `http.server` của Python (không cài thêm gói ngoài), mở cổng `18090`, nhận `POST` JSON, phản hồi `HTTP 200` và tự động lưu toàn bộ header + payload vào `logs/webhook_demo.log`:

```powershell
python .\scripts\webhook_receiver.py --port 18090
```

### 10.4. Kết quả kiểm thử thực tế (JSON Payload & HTTP 200)

Mốc kiểm thử ngày **08/12/2026**: khi tạo bản ghi `crm.lead` có tên `[TEST-WEBHOOK] Tư vấn combo sữa tươi Vinamilk 100% Organic` (ID tạm `32`), container Odoo 18 lập tức gửi `HTTP POST` tới `http://host.docker.internal:18090/webhook/crm-lead` (`User-Agent: python-requests/2.31.0`, `Content-Type: application/json`).

**JSON Payload thực tế Odoo 18 gửi sang Receiver (trích từ `logs/webhook_demo.log`):**

```json
{
  "_action": "Gửi thông báo webhook(#461)",
  "_id": 32,
  "_model": "crm.lead",
  "contact_name": "Trần Minh Khoa",
  "email_from": "webhook.a47@example.invalid",
  "expected_revenue": 1850000.0,
  "id": 32,
  "name": "[TEST-WEBHOOK] Tư vấn combo sữa tươi Vinamilk 100% Organic",
  "phone": "0908123456",
  "stage_id": 1
}
```

**Phản hồi HTTP từ `webhook_receiver.py` và trạng thái ghi nhận:**

- Mã trạng thái phản hồi: **`HTTP 200 OK`** (`{"status": "ok", "http_code": 200, "message": "Webhook received by Vinamilk A4.7 local receiver"}`).
- Odoo tự động đính kèm 3 trường siêu dữ liệu định danh sự kiện (`_action`, `_id`, `_model`) cùng `id` và đúng 6 trường nghiệp vụ đã khai báo trong `webhook_field_ids` (`stage_id` được serialize dưới dạng ID số nguyên `1` tương ứng giai đoạn *Tiếp nhận*).
- Ngay sau khi xác nhận `logs/webhook_demo.log` ghi nhận đủ header và payload, bản ghi test ID `32` đã được xóa (`unlink`), trong khi quy tắc `base.automation` #1 được giữ nguyên. Đối soát cơ sở dữ liệu sau kiểm thử bảo toàn nguyên vẹn bộ số liệu chuẩn 6 tháng: **25 lead gốc** (`0` lead `[TEST-WEBHOOK]` tồn đọng), **72 đơn hàng**, tổng doanh thu xác nhận **58.765.000 VND**.

# Hướng dẫn sử dụng Phục hồi dịch vụ, Chăm sóc mua lại và Báo cáo quản trị

Tài liệu hướng dẫn sử dụng các tính năng đã hiện thực cho tiêu chí **A4.9.1**, **A4.9.2** và **A4.10** trên bản [Odoo local](http://127.0.0.1:18070/web/login) của nhóm. Toàn bộ dữ liệu lịch sử (18 sản phẩm, 40 khách hàng, 25 lead, 72 đơn, 14 ticket, 36 hoạt động CSKH) được giữ nguyên tuyệt đối.

---

## 1. Cấu trúc 2 Module tùy chỉnh

| Tiêu chí | Tên kỹ thuật module | Tên hiển thị trên Odoo | Chức năng chính |
| --- | --- | --- | --- |
| **A4.9.1 & A4.10** | `vinamilk_crm_helpdesk` (`18.0.3.0.0`) | **Vinamilk CRM, Helpdesk, Phục hồi & Chăm sóc mua lại** | Quản lý khiếu nại liên kết đơn bán, Chi phí phục vụ TDABC & CLV, Cam kết SLA phục hồi dịch vụ, Cảnh báo chất lượng theo mã lô sữa, Phê duyệt bù đắp 4 mắt và Chăm sóc mua lại theo chu kỳ có kiểm soát đồng ý (consent) & tần suất |
| **A4.9.2** | `vinamilk_crm_reporting` (`18.0.1.0.0`) | **Vinamilk Module Reporting – Báo cáo quản trị CRM** | Ứng dụng **Báo cáo quản trị CRM** tổng hợp 4 màn hình quyết định (*Hiệu quả nguồn lead*, *Giá trị khách hàng & chi phí*, *Chất lượng xử lý khiếu nại*, *Cơ hội & kết quả mua lại*) với List, Pivot, Graph và truy vết về chứng từ gốc |

Ngoài ra, toàn bộ các **Sales Team** đang hoạt động (*Team Bán hàng Online*, *Team KH VIP & Doanh nghiệp*, *Team Cửa hàng Trực tiếp*, *Sales*) đều đã được bật tùy chọn **`use_leads = True`**.

---

## 2. Phục hồi trải nghiệm dịch vụ, Duyệt bù đắp & Cảnh báo lô (A4.9.1 & A4.10)

### 2.1. Xem và cấu hình chính sách SLA
1. Đăng nhập tài khoản quản trị MSSV (ví dụ `24521307@gm.uit.edu.vn`).
2. Mở **Helpdesk → Configuration → Chính sách SLA phục hồi**.
3. Mở chính sách **Cam kết SLA tiêu chuẩn Vinamilk Shop · Minh họa**:
   - **Giờ làm việc đến phản hồi đầu tiên**: `4` giờ làm việc.
   - **Giờ làm việc đến giải quyết**: `16` giờ làm việc.
   - **Ngưỡng quản lý phê duyệt**: `100.000 VND`.
   - **Số phản ánh để cảnh báo cùng lô**: `2` phản ánh trong cửa sổ `30` ngày.

### 2.2. Xử lý hồ sơ phục hồi SLA trên Ticket mới
1. Đăng nhập tài khoản CSKH (`nguyen.cskh` hoặc tài khoản MSSV của Ngọc Nguyên `24521215@gm.uit.edu.vn`).
2. Tạo một Ticket mới trong **Helpdesk → Tickets → All Tickets → Mới** (chọn khách hàng, nhóm *Khiếu nại Vinamilk Shop*, loại khiếu nại). Lưu ticket.
3. Trên góc phải ticket, bấm smart button **Phục hồi SLA**:
   - Hệ thống đã tự động tạo hồ sơ phục hồi kèm **Hạn phản hồi** và **Hạn giải quyết** theo lịch làm việc.
   - *(Lưu ý: Với 14 ticket lịch sử `KN001–KN014`, hệ thống gắn nhãn lịch sử, không áp SLA hồi tố nhưng vẫn cho phép truy xuất lô và khảo sát).*
4. Ở tab **Phản hồi & Giải quyết**, nhập **Nội dung phản hồi đầu tiên** rồi bấm **Xác nhận phản hồi đầu tiên**.
5. Nếu là khiếu nại chất lượng sản phẩm (ví dụ hộp sữa móp, hương vị bất thường), mở tab **Truy xuất chất lượng lô sản phẩm**, chọn **Sản phẩm phản ánh**, nhập **Mã lô khách cung cấp** (ví dụ `LOT-202612-A`) và **Hạn sử dụng**.
   - Khi có từ **2 hồ sơ chất lượng trở lên** phản ánh cùng sản phẩm và mã lô trong 30 ngày, hệ thống tự động sinh bản ghi trong **Helpdesk → Phục hồi dịch vụ → Cảnh báo chất lượng lô** để quản lý kiểm tra kho/nhà cung cấp.

### 2.3. Đề xuất và phê duyệt bù đắp 4 mắt (tự động hạch toán vào Chi phí ABC)
1. Từ hồ sơ phục hồi SLA, bấm smart button **Đề xuất bù đắp → Mới**.
2. Nhập tên đề xuất (ví dụ *Giao bù 1 lốc sữa tươi SP001*), chọn hình thức (*Giao bổ sung / Bồi hoàn / Quà chăm sóc*), số tiền và lý do → Lưu và bấm **Trình quản lý duyệt**.
3. Đăng nhập bằng **tài khoản quản lý khác với người đề nghị** (quy tắc kiểm soát 4 mắt không cho người tạo tự duyệt đề xuất của chính mình), mở **Helpdesk → Phục hồi dịch vụ → Đề xuất bù đắp**, mở hồ sơ đang *Chờ duyệt* và bấm **Phê duyệt**.
4. Sau khi thực hiện bù đắp cho khách, chọn **Chính sách chi phí** (ví dụ *Đơn giá minh họa · 1.000 VND/phút*), nhập **Căn cứ thực hiện thực tế** và bấm **Xác nhận thực hiện & ghi chi phí**:
   - Odoo tự động tạo một bản ghi **Chi phí phục vụ** ở trạng thái **Hoàn thành** với số phút `0` và khoản **Chi phí bù đắp** đúng bằng số tiền đã duyệt, tự động liên kết vào phân tích CLV và Báo cáo quản trị.

### 2.4. Giải quyết SLA và khảo sát hài lòng sau xử lý
1. Quay lại Ticket, chuyển giai đoạn sang **Đã giải quyết / Đóng yêu cầu**.
2. Mở lại **Phục hồi SLA**, nhập **Căn cứ giải quyết** → bấm **Xác nhận giải quyết SLA**.
3. Mở tab **Khảo sát hài lòng sau xử lý**, nhập điểm hài lòng (`1–5`) và ý kiến khách hàng → bấm **Chốt khảo sát hài lòng**.

---

## 3. Chăm sóc mua lại theo chu kỳ tiêu dùng (A4.9.1 & A4.10)

Ngành hàng sữa có tính tiêu dùng lặp lại theo chu kỳ, nhưng nếu gọi nhắc mua khi khách chưa đồng ý hoặc đang có khiếu nại chất lượng chưa hài lòng sẽ gây phản tác dụng. Module giải quyết bài toán này qua 3 bước:

1. **Xem kỳ phân tích chu kỳ mua lại**:
   - Đăng nhập tài khoản quản trị MSSV, mở **Giá trị khách hàng → Chăm sóc mua lại → Kỳ phân tích chu kỳ**.
   - Mở kỳ có sẵn **Đối soát chu kỳ và cơ hội mua lại 06–11/2026** (53 dòng khách hàng × nhóm sản phẩm) hoặc tạo kỳ mới và bấm **Tính phân tích chu kỳ**.
   - Hệ thống tính trung vị khoảng cách giữa các ngày mua khác nhau (khi có từ 3 ngày mua trở lên) để dự báo **Ngày dự kiến mua lại** và **Số ngày quá chu kỳ**.
2. **Thiết lập đồng ý nhận chăm sóc (Consent) và giới hạn tần suất**:
   - Mở **Giá trị khách hàng → Chăm sóc mua lại → Lựa chọn nhận chăm sóc → Mới** (hoặc bấm smart button **Lựa chọn chăm sóc** từ một dòng đề xuất).
   - Chọn khách hàng, chuyển trạng thái sang **Đồng ý nhận chăm sóc**, ghi rõ căn cứ xác nhận và khoảng cách tối thiểu giữa hai lần liên hệ (mặc định `14` ngày).
   - Hệ thống tự động **chặn không cho giao lịch mời mua lại** nếu: (a) chưa xác nhận đồng ý / khách từ chối, (b) khách đang có khiếu nại chất lượng chưa đóng hoặc điểm hài lòng sau khiếu nại dưới `4/5`, hoặc (c) vừa liên hệ chưa đủ khoảng cách ngày tối thiểu.
3. **Giao việc nhắc mua và đối chiếu đơn mua lại**:
   - Mở dòng đề xuất chăm sóc, bấm **Kiểm tra lại điều kiện** → khi đủ điều kiện, trạng thái chuyển sang **Đến kỳ chăm sóc** (`proposed`).
   - Bấm **Giao lịch nhắc mua lại** để tạo hoạt động gọi điện cho nhân viên phụ trách.
   - Sau khi liên hệ, nhập **Nội dung và kết quả liên hệ** rồi bấm **Xác nhận đã liên hệ**.
   - Nếu khách đặt đơn mới xác nhận trong cửa sổ chuyển đổi (30 ngày sau liên hệ) có chứa nhóm sản phẩm tương ứng, quản lý chọn đơn ở trường **Đơn mua lại cần đối chiếu** và bấm **Chốt đơn mua lại**.

---

## 4. Module Báo cáo quản trị CRM đa chiều (A4.9.2)

1. Đăng nhập tài khoản quản trị MSSV, mở ứng dụng **Báo cáo quản trị CRM → Kỳ báo cáo quản trị**.
2. Mở kỳ đã tính sẵn **Báo cáo quản trị đa chiều 06–11/2026** (hoặc bấm **Mới**, chọn khoảng ngày và bộ lọc Nhóm Sales / Nhân viên / Nguồn lead / Kênh khiếu nại, rồi bấm **Tính báo cáo quản trị**).
3. Trên đầu biểu mẫu kỳ báo cáo có **4 smart button** mở 4 màn hình phân tích chuyên biệt (mỗi màn hình đều hỗ trợ **List**, **Pivot**, **Graph** và nút mở trực tiếp hồ sơ cấu thành):
   - **Nguồn Lead (`Hiệu quả nguồn lead`)**: Số lead/cơ hội, Đạt, Mất, tỷ lệ thắng theo nguồn/tháng/nhóm Sales và doanh thu đơn liên kết cơ hội (tách riêng đơn chưa gắn cơ hội để không suy diễn sai nguồn).
   - **Giá trị KH & Chi phí (`Giá trị khách hàng và chi phí`)**: Doanh thu xác nhận (`58.765.000 VND`), giá vốn ước tính (`43.136.000 VND`), chi phí phục vụ ABC/nguồn (`1.212.000 VND`), chi phí chưa phân bổ khi lọc phạm vi hẹp và đóng góp ròng (`14.417.000 VND`).
   - **Chất lượng dịch vụ (`Chất lượng xử lý khiếu nại`)**: Số ticket theo loại/kênh/nhân viên (`14 ticket`), số đã đóng, tỷ lệ đúng hạn phản hồi & giải quyết SLA, điểm hài lòng bình quân và tổng chi phí bù đắp đã thực hiện.
   - **Mua lại (`Cơ hội và kết quả mua lại`)**: Số hồ sơ đến kỳ, số hồ sơ đang bị chặn bởi cổng dịch vụ/consent, số lượt đã liên hệ, số đơn mua lại đã liên kết và doanh thu/chi phí gắn đơn mua lại.

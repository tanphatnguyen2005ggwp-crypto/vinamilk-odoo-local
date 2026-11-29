# Hướng dẫn thực hành và quay video CRM Vinamilk Shop

Tài liệu áp dụng cho Odoo đã cài trên máy người thực hiện. Mở [Odoo local](http://127.0.0.1:18070/web/login) hoặc dùng cổng đã chọn khi cài. Tra cứu và tạo hồ sơ trực tiếp trong các ứng dụng **CRM**, **Bán hàng**, **Helpdesk** và **Liên hệ**.

## Tài khoản và quy ước quay

| Vai trò | Tài khoản Odoo | Thao tác trong ca |
| --- | --- | --- |
| Phát | `24521307@gm.uit.edu.vn` | Tạo lead, lên lịch gọi, chuyển thành cơ hội và giao Ngọc |
| Ngọc | `24521156@gm.uit.edu.vn` | Nhận cơ hội, tạo báo giá, xác nhận đơn và đánh dấu cơ hội Đạt |
| Ngọc Nguyên | `24521215@gm.uit.edu.vn` | Tạo ticket, xác minh, giải quyết, đóng và giao Thanh Nguyên |
| Thanh Nguyên | `24521180@gm.uit.edu.vn` | Xem lịch sử mua, chăm sóc sau bán và khảo sát sau khiếu nại |

- Tìm người phụ trách theo MSSV. Tên hiển thị có thể theo mẫu **Quản trị dự án** kèm MSSV. Tài khoản đang đăng nhập quyết định tên tác giả trong chatter. Đổi trường **Nhân viên sales**, **Assigned user** hoặc **Phân công cho** để giao việc.
- Trong ca đã kiểm thử, **Ngọc vừa tạo báo giá vừa bấm Xác nhận đơn**. **Ngọc Nguyên trực tiếp xử lý và đóng ticket**. Các thao tác này thực hiện dưới tài khoản tương ứng. Điểm bàn giao nằm ở lúc đổi người phụ trách và người nhận mở lại hồ sơ.
- Dùng khách có mã **KH001** trong **Liên hệ** và sản phẩm **SP001**. Đặt tiêu đề và ghi chú theo mã ca để tìm lại. Ví dụ `CN-1156-01` cho bài cá nhân hoặc `NHOM-01` cho bài nhóm. Tăng số cuối khi quay lại từ đầu.
- Hoàn tất phần chuẩn bị trước khi quay. Mở đúng màn hình bắt đầu, kiểm tra tài khoản ở góc trên bên phải rồi bật ghi màn hình. Khi đổi phiên trong bài nhóm, tạm dừng ghi lúc nhập mật khẩu và tiếp tục sau khi tài khoản mới đã đăng nhập.
- Dùng **Ghi chú → Ghi nhận** trong chatter để lưu nội dung bàn giao nội bộ. Ghi lại mã đơn và mã ticket trên chính máy đang quay để mở lại đúng hồ sơ.

## 1. Cá nhân Phát · Tiếp nhận và xử lý lead

**Chuẩn bị.** Đăng nhập tài khoản **Phát**. Mở **Liên hệ** để kiểm tra có khách KH001. Mở **CRM → Lead**. Ca này bắt đầu từ danh sách lead.

**Bắt đầu quay.** Hiển thị tài khoản Phát và danh sách **Lead**, sau đó thực hiện các bước sau.

1. Bấm **Mới**. Đặt tiêu đề `CN-1307-01 – Tư vấn 2 SP001`. Chọn **Nhân viên sales** là Phát và **Bộ phận sales** là **Team Bán hàng Online**.
2. Mở **Thông tin bổ sung**, chọn **Nguồn** là **Hotline**, rồi bấm **Lưu thủ công**. Mở chatter để kiểm tra tác giả tạo lead.
3. Bấm **Hoạt động**, chọn **Gọi**, nhập tóm tắt `Gọi xác nhận nhu cầu 2 SP001`, chọn hạn phù hợp và **Phân công cho** Phát. Bấm **Lịch trình** và hiển thị hoạt động đã lên kế hoạch.
4. Bấm **Chuyển đổi thành cơ hội**. Chọn **Liên kết với một khách hàng hiện có**, tìm KH001, chọn **Nhân viên sales** là Ngọc và giữ **Team Bán hàng Online**. Bấm **Tạo cơ hội**.
5. Trong chatter của cơ hội, ghi `Khách cần tư vấn và báo giá 2 SP001. Chuyển Ngọc tiếp nhận.` Bấm **Ghi nhận**. Hiển thị khách KH001, người phụ trách Ngọc và ghi chú do Phát lập.
6. Nếu quay nhánh **Mất**, tạo một lead riêng mang mã `CN-1307-01-LOST`. Mở lead đó, bấm **Mất**, chọn lý do **Không đủ tồn kho** rồi bấm **Đánh dấu là mất**. Hiển thị lý do trong chatter hoặc tìm lại bằng bộ lọc **Mất**.

**Kết thúc quay.** Dừng ở cơ hội đã bàn giao, với khách KH001, người phụ trách Ngọc và ghi chú nhu cầu. Nếu quay nhánh Mất, ghi nhánh đó thành đoạn riêng.

## 2. Cá nhân Ngọc · Tư vấn, báo giá và bán hàng

**Chuẩn bị.** Đăng nhập tài khoản **Ngọc**. Tạo cơ hội đầu vào theo **mục A** trên máy đang quay, dùng mã `CN-1156-01`. Hồ sơ bắt đầu cần có khách KH001, nguồn Hotline và nhu cầu 2 SP001. Mở **CRM → Bán hàng → Quy trình** và tìm cơ hội đó.

**Bắt đầu quay.** Mở cơ hội trong phiên Ngọc. Hiển thị khách, người phụ trách và ghi chú nhu cầu.

1. Bấm **Báo giá mới → Thêm sản phẩm**. Chọn SP001, đặt **Số lượng** là **2**, kiểm tra người mua là KH001 và người bán là Ngọc. Bấm **Lưu thủ công**.
2. Trình bày dòng hàng và tổng tiền trên báo giá. Mức tổng đã đối chiếu trong ca thử là **730.000 VND** với giá mặc định. Dùng số tiền hiển thị trên chính báo giá đang quay.
3. Trong cùng phiên Ngọc, bấm **Xác nhận** và kiểm tra chứng từ chuyển sang **Đơn bán hàng**. Ghi lại mã đơn đang hiển thị.
4. Trở lại cơ hội và bấm **Đạt**. Kiểm tra xác suất **100%**. Bấm **Đơn hàng** trên cơ hội và mở đúng đơn vừa xác nhận.
5. Trở lại chatter của cơ hội, ghi `Đơn [mã đơn] của KH001 đã xác nhận. Chuyển Thanh Nguyên chăm sóc sau bán.` Bấm **Ghi nhận**.

**Kết thúc quay.** Hiển thị cơ hội Đạt, đơn xác nhận liên kết và ghi chú bàn giao có mã đơn.

## 3. Cá nhân Ngọc Nguyên · Tiếp nhận và xử lý khiếu nại

**Chuẩn bị.** Đăng nhập tài khoản **Ngọc Nguyên**. Tạo đơn đã xác nhận theo **mục B** và ghi chú phản ánh theo **mục C** trên máy đang quay, dùng mã `CN-1215-01`. Mở hồ sơ KH001 trong **Liên hệ** và kiểm tra ghi chú có đúng mã đơn. Dự kiến nhập **Ngày tiếp nhận** là hai ngày trước và **Hạn xử lý** là hôm qua để minh họa bộ lọc Quá hạn.

**Bắt đầu quay.** Hiển thị ghi chú phản ánh trên KH001 và đọc mã đơn. Mở đúng mã đơn qua nút **Bán hàng** của khách.

1. Từ đơn xác nhận, bấm **Tickets → Mới**. Đặt tiêu đề `CN-1215-01 – Giao thiếu SP001`. Chọn **Team** là **Khiếu nại Vinamilk Shop**, **Assigned user** là Ngọc Nguyên, **Channel** là **Hotline**, **Category** là **Giao thiếu** và **Priority** là **High**.
2. Nhập **Description** là `Khách phản ánh thiếu 1 trong 2 đơn vị SP001 của đơn [mã đơn].` Kiểm tra **Contact** là KH001 và trường **Đơn hàng** chứa đúng đơn. Nhập **Ngày tiếp nhận**, **Hạn xử lý**, bấm **Áp dụng** nếu lịch hiện nút đó, rồi **Lưu thủ công**. Ghi lại mã ticket vừa tạo.
3. Từ **Tiếp nhận**, chọn **Xác minh**. Trong chatter, ghi `Đã đối chiếu đơn [mã đơn], ghi nhận thiếu một đơn vị SP001.` Bấm **Ghi nhận**. Chuyển tiếp sang **Đang xử lý** rồi **Chờ phản hồi**. Kiểm tra giai đoạn đã lưu sau mỗi lần chuyển.
4. Mở **Helpdesk → Tickets → All Tickets**. Bật bộ lọc **Quá hạn**, tìm ticket bằng mã hoặc tiêu đề. Hiển thị ticket đang chờ và hạn đã qua. Bộ lọc dùng ngày Việt Nam. Một ticket có hạn hôm nay vẫn còn trong hạn.
5. Mở lại ticket, nhập **Kết quả xử lý** là `Đã bổ sung 1 SP001. Khách xác nhận đã nhận đủ.` Lưu, chọn **Thêm... → Đã giải quyết**, sau đó chọn **Thêm... → Đóng yêu cầu** nếu giai đoạn nằm trong menu **Thêm...**. Kiểm tra lại danh sách **Quá hạn** để xác nhận ticket đã rời kết quả lọc.
6. Mở ticket theo mã, đổi **Assigned user** sang **Thanh Nguyên**, lưu và ghi chú `Ticket [mã ticket] đã đóng. Chuyển Thanh Nguyên khảo sát sau xử lý.`

**Kết thúc quay.** Hiển thị trạng thái **Đóng yêu cầu**, kết quả xử lý, đơn liên quan và **Assigned user** là Thanh Nguyên. Chatter thể hiện Ngọc Nguyên là tác giả phần xử lý.

## 4. Cá nhân Thanh Nguyên · Phân tích và chăm sóc khách cũ

**Chuẩn bị.** Đăng nhập tài khoản **Thanh Nguyên**. Tạo sẵn một đơn xác nhận theo **mục B** và một ticket đã đóng theo **mục D** trên chính máy đang quay, dùng mã `CN-1180-01`. Kiểm tra cả hai cùng gắn với KH001 và giữ lại hai mã hồ sơ.

**Bắt đầu quay.** Mở **Liên hệ**, tìm KH001. Hiển thị thẻ khách hiện có, lịch sử ghi chú và nút **Bán hàng**.

1. Bấm **Bán hàng** trên hồ sơ khách. Xem lịch sử mua và mở đơn demo để đối chiếu sản phẩm, số lượng và trạng thái xác nhận. Quay lại KH001, giải thích căn cứ phân nhóm từ lịch sử mua. Trong **Thẻ**, chọn thẻ có sẵn **Khách hàng trung thành** để minh họa nếu phù hợp với ca, rồi lưu.
2. Trong chatter của khách, bấm **Hoạt động**, chọn **Chăm sóc sau bán**, nhập `Chăm sóc đơn [mã đơn]`, chọn hạn và **Phân công cho** Thanh Nguyên. Bấm **Lịch trình**.
3. Trên hoạt động vừa lên lịch, bấm **Hoàn tất**, nhập phản hồi `Đã liên hệ kiểm tra tình trạng nhận hàng của đơn [mã đơn].` và xác nhận **Hoàn tất**. Kiểm tra phản hồi trong chatter.
4. Mở **Helpdesk → Tickets → All Tickets**. Tìm đúng ticket đã chuẩn bị, hiển thị **Đóng yêu cầu**, **Kết quả xử lý** và đơn liên quan.
5. Quay về cùng hồ sơ KH001, lên lịch **Khảo sát hài lòng** cho Thanh Nguyên. Mở hoạt động vừa tạo, bấm **Hoàn tất**, nhập `Khách xác nhận đã nhận đủ hàng, hài lòng với cách xử lý ticket [mã ticket].` rồi xác nhận **Hoàn tất**.

**Kết thúc quay.** Hiển thị hai hoạt động đã hoàn tất trong chatter của KH001 và tác giả Thanh Nguyên.

## 5. Quy trình nhóm · Một người thao tác trên một máy

**Chuẩn bị.** Người quay dùng một bản Odoo local và bốn tài khoản MSSV trong bảng trên. Chọn **KH001**, **SP001**, số lượng **2** và mã ca `NHOM-01`. Chuẩn bị tên ca và nội dung ghi chú. Để các chứng từ của ca được tạo lần lượt trong video.

**Bắt đầu quay.** Đăng nhập bằng **Phát**, mở **CRM → Lead**. Thực hiện lần lượt các chặng dưới đây. Mỗi lần bàn giao, hiển thị hồ sơ đã lưu, ghi lại mã cần tìm rồi đổi phiên trên chính máy đó.

| Chặng | Phiên đăng nhập | Thao tác và điểm bàn giao cần quay |
| --- | --- | --- |
| 1. Tiếp nhận | **Phát · 24521307** | Làm bước 1–5 của mục 1 với tiền tố `NHOM-01`. Tạo lead Hotline, lên lịch Gọi, chuyển thành cơ hội gắn KH001 và giao Ngọc. Chốt ở tên cơ hội, người phụ trách Ngọc và ghi chú nhu cầu. |
| 2. Tư vấn và bán | **Ngọc · 24521156** | Tìm lại cơ hội `NHOM-01`, đọc ghi chú của Phát và làm bước 1–5 của mục 2. Ngọc tạo báo giá, xác nhận đơn và đánh dấu cơ hội Đạt. Ghi lại mã đơn, hiển thị ghi chú bàn giao cho Thanh Nguyên. |
| 3. Chăm sóc sau bán | **Thanh Nguyên · 24521180** | Mở KH001, tìm đúng đơn vừa được xác nhận qua nút **Bán hàng**. Lên lịch và hoàn tất **Chăm sóc sau bán** theo bước 2–3 của mục 4. Ghi phản hồi `Khách báo thiếu 1 SP001 của đơn [mã đơn].` Trong chatter, bàn giao nội dung và mã đơn cho Ngọc Nguyên. |
| 4. Xử lý khiếu nại | **Ngọc Nguyên · 24521215** | Mở KH001 đọc phản ánh do Thanh Nguyên ghi, rồi từ chính đơn đó làm bước 1–6 của mục 3. Dùng tiêu đề `NHOM-01 – Giao thiếu SP001`. Sau khi đóng ticket, chuyển **Assigned user** sang Thanh Nguyên và ghi lại mã ticket. |
| 5. Chăm sóc lại | **Thanh Nguyên · 24521180** | Tìm đúng ticket theo mã, đọc kết quả của Ngọc Nguyên. Quay về KH001, lên lịch và hoàn tất **Khảo sát hài lòng** theo bước 5 của mục 4. |

**Kết thúc quay.** Từ KH001, hiển thị lịch sử chăm sóc sau bán và khảo sát, mở lại đơn xác nhận và ticket đã đóng. Đối chiếu khách và mã đơn trên ticket để thấy toàn bộ ca đã được thực hiện trên cùng hồ sơ.

## Chuẩn bị dữ liệu cho các bài cá nhân

Các bước dưới đây thực hiện trước khi quay, bằng tài khoản của người đang chuẩn bị. Ghi chú có tiền tố `DỮ LIỆU CHUẨN BỊ` để nhận diện hồ sơ dựng trên máy. Khi bắt đầu phần quay, kiểm tra người phụ trách của hồ sơ đầu vào theo mục tương ứng.

### A. Tạo cơ hội đầu vào cho Ngọc

1. Làm bước 1–4 của mục 1 với mã ca cá nhân. Khi tạo lead, chọn người đang chuẩn bị ở **Nhân viên sales**. Khi chuyển đổi, đặt **Nhân viên sales** của cơ hội là Ngọc, chọn **Team Bán hàng Online** và liên kết KH001.
2. Trên cơ hội, ghi nội bộ `DỮ LIỆU CHUẨN BỊ – Khách cần tư vấn và báo giá 2 SP001, nguồn Hotline.` Lưu và giữ tiêu đề cơ hội để tìm khi bắt đầu quay.

### B. Tạo đơn đầu vào cho Ngọc Nguyên hoặc Thanh Nguyên

1. Tạo một cơ hội theo mục A với mã ca của bài đang chuẩn bị.
2. Mở cơ hội, bấm **Báo giá mới**, thêm **SP001** số lượng **2**, kiểm tra khách KH001 và người bán Ngọc. Lưu, bấm **Xác nhận**, rồi ghi lại mã **Đơn bán hàng**. Trở lại cơ hội, bấm **Đạt**.
3. Mở **Liên hệ → KH001 → Bán hàng**. Tìm mã vừa ghi để kiểm tra đơn đã xuất hiện trên hồ sơ khách. Dùng lại đơn này cho các bước tiếp theo.

### C. Tạo ghi chú phản ánh đầu vào cho Ngọc Nguyên

1. Mở **Liên hệ → KH001**. Trong chatter, chọn **Ghi chú**.
2. Nhập `DỮ LIỆU CHUẨN BỊ – Khách phản ánh giao thiếu 1 SP001 của đơn [mã đơn]. Cần xác minh và phản hồi.` Bấm **Ghi nhận**. Kiểm tra mã trong ghi chú khớp với đơn đã tạo ở mục B.

### D. Tạo ticket đã đóng cho bài của Thanh Nguyên

1. Mở đúng đơn mục B, bấm **Tickets → Mới** và nhập các trường theo bước 1–2 của mục 3. Dùng tiêu đề có cùng mã ca với đơn. Kiểm tra Contact KH001 và đơn liên quan.
2. Chuyển giai đoạn theo bước 3 của mục 3. Nhập kết quả `Đã bổ sung 1 SP001. Khách xác nhận đã nhận đủ.` Lưu, chuyển **Đã giải quyết** rồi **Đóng yêu cầu**.
3. Chọn **Assigned user** là Thanh Nguyên và lưu. Ghi lại mã ticket. Khi quay bài cá nhân, thực hiện phần chăm sóc và khảo sát theo mục 4.

## Màn hình báo cáo để minh họa

- **CRM → Báo cáo → Quy trình**. Chọn **Cơ hội**, lọc **Ngày phân công** từ 01/06/2026 đến hết 30/11/2026 để đối chiếu kỳ dữ liệu mẫu. Có thể nhóm theo **Nguồn**, **Bộ phận sales** hoặc **Nhân viên sales**. Đếm **Đạt** và **Mất** riêng. Bộ dữ liệu ban đầu có 13 Đạt trên 25 cơ hội, kể cả 5 Mất được lưu trữ, tương ứng **52%**.
- **Bán hàng → Báo cáo → Bán hàng**. Lọc **Ngày đặt hàng** cùng kỳ, chọn **Đơn bán hàng** và nhóm theo tháng hoặc bộ phận sales. Doanh thu xác nhận của dữ liệu ban đầu là **58.765.000 VND**.
- **Helpdesk → Reporting → Tickets**. Mở Pivot hoặc Graph, nhóm theo **Category**, **Stage** hoặc **User**. Dùng **Ngày tiếp nhận** để chọn kỳ hoặc **Quá hạn** để kiểm tra khiếu nại còn mở. Đối chiếu số liệu chuẩn trước khi thêm hồ sơ demo hoặc loại trừ các ca demo bằng bộ lọc phù hợp.

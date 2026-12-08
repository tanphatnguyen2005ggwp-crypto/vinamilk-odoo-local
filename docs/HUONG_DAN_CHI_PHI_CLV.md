# Chi phí phục vụ và giá trị khách hàng

Tính năng được mở từ ứng dụng **Giá trị khách hàng** trên Odoo local. Nhân viên Sales và CSKH ghi nhận hoạt động được giao. Người có quyền **Quản lý chi phí và giá trị khách hàng** cấu hình đơn giá, lập kỳ phân tích và xem lợi nhuận theo khách. Bốn tài khoản quản trị MSSV có quyền này.

## 1. Hiểu các chỉ tiêu

| Chỉ tiêu | Cách tính và ý nghĩa |
| --- | --- |
| Doanh thu trong kỳ | Giá trị dòng sản phẩm sau giảm giá, chưa thuế của đơn đã xác nhận, theo ngày đơn và quy đổi về tiền công ty. |
| Giá vốn trong kỳ | Số lượng dòng bán nhân đơn giá vốn đã lưu cho dòng đó. Bộ nguồn dùng giá vốn sản phẩm trong workbook, được ghi nhận là ước tính. |
| Chi phí phục vụ | Tổng các khoản phục vụ đã hoàn thành, thuộc khách và ngày nằm trong kỳ. |
| Đóng góp ròng trong kỳ | Doanh thu trừ giá vốn ước tính và toàn bộ chi phí phục vụ trong kỳ. Giá trị âm thể hiện khách có chi phí vượt đóng góp từ bán hàng. |
| Chi phí phục vụ/đơn | Chi phí phục vụ chia cho số mã đơn đã xác nhận trong kỳ, khi có đơn. |
| Chỉ số ròng theo workbook | Doanh thu trừ chi phí phục vụ, theo định nghĩa của workbook nguồn. |
| CLV dự kiến | Tổng đóng góp tương lai theo kỳ hạn, giả định duy trì khách và tỷ lệ chiết khấu của kỳ phân tích. |

Doanh thu đơn xác nhận chưa thể hiện số tiền đã thu. Giá vốn lưu từ giá sản phẩm cần được hiểu theo nguồn và phương pháp đã công bố. Đóng góp ròng trên báo cáo phục vụ quản trị theo các thành phần đã ghi nhận.

## 2. Dữ liệu lịch sử đã chuyển

Các hoạt động CSKH có mã nguồn CS001–CS036 được đưa vào danh sách **Chi phí phục vụ** ở trạng thái **Đã hoàn thành**, giữ khách, loại hoạt động, ngày, người thực hiện, số phút, ghi chú và tổng tiền nguồn.

| Mốc đối soát từ 01/06/2026 đến 30/11/2026 | Giá trị |
| --- | ---: |
| Hoạt động CSKH | 36 |
| Số phút phục vụ | 453 |
| Tổng chi phí phục vụ nguồn | 1.212.000 VND |
| Doanh thu đơn xác nhận | 58.765.000 VND |
| Giá vốn ước tính từ giá sản phẩm nguồn | 43.136.000 VND |
| Đóng góp sau chi phí phục vụ | 14.417.000 VND |
| Chỉ số ròng theo workbook | 57.553.000 VND |

Các khoản lịch sử dùng cách tính **Tổng chi phí đã ghi nhận từ nguồn**. Ghi chú nguồn có cả cuộc gọi, quà tặng, mã ưu đãi và giao hàng, trong khi nguồn chưa tách thành phần chi phí. Vì vậy tổng tiền lịch sử được giữ nguyên. Số phút lịch sử vẫn phục vụ thống kê. Các khoản này được khóa để giữ dấu đối soát.

Đơn và ticket được liên kết khi ghi chú nguồn nêu rõ mã và khớp khách hàng. Trường liên kết có thể để trống khi nguồn chỉ mô tả hoạt động chung.

## 3. Xác nhận đơn giá trước khi ghi nhận mới

Thực hiện bằng tài khoản quản trị MSSV hoặc tài khoản quản lý chi phí.

1. Mở **Giá trị khách hàng → Đơn giá phục vụ**.
2. Mở chính sách **Đơn giá minh họa · Cần doanh nghiệp xác nhận**. Chính sách ban đầu có quỹ chi phí 12.000.000 VND và công suất thực tế 12.000 phút, tương ứng 1.000 VND/phút.
3. Xác định quỹ chi phí cần phân bổ và số phút công suất thực tế trên cùng cơ sở thời gian. Quỹ có thể gồm nhân sự và nguồn lực phục vụ đã thống nhất. Công suất cần phản ánh thời gian thực tế dành cho việc phục vụ.
4. Sửa tên chính sách, quỹ chi phí và công suất theo số liệu doanh nghiệp, rồi lưu. Odoo tính lại đơn giá mỗi phút.

Chính sách minh họa dùng để thực hành. Quản lý cần xác nhận số liệu trước khi áp dụng cho vận hành. Khoản đã hoàn thành giữ đơn giá tại thời điểm chốt. Thay đổi chính sách được sử dụng cho các lần hoàn thành tiếp theo.

## 4. Ghi nhận một hoạt động phục vụ mới

Có thể thực hiện bằng tài khoản CSKH như `nguyen.cskh` hoặc nhân viên Sales được giao hoạt động. Tài khoản quản trị MSSV có thể kiểm tra toàn bộ khoản trong phạm vi công ty.

1. Mở **Giá trị khách hàng → Chi phí phục vụ** và bấm **Mới**. Nếu danh sách đang lọc **Đã hoàn thành**, bản nháp mới sẽ xuất hiện sau khi lưu bằng bộ lọc **Cần hoàn thành**.
2. Nhập nội dung công việc, ngày thực hiện, khách hàng, loại hoạt động và người thực hiện. Chọn đơn hoặc ticket liên quan nếu hoạt động phục vụ hồ sơ cụ thể. Khách và công ty phải khớp với chứng từ liên kết.
3. Dùng cách tính **ABC theo thời gian và chi phí trực tiếp**. Nhập số phút thực hiện và chọn đơn giá đã được phê duyệt cho công ty.
4. Ghi **Chi phí trực tiếp** cho khoản phát sinh ngoài quỹ đã phân bổ, chẳng hạn cước gọi hoặc vật tư thực tế. Ghi **Chi phí bù đắp** cho khoản giao bổ sung, quà hoặc bồi hoàn cần quy cho hoạt động này. Điền căn cứ trong phần nội dung.
5. Lưu và bấm **Hoàn thành**. Odoo lưu đơn giá phút được sử dụng và tính tổng chi phí.

Ví dụ với đơn giá minh họa, 15 phút phục vụ, 5.000 VND chi phí trực tiếp và 10.000 VND bù đắp tạo tổng chi phí 30.000 VND.

Mỗi khoản chi cần được ghi nhận một lần. Khi quỹ đơn giá đã bao gồm một loại chi phí, phần chi phí trực tiếp chỉ ghi phần phát sinh ngoài quỹ đó. Nếu một hoạt động có nhiều đợt bù đắp thực tế, ghi các khoản bổ sung cùng đơn hoặc ticket và nêu rõ đợt để đối chiếu.

Nhân viên sửa thông tin khi khoản còn nháp. Khoản đã hoàn thành giữ dữ liệu đã chốt. Khi cần sửa khoản nhập thủ công, người quản lý dùng **Đưa về nháp**, sửa và hoàn thành lại. Hành động **Hủy** loại khoản nháp khỏi các kết quả đã hoàn thành.

## 5. Lập kỳ phân tích

Thực hiện bằng tài khoản có quyền quản lý chi phí.

1. Mở **Giá trị khách hàng → Kỳ phân tích**, bấm **Mới**.
2. Nhập tên và công ty. Chọn **Từ ngày**, **Đến hết ngày** để xác định dữ liệu đã phát sinh. Có thể chọn một số khách hoặc để trống để phân tích toàn bộ phạm vi khách.
3. Chọn số tháng dự báo, tỷ lệ duy trì khách mỗi tháng và tỷ lệ chiết khấu năm. Mặc định dùng 12 tháng, 95% duy trì/tháng và 10% chiết khấu/năm. Đây là các giả định mô phỏng có thể chỉnh.
4. Bấm **Tính phân tích**. Kiểm tra các tổng doanh thu, giá vốn, chi phí phục vụ, đóng góp và CLV dự kiến.
5. Mở tab **Nguồn và phương pháp** để xem cách tính, kỳ quan sát, giả định và nguồn giá vốn.
6. Mở một dòng khách hàng để đọc chi tiết. Dùng **Đơn trong kỳ** và **Chi phí trong kỳ** để mở các hồ sơ cấu thành số liệu.

Mỗi kỳ phân tích lưu kết quả tại lần tính. Khi có hoạt động mới hoàn thành hoặc dữ liệu kỳ được cập nhật, dùng **Điều chỉnh và tính lại** rồi **Tính phân tích** để làm mới kết quả. Có thể lập một kỳ khác để so sánh các giả định mà vẫn giữ kết quả kỳ trước.

## 6. Đọc CLV dự kiến

Trong ứng dụng, **CLV dự kiến trong kỳ hạn** là một kịch bản giá trị đóng góp tương lai có giới hạn thời gian. Mô hình sử dụng mức đóng góp bình quân mỗi tháng của kỳ quan sát làm cơ sở. Với tháng tương lai thứ m, đóng góp kỳ vọng được nhân tỷ lệ duy trì khách lũy kế và chiết khấu theo số tháng. Số tháng quan sát tính theo tỷ phần ngày của từng tháng, nên kỳ 01/06–30/11/2026 có đúng sáu tháng.

```text
Đóng góp bình quân tháng = Đóng góp ròng trong kỳ / Số tháng quan sát

Đóng góp quy về hiện tại của tháng m
  = Đóng góp bình quân tháng × Tỷ lệ duy trì tháng ^ m
    / (1 + Tỷ lệ chiết khấu năm) ^ (m / 12)

CLV dự kiến = Tổng các tháng trong kỳ hạn dự báo
```

Theo dõi cả trạng thái dự báo và lý do. Khách chưa có đơn xác nhận được hiển thị là thiếu lịch sử để dự báo. Giá trị đóng góp âm được giữ để thể hiện chi phí cao hơn giá trị bán hàng quan sát được. Khi điều chỉnh tỷ lệ duy trì, chiết khấu hoặc kỳ hạn, tính lại kỳ phân tích để xem ảnh hưởng.

Hoạt động bán lẻ có quan hệ khách hàng phi hợp đồng. Việc ngừng mua trong một kỳ chưa xác định khách đã rời bỏ. Tỷ lệ duy trì trong phiên bản này là giả định nhập tay, với mức đóng góp bình quân và tỷ lệ duy trì ổn định trong các tháng dự báo. Kịch bản hỗ trợ so sánh tác động của giả định trong kỳ hạn được chọn. Muốn sử dụng cho quyết định đầu tư giữ chân khách, cần hiệu chỉnh bằng lịch sử mua dài hơn, mùa vụ, nhóm khách và kiểm chứng kết quả dự báo.

## 7. Xem báo cáo và hồ sơ khách

- Từ một kỳ đã tính, bấm **Xem báo cáo**. Danh sách, Pivot và Graph được mở cho đúng kỳ đó. Có thể tìm khách có **Đóng góp âm** hoặc **Thiếu lịch sử dự báo**.
- Trong Pivot, nhóm theo khách và chọn các chỉ tiêu cộng được như doanh thu, chi phí phục vụ, đóng góp hoặc CLV dự kiến. Mỗi dòng đại diện một khách trong kỳ phân tích đang mở.
- Từ **Chi phí phục vụ**, dùng Pivot hoặc Graph để xem chi phí theo loại hoạt động, người thực hiện hoặc tháng. Giữ bộ lọc **Đã hoàn thành** khi đối chiếu với báo cáo tài chính khách hàng.
- Mở **Liên hệ**, tìm khách như KH001 và chọn tab **Giá trị khách hàng**. Tab hiển thị kỳ đã tính gần nhất cùng các chỉ số của khách. Dùng nút **Giá trị khách hàng** để xem hoặc lập phân tích và **Chi phí phục vụ** để mở các khoản liên quan.

Khi trình bày số liệu, nêu ngày đầu/cuối kỳ, nguồn giá vốn và giả định CLV đang dùng. Đơn chưa xác nhận, đơn hủy và khoản phục vụ chưa hoàn thành nằm ngoài số liệu thực hiện.

## 8. Bài thực hành một người trên máy local

Bài thực hành dùng một người lần lượt đăng nhập tài khoản CSKH và tài khoản quản trị. Mã ca **DEMO-CHI-PHI-01** giúp tìm lại khoản mới. Tăng số cuối khi thực hành lại để tránh tạo nhầm một khoản hai lần.

### Chuẩn bị trước khi quay

1. Đăng nhập tài khoản quản trị MSSV của người thực hiện. Mở **Giá trị khách hàng → Kỳ phân tích** và tìm kỳ đối soát từ **01/06/2026 đến 30/11/2026**. Ghi lại tên kỳ và tổng chi phí 1.212.000 VND, đóng góp ròng ước tính 14.417.000 VND.
2. Mở **Đơn giá phục vụ**, kiểm tra chính sách minh họa còn ở mức **1.000 VND/phút**. Nếu doanh nghiệp đã thay đổi chính sách, ghi lại đơn giá hiện tại và tính số tiền dự kiến theo đơn giá đó.
3. Đăng xuất rồi đăng nhập **`nguyen.cskh`**. Mở **Helpdesk → Tickets → All Tickets**, tìm khiếu nại gốc **KN001**. Ghi lại **Contact** và mã trong trường **Đơn hàng** trên chính ticket. Nếu KN001 đã được thay đổi trên máy đang dùng, chọn một ticket khác có đủ khách và đơn, rồi dùng đúng hai giá trị hiển thị.
4. Giữ ticket ở trạng thái hiện có. Bài này ghi nhận công việc đối chiếu hồ sơ và chi phí phục vụ vào một khoản mới. Mở ứng dụng **Giá trị khách hàng**, sẵn sàng tạo khoản.

### Đoạn quay ghi nhận chi phí bằng nhân viên CSKH

1. Bắt đầu quay ở phiên **`nguyen.cskh`**, hiển thị tài khoản đang đăng nhập và ticket đã chọn. Trình bày khách, đơn liên quan và công việc đối chiếu cần ghi nhận.
2. Mở **Giá trị khách hàng → Chi phí phục vụ → Mới**. Đặt tên **DEMO-CHI-PHI-01 – Đối chiếu hồ sơ và chăm sóc khách**. Chọn ngày đang thực hiện, khách, đơn và ticket đã ghi ở phần chuẩn bị. Giữ **Người thực hiện** là `nguyen.cskh` và chọn loại hoạt động phù hợp.
3. Chọn **ABC theo thời gian và chi phí trực tiếp**, nhập **15 phút**, chọn chính sách **1.000 VND/phút**, nhập **5.000 VND Chi phí trực tiếp** và **10.000 VND Chi phí bù đắp**.
4. Trong **Nội dung và căn cứ chi phí**, ghi **Dữ liệu thực hành. Đối chiếu đơn theo ticket đã chọn, 15 phút xử lý; 5.000 VND phát sinh trực tiếp và 10.000 VND bù đắp mô phỏng.** Lưu và bấm **Hoàn thành**.
5. Hiển thị tổng **30.000 VND**, đơn giá đã chốt, người thực hiện, khách và các chứng từ liên kết. Nếu dùng đơn giá khác 1.000 VND/phút, tổng phải bằng **15 × đơn giá hiện tại + 15.000 VND**.

### Đoạn quay phân tích bằng quản trị viên

1. Tạm dừng ghi ở bước nhập mật khẩu. Đăng xuất tài khoản CSKH và đăng nhập tài khoản quản trị MSSV. Tiếp tục quay khi đã hiển thị đúng người dùng.
2. Mở lại kỳ đối soát **01/06–30/11/2026** để xác nhận nó vẫn thể hiện dữ liệu nguồn. Khoản mới dùng ngày thực hành sẽ được xem trong một kỳ phù hợp với ngày đó.
3. Tạo kỳ **DEMO-CHI-PHI-01 – Chi phí phát sinh mới**, chọn từ ngày đầu tháng đang thực hành đến ngày vừa ghi khoản, rồi chọn đúng khách vừa phục vụ. Ví dụ khi thực hành ngày **07/12/2026**, dùng **01/12/2026–07/12/2026**.
4. Bấm **Tính phân tích**. Nếu tháng này chỉ có khoản demo và chưa có đơn xác nhận của khách, chi phí phục vụ là **30.000 VND**, đóng góp là **−30.000 VND** và trạng thái dự báo thể hiện thiếu lịch sử. Đây là kết quả phù hợp với phạm vi tháng đã chọn.
5. Bấm **Xem báo cáo**, mở dòng khách và bấm **Chi phí trong kỳ**. Hiển thị khoản mang mã ca cùng người thực hiện `nguyen.cskh` để chứng minh số liệu truy được về hồ sơ chi tiết.
6. Khi cần minh họa CLV cùng lịch sử bán hàng, tạo thêm kỳ **DEMO-CHI-PHI-01 – Lịch sử và kỳ hiện tại**, chọn từ **01/06/2026** đến ngày thực hành và cùng khách. Bấm **Tính phân tích**, xem các đơn xác nhận cùng khoản phục vụ mới. Giải thích cả số tháng quan sát và các giả định dự báo khi trình bày thay đổi của CLV.

Kết thúc ở dòng khách có các chỉ tiêu và hai nút mở đơn, chi phí. Mọi thao tác của bài thực hành được thực hiện trên UI của bản Odoo local đang dùng.

## 9. Cơ sở phương pháp

Đơn giá ABC theo thời gian được tính từ chi phí nguồn lực cung cấp chia cho công suất thực tế, rồi phân bổ theo thời gian hoạt động. Việc dùng công suất thực tế giúp nhìn rõ phần nguồn lực sử dụng cho khách hàng. Tham khảo Kaplan và Anderson, *Time-Driven Activity-Based Costing*, Harvard Business School Working Paper 04-045. [Nguồn phương pháp TDABC](https://www.hbs.edu/ris/download.aspx?name=04-045.pdf)

Kỳ hạn, điểm bắt đầu dự báo, định nghĩa duy trì khách và bối cảnh hợp đồng ảnh hưởng trực tiếp tới cách diễn giải giá trị khách hàng. Phần CLV trong ứng dụng được trình bày như kịch bản đóng góp chiết khấu theo kỳ hạn và giả định đã chọn. Tham khảo Fader và Hardie, *What’s Wrong With This CLV Formula?* [Nguồn lưu ý khi diễn giải CLV](https://www.brucehardie.com/notes/033/what_is_wrong_with_this_CLV_formula.pdf)

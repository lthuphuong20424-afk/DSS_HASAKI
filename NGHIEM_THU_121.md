# Hasaki DSS 1.2.1 · Phiếu kiểm tra nghiệm thu

Bản cập nhật ngày 28/12/2026 dùng cho Hasaki DSS V1.2 trên Windows. Phiên bản mô hình vẫn là V3.1.0. Đây là ứng viên để kiểm thử và ký xác nhận nghiệp vụ.

## Cập nhật bằng Terminal PowerShell trong VS Code

Mở Docker Desktop và lưu công việc. Đặt tệp CapNhat-Hasaki-1.2.1.ps1 trong thư mục Downloads. Dùng cùng cửa sổ PowerShell để chạy từng phần bên dưới.

~~~powershell
Set-Location -LiteralPath 'D:\HASAKI_DSS_V1.2'
$update = Join-Path $HOME 'Downloads\CapNhat-Hasaki-1.2.1.ps1'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File $update -Root $PWD.Path -ChiKiemTra
~~~

Nếu phần kiểm tra xác nhận đúng dự án và số tệp, thực hiện cập nhật. Lệnh chỉ dùng tùy chọn chạy script trong tiến trình hiện tại. Có thể cần Internet khi Docker dựng lại ứng dụng.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File $update -Root $PWD.Path
~~~

Chờ dòng ĐÃ CẬP NHẬT V1.2.1. Mở http://localhost:5174 và nhấn Ctrl + F5. Nếu đã đổi cổng, dùng địa chỉ mà Terminal in ra. Lần sau khởi động bằng .\CHAY_HASAKI.cmd và sao chép mật khẩu khởi tạo bằng .\TAI_KHOAN.cmd. Khi đã đổi mật khẩu thì dùng mật khẩu mới. Kiểm tra nhanh ở cổng mặc định bằng lệnh sau.

~~~powershell
Invoke-RestMethod -Uri 'http://localhost:8001/health'
~~~

Kết quả cần có status bằng ok và version bằng 1.2.1. Giữ thư mục HASAKI_BACKUP_v121-… nằm cạnh thư mục dự án. Thư mục source chứa các tệp cũ đã thay, tep-moi.txt liệt kê tệp mới, hasaki-before.dump chứa bản sao PostgreSQL, doi-chieu.txt ghi phiên bản và số dòng. Không gửi thư mục backup hay .env.v12 cho người khác.

Nếu muốn xem mã trước khi cài, xuất các thay đổi vào một thư mục mới. Các tệp quản lý dạng Markdown trong bản xuất chỉ chứa phần ghi bổ sung.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File $update -XuatMa "$HOME\Downloads\Hasaki-121-source"
~~~

Nếu bộ cài báo tệp đã sửa riêng, đối chiếu các tệp đó với thư mục xuất trước khi tích hợp. Nếu Docker báo lỗi, giữ thông báo đầu tiên và toàn bộ bản sao. Khi lỗi do thiếu kết nối hoặc Docker Desktop chưa sẵn sàng, xử lý rồi chạy lại lệnh cập nhật. Bản sao đầu tiên trước nâng cấp cần được giữ riêng. Tuyệt đối tránh xóa volume, xóa .env.v12 hoặc khôi phục đè lên CSDL đang chạy. Migration chỉ bổ sung trường, cho phép để trống mã sản phẩm của đánh giá mới và bổ sung ràng buộc liên kết. Không tự hạ phiên bản sau khi đã có hồ sơ mới.

## Kịch bản kiểm tra tại máy nhận

Đăng nhập hai cửa sổ riêng, chẳng hạn Chrome thường và ẩn danh. Dùng tài khoản Danh mục cat_manager và Marketing mkt_manager. Ca thử có lưu quyết định nên ưu tiên một bản sao thử nghiệm. Khi cần kiểm tra trên bản vận hành, dùng tiền tố UAT cho tên danh sách và lưu trữ hồ sơ sau khi kết thúc. Ứng dụng chỉ ghi nhận đề xuất.

| Bước | Thao tác và dữ liệu thử | Kết quả cần thấy |
|---|---|---|
| 1 | Danh mục mở Danh sách đề xuất, điền tên “UAT 01 – Chống nắng” rồi bấm Tạo | Nháp chưa có SKU sẽ chưa hiện nút chia sẻ |
| 2 | Thử thêm 422447916. Sau đó thêm lần lượt 223600010 và 422217969 | Mã đầu hết hàng bị chặn. Danh sách có Senka và Torriden, đúng hai dòng |
| 3 | Chọn người nhận mkt_manager và bấm Chia sẻ với Marketing | Nếu chỉ có một Marketing thì hệ thống điền sẵn. Sau khi chia sẻ, khóa thêm và xóa dòng |
| 4 | Marketing mở cùng danh sách, bấm Bắt đầu rà soát. Ở phần trao đổi chọn Hỏi SKU 422217969, nhập “Có giá gốc chưa?” rồi bấm Ghi câu hỏi và Yêu cầu bổ sung | Câu hỏi gắn đúng SKU. Không có câu hỏi thì chưa được yêu cầu bổ sung |
| 5 | Danh mục bấm Tải lại. Thử gửi bình luận chung. Sau đó chọn Trả lời SKU 422217969, ghi “Chưa có giá gốc, tạm giữ.” rồi bấm Gửi phản hồi và Gửi lại Marketing | Chỉ phản hồi đúng SKU mới giải quyết câu hỏi. Nếu hỏi hai SKU, phải trả lời đủ cả hai |
| 6 | Marketing bấm Tải lại, chọn Chốt quyết định của Senka. Chọn Ưu đãi 044 · Tặng quà và giảm giá từ 30% thuộc Chăm sóc da mặt. Sau đó chọn Đã chọn, ghi “Kiểm tra ngân sách quà tặng” và lưu | Nhóm ưu tiên, chỉ ghi một lần. Đặt trạng thái sau khi chọn ưu đãi vì thay ưu đãi sẽ đưa trạng thái về Tạm giữ |
| 7 | Torriden chọn cùng ưu đãi 044, trạng thái Tạm giữ, lý do “Thiếu giá gốc” | Nhóm Thiếu dữ liệu, không thể Đã chọn. Khi hai dòng có kết quả cuối, bấm Hoàn tất, rồi Lưu trữ |
| 8 | Mở Lịch sử và báo cáo, lần lượt lọc hai SKU rồi xuất CSV | Khớp tên, giá, điểm, người lưu, lý do, luật, đợt, phiên bản và cảnh báo. Chốt ngoài màn Khuyến mãi là quyết định độc lập |
| 9 | Marketing mở So sánh kịch bản. Nhập 223600010 và chỉ đổi Ưu đãi giới hạn thành Không | Tiến độ 4% được bỏ. Điểm trực tiếp đổi từ xấp xỉ 57,58 xuống 3,12 trên 100. Thử riêng đổi giá bán thành 180000, giữ giá gốc 225000, mức giảm còn 20% và điểm xấp xỉ 29,26 |
| 10 | Danh mục chọn Đánh giá sản phẩm mới. Nhập “Kem dưỡng thử nghiệm 50 ml”, Chăm sóc da mặt, giá bán 180000, giá gốc 250000, còn hàng, có quà, bán theo bộ chọn Không và tắt các ưu đãi khác | Hệ thống tính 28%, điểm xấp xỉ 3,12. Chưa có nhãn bán chạy. Mỗi kết quả cho phép chọn ưu đãi, ghi lý do rồi lưu |
| 11 | Lưu kết quả ở cả bước 9 và 10 với Ưu đãi 043 và Tạm giữ. Xem lịch sử, mở Xem căn cứ, xuất báo cáo | Có mã kịch bản hoặc mã đánh giá riêng, dữ liệu đầu vào và điểm. Sản phẩm mới chưa có SKU vẫn lưu được |
| 12 | Kiểm tra lại ảnh một SKU trước đây đã có ảnh, đăng nhập Admin và mở lịch sử | Ảnh cục bộ vẫn dùng bảng tra gốc. Admin xem báo cáo, không thể chốt hoặc xuất CSV nghiệp vụ |

Điểm trên màn hình có thể làm tròn một chữ số thập phân. Điểm trong danh mục của Senka là 61,1/100 theo đánh giá chéo trên TRAIN. Mức 57,58/100 là mốc tính trực tiếp bằng mô hình cuối trong So sánh kịch bản. Khi đánh giá thay đổi, so sánh hai phía của cùng một kịch bản.

## Những quy tắc cần xác nhận khi ký

- Với mục tiêu chọn ưu đãi, chỉ nhóm Ưu tiên xem xét được ghi Đã chọn. Luật phải thỏa điều kiện hàng, chất lượng, dữ liệu, Confidence dương và Lift lớn hơn 1 ở cả TRAIN lẫn TEST. Các luật còn lại vẫn có thể tra cứu. Mức liên hệ thống kê không bảo đảm tăng doanh số.
- Chủ danh sách và Marketing được giao có thể ghi quyết định khi đang rà soát và không còn câu hỏi. Câu hỏi và phản hồi theo SKU, theo vòng. Từ chối và Tạm giữ đều là kết quả cuối. Đã chốt thì giữ lịch sử, cần phương án khác thì tạo đợt rà soát mới.
- Hồ sơ cũ thiếu người nhận có thể được chủ danh sách giao lại. Trường hợp Cần bổ sung chưa có câu hỏi, Marketing ghi lại câu hỏi theo SKU. Tên và ngành lịch sử trước nâng cấp chỉ có thể khôi phục theo dữ liệu còn lưu lúc chuyển đổi.
- Hai màn phân tích lưu quyết định theo ID của kết quả, do chính người phân tích thực hiện. Kịch bản tạo trước nâng cấp thiếu căn cứ thì chạy lại. Chỉ chấp nhận đợt mới phù hợp gói mô hình đã triển khai. Đổi mô hình cần quy trình triển khai riêng.
- API cũ giữ tên ngành tương thích tại một số trường category_name. Giao diện và CSV dùng tên nghiệp vụ theo bảng ánh xạ. Màn chọn ưu đãi dùng view=promotion. Truy vấn engine cũ mặc định view=eligibility cho đối chiếu CP-20, số nhóm có thể khác. Khi lưu, máy chủ kiểm tra lại nhóm theo mục tiêu chọn ưu đãi.

## Kết quả kiểm tra kỹ thuật

| Phạm vi | Kết quả trên bản thử riêng |
|---|---|
| Hồi quy | 83 bài của bản gốc chạy đạt trước sửa. Bộ mới 102 bài đạt, gồm 19 ca bổ sung. Các ca cũ có thay đổi quy tắc được cập nhật bước vào rà soát, số phiên bản và kết quả tạm giữ, dữ liệu thử nhập đợt dùng hai SKU thực thay tệp giả |
| Dữ liệu | 6.953 SKU, 55 luật. Trong 1.076 SKU tiềm năng, số có luật đứng đầu ưu tiên với Lift TRAIN dưới 1 giảm từ 260 xuống 0. Toàn bộ 1.459 SKU hết hàng bị chặn đẩy bán |
| Tái lập mô hình | Cả hai tầng phân cụm khớp 6.953 SKU. Cả 1.397 điểm TEST có sai lệch tối đa 0,00005. Trên TRAIN, điểm đánh giá chéo và điểm trực tiếp khác nhau ở 4.766/5.556 trường hợp theo ngưỡng 0,0001 |
| PostgreSQL 16.2 | Thử cài trống và nạp lặp. Phục hồi bản dump thử ở 0003, bổ sung hồ sơ mẫu, sao lưu rồi nâng lên 0004_review, chạy lại migration. Lịch sử, loại quyết định, tên và giá mẫu được giữ. Chặn hai lần chốt đồng thời, chặn đổi đợt thiếu điểm, kiểm tra đổi tên và giá rồi khôi phục |
| Trình duyệt | Chromium kết nối FastAPI và PostgreSQL thật trên máy thử. Đã chạy ba vai trò, luồng hai phiên, màn hình di động, kiểm tra CSV, phân trang và liên kết kết quả. Đã biên dịch TypeScript, Vite và kiểm tra mã frontend |
| Phần cần xác nhận | PowerShell 7.4.19 đã kiểm tra mã, bản sao tệp và quá trình cập nhật bằng lệnh Docker giả lập. Chưa thực thi trên Docker Desktop và Windows PowerShell 5.1 của máy nhận. Máy thử dùng Python 3.12, khác Python 3.11.7 của Dockerfile. Chưa kiểm tra toàn bộ ảnh riêng trên ổ D. Backend thử chạy trực tiếp thay cho môi trường Docker |

Khi ký nghiệm thu, ghi tên người kiểm thử, ngày, mã danh sách UAT, mã hai lần phân tích và kết quả từng ca. Bản này chưa có xác nhận của người dùng cuối.

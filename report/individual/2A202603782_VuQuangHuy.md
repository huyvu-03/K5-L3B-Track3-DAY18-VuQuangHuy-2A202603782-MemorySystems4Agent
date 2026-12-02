# Báo cáo cá nhân — Day18 Track3: Memory Systems for AI Agent

## Thông tin và cách tái hiện

- Họ và tên: Vũ Quang Huy
- MSSV: 2A202603782
- Link repo: [huyvu-03/K5-L3B-Track3-DAY18-VuQuangHuy-2A202603782-MemorySystems4Agent](https://github.com/huyvu-03/K5-L3B-Track3-DAY18-VuQuangHuy-2A202603782-MemorySystems4Agent)
- Commit hiện tại: `fab9df1fdb1654067011e421e7fe56078792d5dc`. Cập nhật mã commit sau khi chạy kiểm thử và benchmark trên bản nộp.
- Môi trường: Python 3.15.2 trong `.venv`, Windows (build 26300), PowerShell.

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r lab/config/requirements.txt
python lab/tools/check_frozen.py
python lab/tools/test_lab.py lab/tests/autograder -q
python lab/tools/test_lab.py lab/tests/student -q
python lab/src/benchmark.py
```

## Thiết kế CP1–CP3

### CP1 — Hồ sơ người dùng và nén lịch sử

- [`estimate_tokens`](../../lab/src/memory_store.py) bỏ khoảng trắng ở hai đầu, ước lượng một token cho mỗi bốn ký tự và làm tròn lên. Chuỗi rỗng có 0 token.
- [`UserProfileStore`](../../lab/src/memory_store.py) lưu Markdown UTF-8 ở `<root_dir>/<SHA-256 của user_id>/User.md`. Tên thư mục chỉ gồm ký tự hex và phương thức kiểm tra đường dẫn đã phân giải để tránh chuyển hướng qua liên kết tượng trưng. Ghi hồ sơ qua tệp tạm cùng thư mục rồi thay thế tệp đích. Sửa văn bản chỉ thay lần xuất hiện đầu tiên, còn kích thước được đo theo byte.
- [`extract_profile_updates`](../../lab/src/memory_store.py) tách câu tiếng Việt và trả về các trường có giá trị được nhận diện. Giá trị mới thay giá trị trước đó của cùng trường. Ví dụ, câu đính chính chuyển từ Đà Nẵng sang Huế trả về nơi ở là Huế. Bộ lọc bỏ qua câu hỏi và các mệnh đề có dấu hiệu đùa hoặc chỉ nhắc đến nơi đi họp. Các mẫu cố định có thể bỏ sót cách diễn đạt chưa hỗ trợ.
- [`CompactMemoryManager`](../../lab/src/memory_store.py) giữ tin nhắn gần đây, bản tóm tắt và bộ đếm riêng cho mỗi thread. Khi tổng token ước lượng của tin nhắn và bản tóm tắt vượt ngưỡng, phần cũ được gộp vào bản tóm tắt và các tin nhắn gần nhất được giữ nguyên. Bản tóm tắt ưu tiên dữ kiện ổn định và giữ một số đoạn trích ngắn, nên có thể mất chi tiết của các lượt cũ.

Kiểm tra CP1 có **11 test đạt** và `check_frozen.py` xác nhận **39/39** tệp được bảo vệ khớp checksum. Khi đưa trực tiếp 16 lượt người dùng của bộ Long-Context vào trình quản lý bộ nhớ với ngưỡng 600 token và giữ 4 tin nhắn gần nhất, hệ thống nén 12 lần. Bản tóm tắt còn **58 token ước lượng** so với **1.778 token ước lượng** của phần lịch sử được thay thế. Bốn tin nhắn cuối được giữ nguyên. Phép đo này kiểm tra riêng lớp nén lịch sử. Benchmark hai agent sẽ được ghi ở CP4.

### CP2 — Baseline nhớ trong một thread

[`BaselineAgent`](../../lab/src/agent_baseline.py) giữ toàn bộ lượt người dùng và trợ lý trong `SessionState` trên RAM, theo `thread_id`. Khi nhận câu hỏi truy hồi, agent nhận diện trường thông tin theo từ khóa rồi dùng `extract_profile_updates` trên các lượt người dùng trước đó trong cùng thread. Giá trị mới nhất của mỗi trường được ưu tiên. Thread mới bắt đầu với lịch sử rỗng, kể cả khi cùng người dùng mở thread. Baseline không tạo `User.md` và số lần nén bằng 0.

Mỗi lượt, `token_usage` cộng token ước lượng của tin nhắn người dùng và câu trả lời mới. `prompt_token_usage` cộng token ước lượng của toàn bộ lịch sử đã có và tin nhắn người dùng hiện tại đúng một lần, trước khi thêm câu trả lời. Cả hai bộ đếm trả 0 cho thread chưa có lượt. Chế độ offline chạy theo quy tắc cố định, nên kết quả truy hồi phụ thuộc vào từ khóa và mẫu trích xuất dữ kiện.

Chạy autograder với bộ lọc `cp1 or cp2` cho kết quả **13 test đạt**, gồm 2 test CP2 về truy hồi trong cùng thread, thread mới và cách đếm token. `check_frozen.py` xác nhận **39/39** tệp khớp checksum.

### CP3 — Advanced nhớ qua phiên

[`AdvancedAgent`](../../lab/src/agent_advanced.py) ghi dữ kiện ổn định vào `User.md` theo dạng `trường: giá trị`. Khi đính chính, giá trị mới thay dòng của trường tương ứng. Lịch sử gần đây và bản tóm tắt nằm trong RAM, được tách theo cặp người dùng và thread. Khi truy hồi, agent đọc dữ kiện từ bản tóm tắt và tin nhắn gần đây, sau đó ưu tiên hồ sơ trên đĩa nếu có xung đột. Nhờ vậy, instance mới có thể truy hồi dữ kiện trong thread mới.

Sau khi thêm tin nhắn người dùng và trước khi thêm câu trả lời, agent cộng token ước lượng của hồ sơ, bản tóm tắt và các tin nhắn đang giữ. Agent giữ ít nhất một tin nhắn nguyên văn để tin nhắn người dùng hiện tại có mặt trong prompt đúng một lần. Bộ đếm token của lượt chỉ cộng tin nhắn người dùng và câu trả lời. Các phương thức thống kê nhận `thread_id` nên cộng số liệu nếu nhiều người dùng đặt cùng tên thread.

Autograder ghi nhận **19 test đạt** cho CP1–CP3, gồm 6 test CP3. Các test CP3 kiểm tra truy hồi sau khi tạo lại instance, đính chính và nhiễu, tách người dùng, số token phải xử lý khi hội thoại dài, và cách tính token của hồ sơ và lượt hội thoại.

## Hai bảng benchmark CP4

### Standard

| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 3204 | 14421 | 0.0000 | 0.0000 | 0 | 0 |
| Advanced | 3309 | 19658 | 0.8214 | 4.4905 | 206 | 0 |

### Long-Context Stress

| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 2699 | 22198 | 0.0000 | 0.0000 | 0 | 0 |
| Advanced | 2731 | 7600 | 1.0000 | 5.0000 | 217 | 7 |

Mỗi agent bắt đầu mỗi bộ dữ liệu với instance offline và thư mục trạng thái tạm riêng. Sau mỗi hội thoại, từng câu hỏi recall được gửi vào một thread mới, giữ nguyên ID người dùng. Tổng token của lượt, tổng token prompt và số lần nén gồm cả các thread hội thoại lẫn recall. Tăng trưởng bộ nhớ là tổng chênh lệch kích thước hồ sơ theo byte trên các người dùng phân biệt.

Recall so khớp chuỗi con sau khi chuẩn hóa NFC và dùng `casefold()`. Mỗi câu nhận 1 điểm nếu có đủ dữ kiện, 0,5 nếu có một phần và 0 nếu không khớp hoặc danh sách kỳ vọng rỗng. Quality bằng 0 khi không có dữ kiện khớp. Trong các trường hợp còn lại, quality bằng `4 × (số dữ kiện khớp / số dữ kiện kỳ vọng) + 1` nếu câu trả lời có tối đa 50 từ tách theo khoảng trắng. Với câu trả lời dài hơn, bỏ điểm cộng. Hai thước đo lấy trung bình trên các câu recall. So khớp chuỗi có thể vẫn cho điểm khi câu trả lời chứa cả thông tin đúng lẫn thông tin cũ.

Ở Standard, Advanced xử lý thêm 5.237 token prompt ước lượng và không nén lượt nào. Ở Stress, Advanced nén 7 lần và xử lý 7.600 token prompt so với 22.198 của Baseline, giảm khoảng 65,8%.

Hai lần chạy với trạng thái sạch cho kết quả giống nhau. Autograder CP1–CP4 đạt 27 test và 39/39 tệp được bảo vệ khớp checksum. [Log benchmark](../../lab/results/benchmark.txt)

## Phân tích và test CP5

[Giải thích recall qua instance mới; tại sao Advanced có thể tốn token hơn ở hội thoại ngắn; compact thay đổi prompt load thế nào ở thread dài; memory growth, fact sai, summary mất thông tin và giới hạn so khớp chuỗi.]

[Mô tả bốn test cá nhân và ca ngoài dataset; dẫn log core/student. Nêu một lỗi bạn đã tìm được, cách sửa và bằng chứng kiểm lại.]

## Bonus và tự đánh giá

[Nếu không làm bonus, ghi không thực hiện. Nếu có, ghi tính năng, đối chứng, lợi ích/rủi ro và log đã loại secret. Tự chấm C1–C10/100 và B1–B3/10 riêng; nêu phần còn thiếu.]

## AI, tài liệu tham khảo và khó khăn

Codex hỗ trợ triển khai CP1–CP4, chạy autograder và benchmark, rồi ghi kết quả vào báo cáo. Các yêu cầu kỹ thuật được đối chiếu với [checkpoint](../../docs/CHECKPOINTS.md) và [hợp đồng](../../docs/contracts.md) của lab.

Người dùng đã review phần triển khai CP1 và CP2.
Người dùng review và kiểm chứng phần triển khai CP3 và CP4 theo quy trình của từng checkpoint.

[Bổ sung khó khăn và quyết định thiết kế của cá nhân.]

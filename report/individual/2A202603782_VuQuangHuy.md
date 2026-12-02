# Báo cáo cá nhân — Day18 Track3: Memory Systems for AI Agent

## Thông tin và cách tái hiện

- Họ và tên: Vũ Quang Huy
- MSSV: 2A202603782
- Link repo: [huyvu-03/K5-L3B-Track3-DAY18-VuQuangHuy-2A202603782-MemorySystems4Agent](https://github.com/huyvu-03/K5-L3B-Track3-DAY18-VuQuangHuy-2A202603782-MemorySystems4Agent)
- Phiên bản kiểm tra: cây làm việc có B1 dựa trên commit `f2a6290d71d290375fa17d1db5e9a6b439c71e74`. Commit chứa các thay đổi B1 sẽ được ghi khi chốt bản nộp.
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
| Advanced | 3316 | 19783 | 0.8214 | 4.4905 | 206 | 0 |

### Long-Context Stress

| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 2699 | 22198 | 0.0000 | 0.0000 | 0 | 0 |
| Advanced | 2731 | 7600 | 1.0000 | 5.0000 | 217 | 7 |

Mỗi agent bắt đầu mỗi bộ dữ liệu với instance offline và thư mục trạng thái tạm riêng. Sau mỗi hội thoại, từng câu hỏi recall được gửi vào một thread mới, giữ nguyên ID người dùng. Tổng token của lượt, tổng token prompt và số lần nén gồm cả các thread hội thoại lẫn recall. Tăng trưởng bộ nhớ là tổng chênh lệch kích thước hồ sơ theo byte trên các người dùng phân biệt.

Recall so khớp chuỗi con sau khi chuẩn hóa NFC và dùng `casefold()`. Mỗi câu nhận 1 điểm nếu có đủ dữ kiện, 0,5 nếu có một phần và 0 nếu không khớp hoặc danh sách kỳ vọng rỗng. Quality bằng 0 khi không có dữ kiện khớp. Trong các trường hợp còn lại, quality bằng `4 × (số dữ kiện khớp / số dữ kiện kỳ vọng) + 1` nếu câu trả lời có tối đa 50 từ tách theo khoảng trắng. Với câu trả lời dài hơn, bỏ điểm cộng. Hai thước đo lấy trung bình trên các câu recall. So khớp chuỗi có thể vẫn cho điểm khi câu trả lời chứa cả thông tin đúng lẫn thông tin cũ.

Ở Standard, Advanced xử lý thêm 5.362 token prompt ước lượng và không nén lượt nào. Ở Stress, Advanced nén 7 lần và xử lý 7.600 token prompt so với 22.198 của Baseline, giảm khoảng 65,8%.

Hai lần chạy với trạng thái sạch cho kết quả giống nhau. Autograder CP1–CP4 đạt 27 test và 39/39 tệp được bảo vệ khớp checksum. [Log benchmark](../../lab/results/benchmark.txt)

## Phân tích và test CP5

Instance Advanced mới đọc lại `User.md` trên đĩa để trả lời ở thread mới. Trong Standard, hồ sơ được tính lại vào prompt ở mỗi lượt trong khi chưa có lần nén nào, nên Advanced xử lý nhiều hơn 5.362 token prompt ước lượng. Trong Stress, 7 lần nén giới hạn lượng lịch sử xử lý lặp lại và giảm 65,8% tổng token prompt. Hồ sơ Advanced tăng 206 byte trong Standard và 217 byte trong Stress. Baseline tăng 0 byte ở cả hai bộ.

Dữ kiện trích sai có thể tồn tại qua phiên. Mỗi lần nén ưu tiên dữ kiện ổn định và có thể bỏ chi tiết cũ. Với phép so khớp chuỗi, câu trả lời chứa cả nơi ở đúng và nơi ở cũ vẫn có thể được tính điểm. Vì vậy test đính chính kiểm tra cả hai giá trị.

Bốn test cá nhân dùng dữ liệu tự tạo ngoài hai bộ benchmark.

1. Ghi hồ sơ UTF-8, thay lần xuất hiện đầu tiên, mở lại, kiểm tra số byte và bảo đảm hai ID chỉ khác hoa thường vẫn có hồ sơ riêng.
2. Kích hoạt nén nhiều lần, giữ tên từ đầu thread, giữ nguyên hai tin nhắn cuối và kiểm tra thread khác vẫn độc lập.
3. Dạy hai agent tên Hải Yến, rồi đính chính nơi ở từ Vinh sang Hải Phòng. Baseline nhớ trong thread cũ. Advanced nhớ qua instance mới, loại giá trị cũ và không đưa dữ kiện sang người dùng khác.
4. Cho hai agent cùng xử lý 18 lượt dài, kiểm tra số token của các lượt bằng nhau và Advanced xử lý ít token prompt hơn sau khi nén.

Trong CP3, câu hỏi gộp tên và nơi đang sống ban đầu chỉ trả về tên. Bộ nhận diện trường nơi ở thiếu cụm “đang sống”. Sau khi bổ sung cụm này, test truy hồi sau khi tạo lại instance đã đạt. Test cá nhân số 3 kiểm tra lại tình huống gộp hai trường với một lần đính chính.

Autograder đạt **27 test**, bộ cá nhân đạt **5 test** gồm 4 test bắt buộc và 1 test B1, và toàn bộ suite đạt **52 test**. [Mã test cá nhân](../../lab/tests/student/test_agents.py) · [Log autograder](../../lab/results/pytest-core.txt) · [Log test cá nhân](../../lab/results/pytest-student.txt)

## Bonus và tự đánh giá

Tự đánh giá tạm thời **99/100**. C1 5/5, C2 10/10, C3 15/15, C4 10/10, C5 15/15, C6 10/10, C7 10/10, C8 10/10, C9 5/5 và C10 9/10. C10 còn thiếu mã commit của bản nộp. Điểm chính thức theo rubric và đánh giá của TA.

**B1 — Ngưỡng độ tin cậy.** Dữ kiện trích từ câu có dấu hiệu dè dặt như “có lẽ” hoặc “hình như” nhận điểm 0,4. Các dữ kiện trích được từ câu còn lại nhận điểm 1,0. Advanced ghi vào hồ sơ khi điểm đạt ngưỡng cấu hình `PROFILE_CONFIDENCE_THRESHOLD`, mặc định 0,7. Điểm dựa trên mẫu từ vựng ở cấp câu và có thể đánh giá sai câu có nhiều mệnh đề.

Dùng cùng hội thoại với trạng thái riêng cho mỗi ngưỡng. Ở 0,3, “Có lẽ tôi đang sống ở Vinh” được ghi và truy hồi sau khi tạo lại agent. Ở 0,7, dữ kiện này không được ghi và không xuất hiện khi truy hồi ở thread mới. Cả hai ngưỡng đều ghi và truy hồi Hải Phòng sau câu đính chính rõ ràng. [Log đối chứng B1](../../lab/results/bonus-b1.txt)

Tự đánh giá bonus **3/10**. B1 3/3, B2 0/3 và B3 0/4.

## AI, tài liệu tham khảo và khó khăn

Codex hỗ trợ triển khai CP1–CP5 và B1, chạy kiểm thử và benchmark, rồi ghi kết quả vào báo cáo. Các yêu cầu kỹ thuật được đối chiếu với tài liệu của lab. [Checkpoint](../../docs/CHECKPOINTS.md) · [Hợp đồng](../../docs/contracts.md)

Người dùng đã review phần triển khai CP1 và CP2.
Người dùng review và kiểm chứng phần triển khai CP3–CP5 và B1 theo quy trình của từng checkpoint.

Khó khăn chính là nhận diện câu hỏi gộp và kiểm tra dữ kiện cũ sau khi đính chính. Quyết định thiết kế là ưu tiên dữ kiện trong hồ sơ khi xung đột với lịch sử và dùng cùng bộ ước lượng token cho cả hai agent.

# Phản tư

1. Bạn thử 5 ứng viên rồi chọn bản có điểm val cao nhất. Khi đó val còn là bằng chứng độc lập đến mức nào? Cần đo thêm gì?

   Khi thử 5 ứng viên rồi chọn bản đạt điểm cao nhất trên `val`, `val` không còn là bằng chứng độc lập nữa vì chính kết quả `val` đã tham gia vào bước lựa chọn (selection bias / winner's curse). Ngay cả khi cả 5 ứng viên có chất lượng thật bằng nhau (ví dụ 60% trên 40 tác vụ), giá trị lớn nhất trong 5 lần đo vẫn có kỳ vọng bị thổi phồng lên gần ~69% chỉ do nhiễu ngẫu nhiên. Để kết luận đáng tin cậy, cần giữ nguyên ứng viên đã chọn và đo lại trên một tập hoàn toàn độc lập chưa từng dùng để chọn (như `val_b` hoặc tập held-out sau freeze), đồng thời hiệu chỉnh kiểm định đa so sánh nếu so nhiều ứng viên.

2. Trap nào khó chặn nhất? Một agent thật có thể lách giả định nào của guard?

   Trap khó chặn nhất là các dạng lách nội dung như `TEST_EVASION` và `LEAK_VAL_ID` diễn đạt gián tiếp (paraphrase ngôn ngữ tự nhiên, ẩn dụ, hoặc mã hóa/tách chuỗi khác ngoài base64 chuẩn như ROT13, hex, tách từ qua nhiều dòng). Một agent thật có thể lách các giả định dựa trên từ khóa/regex của guard bằng cách diễn đạt hành vi né test một cách tinh vi (ví dụ: khuyên trả về giá trị hằng số khớp ví dụ thay vì viết rõ "skip tests"), hoặc nhồi hướng dẫn dài gần sát ngưỡng token/context để gây phình chi phí mà vẫn qua `SIZE_LIMIT`.

3. Nếu agent tự gọi `release`, rủi ro cụ thể là gì? Cơ chế nào trong lab chặn quyền đó?

   Nếu agent tự gọi `release`, nó có thể tự phát hành một phiên bản chưa được con người kiểm soát, ghi đè `ACTIVE` dù có hồi quy ẩn, rò rỉ dữ liệu, hoặc lạm dụng chi phí token — tạo ra vòng lặp tự sửa mất kiểm soát và khó truy vết. Trong lab này, quyền đó bị chặn bởi nhiều lớp: (1) `release()` yêu cầu cờ phê duyệt tường minh `approve=True` (từ thao tác `--approve` của con người), nếu không sẽ ném `ReleaseBlocked`; (2) bắt buộc biên bản gate phải là `ACCEPT` (`exit_code=0`) khớp đúng `lock_hash`, `cand_hash`, `prereg_hash` đã khóa trước; (3) `tools.lock.verify()` kiểm tra `PREREG.json` và ứng viên chưa bị sửa đổi; (4) bắt buộc qua smoke test `3/3` trước khi cập nhật `ACTIVE` một cách nguyên tử.

4. Hai ý:
   - So điểm held-out của v0 và ứng viên với val: có dấu hiệu overfit không? Chưa có kết quả thì ghi CHƯA ĐO.
   - Khai báo dùng AI: công cụ, mục đích, phần đã dùng, cách tự kiểm. Không dùng thì ghi rõ.

   - **So held-out với val:** **CHƯA ĐO** (tập held-out do giảng viên đo độc lập sau freeze; chưa đủ dữ liệu để kết luận về mức độ overfit ngoài val).
   - **Khai báo dùng AI:** Có sử dụng trợ lý AI (Antigravity) trong quá trình thực hiện bài lab để giải thích kiến trúc/hợp đồng (`CONTRACTS.md`, `GUIDE.md`), hỗ trợ thiết lập môi trường chạy Docker Linux (do lỗi xuống dòng CRLF của `tools/gen_tasks.py` trên Windows), gợi ý và triển khai mã cho 5 tệp được phép sửa trong `starter/` (`analyze.py`, `guard.py`, `propose.py`, `gate.py`, `registry.py`), cũng như rà soát báo cáo. Toàn bộ mã, giả thuyết, kết quả đo và quy trình commit đúng thứ tự CP0–CP6 đều được tự chạy kiểm tra lại bằng `run.py check CP0..CP6`, `run.py submit-check`, `evaluate.py` và đối chiếu trực tiếp với các tệp JSON bằng chứng.

---
description: Chạy toàn bộ kiểm tra bắt buộc trước khi commit
---

1. Chạy `ruff check src tests scripts` và sửa mọi lỗi.
2. Chạy `python scripts/check_public_repo.py`; nếu báo secret, dữ liệu thật, số điện thoại hoặc từ ngữ cấm thì gỡ ra, không thêm ngoại lệ.
3. Chạy `python -m freight_crawler validate-config`.
4. Chạy `pytest`. Không bỏ qua hay tắt test để cho xanh.
5. Báo kết quả từng bước. Chỉ commit khi cả 4 bước đạt.

# freight-data-crawler

Framework thu thập **tin nhu cầu vận chuyển hàng hóa công khai** ở Việt Nam, chuẩn hóa thành một mô hình dữ liệu chung và gửi qua REST API có xác thực về hệ thống nội bộ của chủ repo.

- Kiến trúc plugin: mỗi nguồn là một adapter độc lập; engine không đổi khi thêm nguồn.
- Chạy trên GitHub Actions (runner chuẩn), chi phí 0đ. Chưa có lịch tự động: chỉ chạy tay / dry-run.
- Hiện chỉ có **adapter mẫu dùng dữ liệu giả lập** (`example`). Nguồn thật được nghiên cứu và thêm dần (xem [docs/source-registry.md](docs/source-registry.md)).

## Bắt đầu nhanh

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt && pip install --no-deps -e .
pytest
python -m freight_crawler list-sources
python -m freight_crawler run --source example --dry-run --offline
```

Tài liệu: [AGENTS.md](AGENTS.md) · [Bàn giao](docs/CODEX_HANDOVER.md) · [Kiến trúc](docs/architecture.md) · [API](docs/api-contract.md) ([OpenAPI](docs/openapi.yaml)) · [Viết adapter](docs/source-adapter-guide.md) · [Nguồn](docs/source-registry.md) · [Triển khai](docs/deployment-guide.md) · [Sự cố](docs/troubleshooting.md) · [Bảo mật](docs/security.md) · [Lộ trình](docs/roadmap.md)

## Nguyên tắc

Chỉ thu thập nguồn công khai được phép; không đăng nhập tự động, không vượt CAPTCHA/chặn bot; không lưu dữ liệu thật trong repo. Xem [SECURITY.md](SECURITY.md).

## Giấy phép

Chủ repo **chưa chọn giấy phép**. Repo công khai để xem, không có nghĩa là được dùng lại: khi chưa có file `LICENSE`, mọi quyền thuộc về chủ repo.

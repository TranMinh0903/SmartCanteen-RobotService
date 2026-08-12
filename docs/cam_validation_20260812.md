# Cam validation V1 — 2026-08-12 (index 1)

## V1.1 + V1.3 — res × FPS × decode
| xin | nhận | FPS | grab ms | DM không-mã ms (trần 3000) | DM có-mã ms | đọc được |
|---|---|---|---|---|---|---|
| 2560x1440 | 2560x1440 | 30.1 | 34 | 3002 | 3002 | ✅ (2) |
| 1920x1080 | 1920x1080 | 30.1 | 34 | 3001 | 3000 | ✅ (2) |
| 1280x720 | 1280x720 | 30.2 | 31 | 3001 | 3001 | ✅ (2) |

## V1.6 — autofocus ổn định (30s cảnh tĩnh @1920x1080)
- độ nét: mean=9, std=0 (CV=1%) trên 59 mẫu
- kết luận: ổn định (CV<15%) — AF không thở

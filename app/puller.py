"""PULL-ON-DEMAND: orchestrator tự kéo ĐÚNG 1 job khi nó RẢNH (tay+cam free).

Hàng đợi thật NẰM Ở BE (sống qua restart Edge); Edge giữ tối đa 1 job đang chạy → hết dồn RAM,
hết job "mồ côi" khi Edge restart. Ping `JobAvailable` / idle-poll chỉ ĐÁNH THỨC orchestrator.
"""
from __future__ import annotations
import asyncio
import logging
import requests

from app.config import settings
from app.schemas import ServingJob
from app.orchestrator import orchestrator

log = logging.getLogger("puller")


def _api_base() -> str:
    """Suy ra base URL của BE từ BACKEND_HUB_URL (…/hubs/robot → …)."""
    url = settings.BACKEND_HUB_URL or ""
    return url.split("/hubs/", 1)[0] if "/hubs/" in url else url


def _pull_one() -> dict | None:
    """POST next-job → dict job (200) hoặc None (204 hết việc / lỗi)."""
    base = _api_base()
    if not base:
        return None
    try:
        r = requests.post(
            f"{base}/api/robot/serving-jobs/next",
            headers={"Authorization": f"Bearer {settings.BACKEND_TOKEN}"},
            timeout=10,
        )
    except Exception as e:  # noqa: BLE001
        log.error("next-job request lỗi: %s", e)
        return None
    if r.status_code == 204:
        return None
    if r.status_code == 200:
        body = r.json()
        return (body.get("value") or {}).get("job")
    log.warning("next-job HTTP %s: %s", r.status_code, r.text[:200])
    return None


def bind_tray(job_id: str, tray_code: str) -> str | None:
    """POST bind-tray: gán khay VẬT LÝ (edge quét được) vào job. Trả trayId (str) hoặc None."""
    base = _api_base()
    if not base or not job_id:
        return None
    try:
        r = requests.post(
            f"{base}/api/robot/serving-jobs/{job_id}/bind-tray",
            headers={"Authorization": f"Bearer {settings.BACKEND_TOKEN}"},
            json={"trayCode": tray_code},
            timeout=10,
        )
    except Exception as e:  # noqa: BLE001
        log.error("bind-tray request lỗi: %s", e)
        return None
    if r.status_code == 200:
        return ((r.json().get("value") or {}).get("trayId"))
    log.warning("bind-tray HTTP %s: %s", r.status_code, r.text[:200])
    return None


def pull_one_job() -> ServingJob | None:
    """Kéo ĐÚNG 1 job kế tiếp từ BE (hoặc None nếu 204/lỗi). Orchestrator gọi khi RẢNH.

    Chạy blocking (requests) → orchestrator gọi qua asyncio.to_thread.
    """
    job_dict = _pull_one()
    if not job_dict:
        return None
    try:
        job = ServingJob(**job_dict)
        log.info("📥 PULL order=%s job=%s tray=%s (%d món)",
                 job.orderId, job.jobId, job.trayId, len(job.items))
        return job
    except Exception as e:  # noqa: BLE001
        log.error("parse job kéo về lỗi: %s | raw=%s", e, job_dict)
        return None


async def idle_poll_loop(interval: float = 5.0) -> None:
    """Lưới an toàn: định kỳ ĐÁNH THỨC orchestrator (phòng lỡ miss ping). KHÔNG tự kéo/dồn RAM."""
    log.info("idle-poll đánh thức mỗi %ss (lưới an toàn cho ping)", interval)
    while True:
        await asyncio.sleep(interval)
        orchestrator.notify_work_available()

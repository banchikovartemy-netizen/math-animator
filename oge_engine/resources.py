import os
from pathlib import Path


def worker_limit(cfg):
    cpu = len(os.sched_getaffinity(0))
    cg = Path("/sys/fs/cgroup")
    if (cg / "cpu.max").is_file():
        quota, period = (cg / "cpu.max").read_text().split()
        if quota != "max":
            cpu = min(cpu, max(1, int(quota) // int(period)))
    available = os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    if (cg / "memory.max").is_file() and (
        limit := (cg / "memory.max").read_text().strip()
    ) != "max":
        available = min(
            available, int(limit) - int((cg / "memory.current").read_text())
        )
    return max(1, min(cpu, cfg["max_workers"], available // (640 * 1024**2)))

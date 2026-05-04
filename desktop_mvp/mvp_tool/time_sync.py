from __future__ import annotations

import socket
import struct
import time
from dataclasses import dataclass
from datetime import datetime
from statistics import median


TIME_SERVER = "stdtime.gov.hk"
NTP_PORT = 123
NTP_EPOCH = 2208988800


@dataclass
class TimeReferenceSnapshot:
    server: str
    reference_unix_at_sync: float
    monotonic_at_sync: float
    offset_ms: float
    delay_ms: float
    synced_at_iso: str

    def estimated_unix_now(self) -> float:
        return self.reference_unix_at_sync + (time.monotonic() - self.monotonic_at_sync)

    def estimated_datetime_now(self) -> datetime:
        local_tz = datetime.now().astimezone().tzinfo
        return datetime.fromtimestamp(self.estimated_unix_now(), tz=local_tz)


def _ntp_query(timeout: float = 0.8) -> tuple[float, float, float]:
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    client.settimeout(timeout)
    packet = b"\x1b" + 47 * b"\0"

    try:
        t1 = time.time()
        client.sendto(packet, (TIME_SERVER, NTP_PORT))
        data, _ = client.recvfrom(48)
        t4 = time.time()
    finally:
        client.close()

    if len(data) < 48:
        raise RuntimeError("time_sync_check_failed")

    unpacked = struct.unpack("!12I", data)
    t2 = unpacked[8] + unpacked[9] / 2**32 - NTP_EPOCH
    t3 = unpacked[10] + unpacked[11] / 2**32 - NTP_EPOCH
    offset_ms = (((t2 - t1) + (t3 - t4)) / 2.0) * 1000.0
    delay_ms = ((t4 - t1) - (t3 - t2)) * 1000.0
    estimated_reference_unix = t4 + (offset_ms / 1000.0)
    return offset_ms, delay_ms, estimated_reference_unix


def sync_hko_reference(samples: int = 3, best_sample_count: int = 2) -> TimeReferenceSnapshot:
    measurements: list[tuple[float, float, float]] = []

    for _ in range(samples):
        try:
            measurements.append(_ntp_query())
        except Exception:
            continue

    if not measurements:
        raise RuntimeError("time_sync_check_failed")

    measurements.sort(key=lambda item: item[1])
    best = measurements[: min(best_sample_count, len(measurements))]
    offset_ms = float(median([item[0] for item in best]))
    reference_unix = best[0][2]
    delay_ms = best[0][1]
    return TimeReferenceSnapshot(
        server=TIME_SERVER,
        reference_unix_at_sync=reference_unix,
        monotonic_at_sync=time.monotonic(),
        offset_ms=offset_ms,
        delay_ms=delay_ms,
        synced_at_iso=datetime.now().astimezone().isoformat(timespec="milliseconds"),
    )

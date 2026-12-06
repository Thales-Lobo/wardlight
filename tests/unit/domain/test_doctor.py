from wardlight.domain.doctor import (
    DISK_FAIL_BYTES,
    DISK_WARN_BYTES,
    CheckStatus,
    SourceStats,
    disk_status,
    format_bytes,
)


def test_byte_counts_read_well() -> None:
    assert [format_bytes(n) for n in (512, 2048, 15 * 1024**2, 1536 * 1024**2)] == [
        "512 B",
        "2.0 KB",
        "15 MB",
        "1.5 GB",
    ]


def test_disk_thresholds() -> None:
    assert disk_status(DISK_FAIL_BYTES - 1) is CheckStatus.FAIL
    assert disk_status(DISK_WARN_BYTES - 1) is CheckStatus.WARN
    assert disk_status(DISK_WARN_BYTES) is CheckStatus.OK


def test_error_rate() -> None:
    assert SourceStats("LCU", 0, 0, None, None).error_rate == 0.0
    assert SourceStats("LCU", 4, 1, 2.0, 2.0).error_rate == 0.25

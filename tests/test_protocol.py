"""Tests of the protocol module."""

from __future__ import annotations

from datetime import datetime

import pytest

from custom_components.microlife_bp.evaluation import CATEGORIES, classify
from custom_components.microlife_bp.protocol import (
    CMD_DISCONNECT,
    CMD_GET_MEASUREMENTS,
    FrameAssembler,
    ProtocolError,
    build_command,
    build_set_clock_command,
    is_ack,
    parse_measurements,
)

from .conftest import build_frame, chunked, encode_record


def test_get_measurements_command() -> None:
    """The command is the one captured from the vendor protocol."""
    assert CMD_GET_MEASUREMENTS == bytes.fromhex("4DFF000900000000000000FD52")
    assert build_command(0x04) == bytes.fromhex("4DFF00020452")
    assert build_command(0x05) == bytes.fromhex("4DFF00020553")


def test_assemble_and_parse() -> None:
    """A chunked answer is assembled and decoded, oldest first."""
    readings = [
        (135, 89, 83, datetime(2026, 2, 9, 0, 20)),
        (150, 81, 61, datetime(2026, 3, 1, 21, 23)),
        (122, 77, 92, datetime(2026, 12, 5, 11, 27)),
    ]
    frame = build_frame(readings)
    assembler = FrameAssembler()
    chunks = chunked(frame)
    assert all(assembler.feed(chunk) is None for chunk in chunks[:-1])
    assert assembler.feed(chunks[-1]) == frame

    response = parse_measurements(frame)
    assert response.reported_count == 3
    assert response.invalid_records == 0
    assert [
        (m.systolic, m.diastolic, m.pulse, m.measured_at) for m in response.measurements
    ] == readings


@pytest.mark.parametrize("month", range(1, 13))
def test_every_month(month: int) -> None:
    """The month is split over two bytes; all twelve decode correctly."""
    when = datetime(2026, month, 28, 23, 59)
    response = parse_measurements(build_frame([(120, 80, 60, when)]))
    assert response.measurements[0].measured_at == when


def test_flag_bit_does_not_change_the_year() -> None:
    """Bit 7 of the last byte is a flag, not part of the year."""
    when = datetime(2026, 4, 17, 11, 2)
    frame = bytearray(build_frame([(120, 86, 100, when)]))
    frame[33:40] = encode_record(120, 86, 100, when, flag=True)
    frame[-1] = sum(frame[:-1]) & 0xFF
    measurement = parse_measurements(bytes(frame)).measurements[0]
    assert measurement.measured_at == when
    assert measurement.flag is True


def test_empty_memory() -> None:
    """An answer without records is valid."""
    response = parse_measurements(build_frame([]))
    assert response.reported_count == 0
    assert response.measurements == []


def test_invalid_record_is_skipped() -> None:
    """A record with an impossible date is counted, not decoded."""
    frame = bytearray(
        build_frame(
            [
                (120, 80, 60, datetime(2026, 1, 5, 8, 0)),
                (125, 82, 62, datetime(2026, 1, 6, 8, 0)),
            ]
        )
    )
    frame[33 + 3] = 0x40  # day 0 of the first record
    frame[-1] = sum(frame[:-1]) & 0xFF
    response = parse_measurements(bytes(frame))
    assert response.invalid_records == 1
    assert len(response.measurements) == 1


def test_checksum_error() -> None:
    """A corrupted frame is rejected."""
    frame = bytearray(build_frame([(120, 80, 60, datetime(2026, 1, 5, 8, 0))]))
    frame[-1] ^= 0x01
    assembler = FrameAssembler()
    with pytest.raises(ProtocolError):
        for chunk in chunked(bytes(frame)):
            assembler.feed(chunk)


def test_stray_data_is_ignored() -> None:
    """Data that does not start a frame is dropped; 0x4D inside a frame is data."""
    # diastolic 77 == 0x4D at the start of the second chunk must not restart
    frame = build_frame([(130, 77, 77, datetime(2026, 1, 5, 8, 0))] * 4)
    assembler = FrameAssembler()
    assert assembler.feed(b"\x00\x00") is None
    result = None
    for chunk in chunked(frame, 34):
        result = assembler.feed(chunk)
    assert result == frame


def test_session_commands() -> None:
    """Disconnect and set-clock use the framing of the sibling model."""
    assert bytes.fromhex("4DFF00020452") == CMD_DISCONNECT
    when = datetime(2026, 12, 7, 11, 28, 30)
    expected = [77, 255, 0, 8, 13, 26, 12, 7, 11, 28, 30]
    expected.append(sum(expected) % 256)
    assert build_set_clock_command(when) == bytes(expected)


def test_is_ack() -> None:
    """Only the short 0x81 frame is a confirmation."""
    assert is_ack(
        bytes.fromhex("4D31000281") + bytes([(0x4D + 0x31 + 2 + 0x81) & 0xFF])
    )
    assert not is_ack(build_frame([]))
    assert not is_ack(bytes.fromhex("4D3100020152"))


@pytest.mark.parametrize(
    ("systolic", "diastolic", "expected"),
    [
        (119, 79, "normal"),
        (90, 60, "normal"),
        (120, 79, "elevated"),
        (129, 60, "elevated"),
        (125, 55, "elevated"),  # an elevated systolic is checked before a low diastolic
        (130, 70, "hypertension_stage_1"),
        (118, 80, "hypertension_stage_1"),
        (139, 89, "hypertension_stage_1"),
        (140, 70, "hypertension_stage_2"),
        (118, 90, "hypertension_stage_2"),
        (179, 119, "hypertension_stage_2"),
        (180, 70, "hypertensive_crisis"),
        (150, 120, "hypertensive_crisis"),
        (89, 70, "hypotension"),
        (100, 59, "hypotension"),
    ],
)
def test_classify(systolic: int, diastolic: int, expected: str) -> None:
    """The categories follow the thresholds, most severe first."""
    assert classify(systolic, diastolic) == expected
    assert expected in CATEGORIES

"""Step 0 capability probe: generate a synthetic receipt PNG and test vision support.

Uses ONLY Python standard library (`struct`, `zlib`, `base64`) to render a high-contrast
synthetic receipt PNG (not CORD data) and sends 1 OpenAI-compatible image request via
`OpenAICompatibleClient`.
"""

from __future__ import annotations

import base64
import json
import struct
import sys
import zlib
from pathlib import Path
from typing import Dict, List

from expense_audit_agent.llm.client import LLMRequestError, OpenAICompatibleClient
from expense_audit_agent.obs.budget import (
    DEFAULT_USAGE_PATH,
    WEEK2_SOFT_STOP_USD,
    BudgetTracker,
)

# Minimal 5x7 pixel font for crisp synthetic test receipt text.
_FONT_5X7: Dict[str, List[str]] = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10001", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "0": ["01110", "10011", "10101", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["01110", "10000", "11110", "10001", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def generate_synthetic_receipt_png(lines: List[str] | None = None, scale: int = 3) -> bytes:
    """Render a high-contrast synthetic receipt image as valid RGB PNG bytes."""
    if lines is None:
        lines = [
            "CAFE DEMO",
            "2026-12-01",
            "LATTE 1X 25000",
            "TAX 2500",
            "TOTAL IDR 27500",
        ]
    max_chars = max(len(line) for line in lines)
    pad = 16
    char_w = 6 * scale
    char_h = 10 * scale
    width = pad * 2 + max_chars * char_w
    height = pad * 2 + len(lines) * char_h

    # White background (255, 255, 255)
    pixels = bytearray([255] * (width * height * 3))

    for row_idx, line in enumerate(lines):
        y0 = pad + row_idx * char_h
        for col_idx, ch in enumerate(line.upper()):
            glyph = _FONT_5X7.get(ch, _FONT_5X7[" "])
            x0 = pad + col_idx * char_w
            for gy, bits in enumerate(glyph):
                for gx, bit in enumerate(bits):
                    if bit != "1":
                        continue
                    for sy in range(scale):
                        for sx in range(scale):
                            px = x0 + gx * scale + sx
                            py = y0 + gy * scale + sy
                            if 0 <= px < width and 0 <= py < height:
                                offset = (py * width + px) * 3
                                pixels[offset] = 20
                                pixels[offset + 1] = 20
                                pixels[offset + 2] = 20

    raw_rows = bytearray()
    stride = width * 3
    for y in range(height):
        raw_rows.append(0)  # PNG filter type 0 (None)
        raw_rows.extend(pixels[y * stride : (y + 1) * stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    compressed = zlib.compress(bytes(raw_rows), level=6)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", compressed)
        + _png_chunk(b"IEND", b"")
    )


def run_vision_probe(usage_path: Path = DEFAULT_USAGE_PATH) -> int:
    """Send 1 synthetic-image request to the configured OpenAI-compatible model."""
    png_bytes = generate_synthetic_receipt_png()
    b64 = base64.b64encode(png_bytes).decode("ascii")
    data_url = f"data:image/png;base64,{b64}"

    messages = [
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": (
                        "Read this synthetic test receipt image and return ONLY valid JSON "
                        "with keys: merchant, date, subtotal, tax, total, currency."
                    ),
                },
                {
                    "type": "image_url",
                    "image_url": {"url": data_url},
                },
            ],
        }
    ]

    tracker = BudgetTracker(usage_path=usage_path, soft_stop_usd=WEEK2_SOFT_STOP_USD)
    client = OpenAICompatibleClient.from_env(budget_tracker=tracker, timeout_seconds=45.0, max_retries=1)

    try:
        result = client.chat_completions(
            messages=messages,
            claim_id="STEP0-VISION-PROBE",
            stage="probe",
            temperature=0.0,
            max_tokens=256,
            response_format={"type": "json_object"},
        )
        status = tracker.get_status()
        output = {
            "probe_passed": True,
            "request_format": "openai_chat_completions_content_array_image_url_data_uri",
            "response_format_requested": {"type": "json_object"},
            "image_bytes": len(png_bytes),
            "model": result.model,
            "base_url_host": result.base_url_host,
            "finish_reason": result.finish_reason,
            "prompt_tokens": result.prompt_tokens,
            "completion_tokens": result.completion_tokens,
            "cache_hit_tokens": result.cache_hit_tokens,
            "cost_usd": result.cost_usd,
            "cost_source": result.cost_source,
            "pricing_reference_date": result.pricing_reference_date,
            "latency_ms": result.latency_ms,
            "retries": result.retries,
            "content": result.content,
            "budget_total_cost_usd": status.total_cost_usd,
            "budget_total_calls": status.total_calls,
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return 0
    except LLMRequestError as exc:
        status = tracker.get_status()
        output = {
            "probe_passed": False,
            "status_code": exc.status_code,
            "error_message": str(exc),
            "response_body": exc.response_body,
            "latency_ms": exc.latency_ms,
            "retries": exc.retries,
            "budget_total_cost_usd": status.total_cost_usd,
            "budget_total_calls": status.total_calls,
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return 2


if __name__ == "__main__":
    sys.exit(run_vision_probe())

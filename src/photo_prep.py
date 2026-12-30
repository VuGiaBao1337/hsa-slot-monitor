"""HSA Profile Photo & Citizen ID (CCCD) Formatter.

Matches exact live constraints from https://api.hsa.edu.vn/v1/config:
- Portrait: aspect ratio 3:4, min 600x800 px, max 1,048,576 bytes (< 1 MB)
- CCCD (front/back): max 3,145,728 bytes (< 3 MB), max 25,000,000 pixels

Can be used both programmatically (via FastAPI Dashboard) and from CLI:
    python3 photo_prep.py portrait input.jpg output_portrait.jpg
    python3 photo_prep.py cccd input.jpg output_cccd.jpg
"""

from __future__ import annotations

import io
import logging
from pathlib import Path
import sys
from typing import Any

logger = logging.getLogger("hsa_monitor.photo_prep")

PORTRAIT_MIN_W = 600
PORTRAIT_MIN_H = 800
PORTRAIT_TARGET_W = 900
PORTRAIT_TARGET_H = 1200
PORTRAIT_MAX_BYTES = 980 * 1024  # Safe margin below 1,048,576 B (1 MB)

CCCD_MAX_LONG_SIDE = 2400
CCCD_MAX_BYTES = 2900 * 1024  # Safe margin below 3,145,728 B (3 MB)


def _load_pil() -> tuple[Any, Any]:
    try:
        from PIL import Image, ImageOps

        return Image, ImageOps
    except ImportError as exc:
        raise RuntimeError(
            "Thiếu thư viện Pillow. Hãy cài bằng lệnh: pip install Pillow"
        ) from exc


def _encode_jpeg_under_limit(img: Any, max_bytes: int, min_quality: int = 45) -> tuple[bytes, int]:
    """Iteratively compress RGB PIL Image to JPEG under ``max_bytes``."""
    quality = 92
    while quality >= min_quality:
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality, optimize=True, progressive=True)
        data = buf.getvalue()
        if len(data) <= max_bytes:
            return data, quality
        quality -= 5
    # Last resort: return lowest quality buffer
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=min_quality, optimize=True)
    return buf.getvalue(), min_quality


def format_hsa_photo(raw_bytes: bytes, mode: str = "portrait") -> tuple[bytes, dict[str, Any]]:
    """Format an uploaded image to pass HSA's strict document validation.

    Parameters
    ----------
    raw_bytes:
        Original image bytes (JPEG/PNG/WEBP/HEIC if supported by Pillow).
    mode:
        ``"portrait"`` (3:4, >= 600x800, < 1MB) or ``"cccd"`` (< 3MB, crisp text).
    """
    Image, ImageOps = _load_pil()
    mode_norm = mode.strip().lower()
    if mode_norm not in ("portrait", "cccd"):
        raise ValueError("Chế độ phải là 'portrait' hoặc 'cccd'.")

    with Image.open(io.BytesIO(raw_bytes)) as opened:
        img = ImageOps.exif_transpose(opened)
        if img.mode in ("RGBA", "LA", "P"):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            if img.mode == "P":
                img = img.convert("RGBA")
            alpha = img.split()[-1] if img.mode in ("RGBA", "LA") else None
            bg.paste(img, mask=alpha)
            img = bg
        elif img.mode != "RGB":
            img = img.convert("RGB")

        orig_w, orig_h = img.size

        if mode_norm == "portrait":
            # Crop to exact 3:4 aspect ratio, keeping upper-center framing for head/shoulders
            target_ratio = 3.0 / 4.0
            cur_ratio = orig_w / float(orig_h)
            if cur_ratio > target_ratio:
                # Too wide -> crop horizontally centered
                new_w = int(round(orig_h * target_ratio))
                left = max(0, (orig_w - new_w) // 2)
                img = img.crop((left, 0, left + new_w, orig_h))
            elif cur_ratio < target_ratio:
                # Too tall -> crop vertically biased toward top (20% from top) to preserve head
                new_h = int(round(orig_w / target_ratio))
                top = max(0, int(round((orig_h - new_h) * 0.2)))
                img = img.crop((0, top, orig_w, top + new_h))

            cur_w, cur_h = img.size
            if cur_w < PORTRAIT_MIN_W or cur_h < PORTRAIT_MIN_H:
                img = img.resize((PORTRAIT_MIN_W, PORTRAIT_MIN_H), Image.Resampling.LANCZOS)
            elif cur_w > PORTRAIT_TARGET_W or cur_h > PORTRAIT_TARGET_H:
                img = img.resize((PORTRAIT_TARGET_W, PORTRAIT_TARGET_H), Image.Resampling.LANCZOS)

            out_bytes, used_q = _encode_jpeg_under_limit(img, PORTRAIT_MAX_BYTES)
            # If still slightly oversized (rare), resize down to minimum 600x800
            if len(out_bytes) > PORTRAIT_MAX_BYTES and img.size != (PORTRAIT_MIN_W, PORTRAIT_MIN_H):
                img = img.resize((PORTRAIT_MIN_W, PORTRAIT_MIN_H), Image.Resampling.LANCZOS)
                out_bytes, used_q = _encode_jpeg_under_limit(img, PORTRAIT_MAX_BYTES)
            limit_bytes = 1048576
        else:
            # CCCD: preserve aspect ratio, cap long side to 2400px, keep sharp text under 3 MB
            cur_w, cur_h = img.size
            long_side = max(cur_w, cur_h)
            if long_side > CCCD_MAX_LONG_SIDE:
                scale = CCCD_MAX_LONG_SIDE / float(long_side)
                img = img.resize(
                    (max(1, int(round(cur_w * scale))), max(1, int(round(cur_h * scale)))),
                    Image.Resampling.LANCZOS,
                )
            out_bytes, used_q = _encode_jpeg_under_limit(img, CCCD_MAX_BYTES)
            limit_bytes = 3145728

        final_w, final_h = img.size
        meta = {
            "mode": mode_norm,
            "original_size": f"{orig_w}x{orig_h}",
            "final_size": f"{final_w}x{final_h}",
            "width": final_w,
            "height": final_h,
            "bytes": len(out_bytes),
            "kb": round(len(out_bytes) / 1024.0, 1),
            "quality": used_q,
            "within_hsa_limit": len(out_bytes) <= limit_bytes,
        }
        return out_bytes, meta


def _cli_main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    if len(sys.argv) < 3:
        logger.info("Cách dùng: python3 photo_prep.py <portrait|cccd> <input_image> [output.jpg]")
        return 1
    mode = sys.argv[1].lower()
    in_path = Path(sys.argv[2])
    if not in_path.is_file():
        logger.error("Không tìm thấy file ảnh: %s", in_path)
        return 1
    out_path = Path(sys.argv[3]) if len(sys.argv) >= 4 else in_path.with_name(f"{in_path.stem}_hsa_{mode}.jpg")
    out_bytes, meta = format_hsa_photo(in_path.read_bytes(), mode=mode)
    out_path.write_bytes(out_bytes)
    logger.info(
        "Đã xuất %s (%s -> %s, %.1f KB, quality=%d, chuẩn HSA=%s)",
        out_path,
        meta["original_size"],
        meta["final_size"],
        meta["kb"],
        meta["quality"],
        meta["within_hsa_limit"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli_main())

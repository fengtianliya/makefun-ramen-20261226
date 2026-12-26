"""Emit one original indexed illustration as a self-contained PNG, offline."""
import os
from pathlib import Path
from struct import pack, unpack_from
from zlib import crc32, decompress, compress


def chunk(kind, data):
    return pack(">I", len(data)) + kind + data + pack(">I", crc32(kind + data))


def render():
    # Preserve the authored palette and lossless scanlines, discarding encoder metadata.
    source = Path(__file__).with_name("art.png").read_bytes()
    signature = b"\x89PNG\r\n\x1a\n"
    if not source.startswith(signature):
        raise ValueError("Missing PNG signature")
    parts = {}
    pos = len(signature)
    while pos < len(source):
        n, kind = unpack_from(">I4s", source, pos)
        end = pos + 8 + n
        body = source[pos+8:end]
        if crc32(kind + body) != unpack_from(">I", source, end)[0]:
            raise ValueError("Damaged chunk")
        parts.setdefault(kind, []).append(body)
        pos = end + 4
    header, = parts[b"IHDR"]
    palette, = parts[b"PLTE"]
    if unpack_from(">IIBBBBB", header) != (1024, 1024, 8, 3, 0, 0, 0):
        raise ValueError("Expected square indexed art")
    if parts.get(b"IEND") != [b""] or len(palette) % 3 or not 0 < len(palette) <= 768:
        raise ValueError("Incomplete picture")
    rows = decompress(b"".join(parts[b"IDAT"]))
    if len(rows) != 1025 * 1024:
        raise ValueError("Unexpected scanline length")
    png = (signature + chunk(b"IHDR", header) + chunk(b"PLTE", palette)
           + chunk(b"IDAT", compress(rows, 9)) + chunk(b"IEND", b""))
    if len(png) > 2**20:
        raise ValueError("Picture exceeds one MiB")
    return png


if __name__ == "__main__":
    folder = Path(os.getenv("MAKEFUN_OUTPUT_DIR") or "/output")
    folder.mkdir(exist_ok=True, parents=True)
    (folder / "entry.png").write_bytes(render())

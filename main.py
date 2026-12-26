"""The Eighth Arm: repack the approved illustration as a 1024 px indexed PNG."""
import os
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack_from
from zlib import compress, crc32, decompressobj

SIGNATURE = b"\x89PNG\r\n\x1a\n"
SIDE = 1024
LIMIT = 1 << 20
ART_HASH = "7ae1d1afefb31bc6ffaaed0bacafb321d8cf7f18f309ba222c87e99e4d812833"


def chunk(kind, body):
    return pack(">I", len(body)) + kind + body + pack(">I", crc32(kind + body))


def chunks(data):
    if not data.startswith(SIGNATURE):
        raise ValueError("Missing PNG signature")
    pos = len(SIGNATURE)
    while pos + 12 <= len(data):
        length, kind = unpack_from(">I4s", data, pos)
        end = pos + 8 + length
        if end + 4 > len(data):
            raise ValueError("Truncated PNG")
        body = data[pos + 8:end]
        if crc32(kind + body) != unpack_from(">I", data, end)[0]:
            raise ValueError("Damaged chunk")
        yield kind, body
        pos = end + 4
        if kind == b"IEND":
            if body or pos != len(data):
                raise ValueError("Unexpected bytes at end of picture")
            return
    raise ValueError("Incomplete PNG")


def scanlines(parts):
    # Decode only the space needed by our 8-bit, non-interlaced artwork.
    size = SIDE * (SIDE + 1)
    decoder = decompressobj()
    rows = decoder.decompress(b"".join(v for k, v in parts if k == b"IDAT"), size + 1)
    if not decoder.eof or decoder.unused_data or len(rows) != size:
        raise ValueError("Incomplete or oversized raster")
    if max(rows[::SIDE + 1]) > 4:
        raise ValueError("Unknown PNG row filter")
    return rows


def render(data):
    parts = list(chunks(data))
    header = pack(">IIBBBBB", SIDE, SIDE, 8, 3, 0, 0, 0)
    if parts[0] != (b"IHDR", header):
        raise ValueError("Expected square indexed artwork")
    palette, = [v for k, v in parts if k == b"PLTE"]
    if not 0 < len(palette) <= 768 or len(palette) % 3:
        raise ValueError("Invalid color table")
    if any(k == b"tRNS" for k, _ in parts):
        raise ValueError("Expected opaque artwork")
    rows = scanlines(parts)
    image = (SIGNATURE + chunk(b"IHDR", header) + chunk(b"PLTE", palette)
             + chunk(b"IDAT", compress(rows, 9)) + chunk(b"IEND", b""))
    if len(image) > LIMIT:
        raise ValueError("Illustration exceeds one MiB")
    return image


if __name__ == "__main__":
    artwork = Path(__file__).with_name("art.png")
    out = Path(os.getenv("MAKEFUN_OUTPUT_DIR") or "/output")
    out.mkdir(exist_ok=True, parents=True)
    source = artwork.read_bytes()
    if sha256(source).hexdigest() != ART_HASH:
        raise ValueError("Unexpected revision of the illustration")
    image = render(source)
    # Publish only a complete file, including on repeat runs.
    temporary = out / ".entry.tmp"
    temporary.write_bytes(image)
    temporary.replace(out / "entry.png")

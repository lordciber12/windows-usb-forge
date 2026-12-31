import os
import struct
import unittest
import xml.etree.ElementTree as ET
import zlib

from windows_usb_forge.gui import icon

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def parse_png(data):
    """Return (width, height, pixel bytes after unfilter check) after verifying every chunk CRC."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "bad signature"
    pos, chunks = 8, []
    while pos < len(data):
        (n,) = struct.unpack(">I", data[pos:pos + 4])
        tag, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + n]
        (crc,) = struct.unpack(">I", data[pos + 8 + n:pos + 12 + n])
        assert zlib.crc32(tag + body) & 0xFFFFFFFF == crc, "bad CRC in %r" % tag
        chunks.append((tag, body))
        pos += 12 + n
    assert pos == len(data)
    return chunks


class PngTests(unittest.TestCase):
    def check(self, data, w, h):
        chunks = parse_png(data)
        self.assertEqual([c[0] for c in chunks][0], b"IHDR")
        self.assertEqual([c[0] for c in chunks][-1], b"IEND")
        self.assertEqual(struct.unpack(">IIBBBBB", chunks[0][1]), (w, h, 8, 6, 0, 0, 0))
        raw = zlib.decompress(b"".join(b for t, b in chunks if t == b"IDAT"))
        self.assertEqual(len(raw), h * (1 + 4 * w))
        return raw

    def test_encode_small(self):
        raw = self.check(icon.encode_png(2, 3, bytes(range(24))), 2, 3)
        self.assertEqual(raw[:1], b"\x00")

    def test_encode_rejects_wrong_size(self):
        with self.assertRaises(ValueError):
            icon.encode_png(2, 2, b"\x00" * 5)

    def test_runtime_icon(self):
        self.check(icon.icon_png_bytes(32), 32, 32)

    def test_icon_has_transparent_corner_and_opaque_centre(self):
        px = icon.render_logo(32, 1)
        self.assertEqual(px[3], 0)  # top-left corner outside the rounded square
        centre = (16 * 32 + 16) * 4
        self.assertEqual(px[centre + 3], 255)

    def test_asset_png(self):
        with open(os.path.join(ROOT, "assets", "logo.png"), "rb") as f:
            self.check(f.read(), 256, 256)

    def test_asset_svg(self):
        path = os.path.join(ROOT, "assets", "logo.svg")
        root = ET.parse(path).getroot()
        self.assertTrue(root.tag.endswith("svg"))
        with open(path, encoding="utf-8") as f:
            text = f.read()
        for col in ("#2d8cff", "#19d3c5", "#0b1220"):
            self.assertIn(col, text)
        self.assertEqual(text, icon.logo_svg())


if __name__ == "__main__":
    unittest.main()

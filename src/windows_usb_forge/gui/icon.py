"""Logo geometry, a tiny pure-Python PNG writer and a rasteriser (no Pillow, no tkinter).

The motif is generic: a four-pane window, a USB stick and an anvil. It is not
the Microsoft logo. `logo_svg()` and `render_logo()` use the same geometry.
"""
import struct
import zlib

BG = (11, 18, 32)
BLUE = (45, 140, 255)
CYAN = (25, 211, 197)
METAL = (200, 214, 232)

# Geometry in a 0..1 square.
PANES = [(0.27 + 0.235 * c, 0.13 + 0.17 * r, 0.215, 0.155) for r in (0, 1) for c in (0, 1)]
USB_BODY = (0.38, 0.50, 0.36, 0.10)     # x, y, w, h
USB_PLUG = (0.28, 0.52, 0.10, 0.06)
ANVIL = [(0.12, 0.64), (0.82, 0.64), (0.82, 0.70), (0.66, 0.74), (0.62, 0.80),
         (0.74, 0.80), (0.74, 0.88), (0.28, 0.88), (0.28, 0.80), (0.38, 0.80),
         (0.38, 0.74), (0.30, 0.71), (0.12, 0.66)]


def png_chunk(tag, data):
    body = tag + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)


def encode_png(width, height, rgba):
    """rgba: bytes of length width*height*4. Returns PNG file bytes (8-bit RGBA)."""
    if len(rgba) != width * height * 4:
        raise ValueError("pixel buffer has the wrong size")
    stride = width * 4
    raw = b"".join(b"\x00" + rgba[y * stride:(y + 1) * stride] for y in range(height))
    return (b"\x89PNG\r\n\x1a\n"
            + png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + png_chunk(b"IDAT", zlib.compress(raw, 9))
            + png_chunk(b"IEND", b""))


def _mix(a, b, f):
    f = 0.0 if f < 0 else 1.0 if f > 1 else f
    return tuple(a[i] + (b[i] - a[i]) * f for i in range(3))


def _in_rect(x, y, r):
    return r[0] <= x <= r[0] + r[2] and r[1] <= y <= r[1] + r[3]


def _in_round(x, y, r, rad):
    cx = min(max(x, r[0] + rad), r[0] + r[2] - rad)
    cy = min(max(y, r[1] + rad), r[1] + r[3] - rad)
    return _in_rect(x, y, r) and (x - cx) ** 2 + (y - cy) ** 2 <= rad * rad


def _in_poly(x, y, pts):
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def sample(x, y):
    """Colour (r, g, b, a) of the logo at a point of the unit square."""
    if not _in_round(x, y, (0, 0, 1, 1), 0.22):
        return (0, 0, 0, 0)
    grad = _mix(BLUE, CYAN, (x + y) / 2.0)
    for p in PANES:
        if _in_round(x, y, p, 0.018):
            return grad + (255,)
    if _in_round(x, y, USB_PLUG, 0.008):
        return METAL + (255,)
    if _in_round(x, y, USB_BODY, 0.03):
        return _mix(grad, (255, 255, 255), 0.12) + (255,)
    if _in_poly(x, y, ANVIL):
        return _mix(grad, BG, 0.15 + 0.35 * max(0.0, (y - 0.64) / 0.24)) + (255,)
    return _mix(BG, (22, 36, 64), (x + y) / 2.2) + (255,)


def render_logo(size=64, ss=3):
    """Supersampled RGBA bytes of the logo, size x size pixels."""
    out = bytearray()
    n = ss * ss
    for py in range(size):
        for px in range(size):
            acc = [0.0, 0.0, 0.0, 0.0]
            for sy in range(ss):
                for sx in range(ss):
                    r, g, b, a = sample((px + (sx + .5) / ss) / size, (py + (sy + .5) / ss) / size)
                    acc[0] += r * a
                    acc[1] += g * a
                    acc[2] += b * a
                    acc[3] += a
            if acc[3] == 0:
                out += b"\x00\x00\x00\x00"
            else:
                out += bytes([int(acc[0] / acc[3]), int(acc[1] / acc[3]), int(acc[2] / acc[3]),
                              int(acc[3] / n)])
    return bytes(out)


def icon_png_bytes(size=64):
    """PNG bytes for a window icon, generated at runtime."""
    return encode_png(size, size, render_logo(size, 3))


def _hex(c):
    return "#%02x%02x%02x" % tuple(c)


def logo_svg():
    s = 512.0
    f = lambda v: "%.1f" % (v * s)
    rect = lambda r, rad, fill: ('<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s"/>'
                                 % (f(r[0]), f(r[1]), f(r[2]), f(r[3]), f(rad), fill))
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512" role="img" '
        'aria-label="Windows USB Forge logo">',
        '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="%s"/><stop offset="1" stop-color="%s"/></linearGradient>'
        '<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="%s"/><stop offset="1" stop-color="#162440"/></linearGradient></defs>'
        % (_hex(BLUE), _hex(CYAN), _hex(BG)),
        '<rect width="512" height="512" rx="%s" fill="url(#bg)"/>' % f(0.22),
    ]
    parts += [rect(p, 0.018, "url(#g)") for p in PANES]
    parts.append(rect(USB_PLUG, 0.008, _hex(METAL)))
    parts.append(rect(USB_BODY, 0.03, "url(#g)"))
    parts.append('<polygon points="%s" fill="url(#g)" opacity="0.8"/>'
                 % " ".join("%s,%s" % (f(x), f(y)) for x, y in ANVIL))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"

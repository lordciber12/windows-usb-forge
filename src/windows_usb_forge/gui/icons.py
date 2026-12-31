"""Vector icons drawn on a tkinter Canvas. draw(canvas, name, cx, cy, size, color, tag) -> items."""

NAMES = ("window", "usb", "shield", "chip", "check", "warning", "download", "disk", "arrow",
         "globe", "hammer")


def _p(cx, cy, s, pts):
    """Map unit coordinates (-1..1) to canvas coordinates."""
    out = []
    for x, y in pts:
        out += [cx + x * s / 2.0, cy + y * s / 2.0]
    return out


def draw(c, name, cx, cy, size=32, color="#ffffff", tag=None):
    if name not in NAMES:
        raise ValueError("unknown icon: %s" % name)
    tags = (tag,) if tag else ()
    w = max(2, int(size / 12))
    ids = []
    line = lambda pts, **k: ids.append(c.create_line(*_p(cx, cy, size, pts), fill=color, width=w,
                                                     capstyle="round", joinstyle="round", tags=tags, **k))
    rect = lambda a, b, **k: ids.append(c.create_rectangle(*_p(cx, cy, size, [a, b]), tags=tags, **k))
    poly = lambda pts, **k: ids.append(c.create_polygon(*_p(cx, cy, size, pts), tags=tags, **k))
    oval = lambda a, b, **k: ids.append(c.create_oval(*_p(cx, cy, size, [a, b]), tags=tags, **k))
    if name == "window":   # generic four-pane window
        for ox in (-0.9, 0.06):
            for oy in (-0.9, 0.06):
                rect((ox, oy), (ox + 0.84, oy + 0.84), fill=color, outline="")
    elif name == "usb":
        rect((-0.3, -0.2), (0.3, 0.9), outline=color, width=w)
        rect((-0.18, -0.9), (0.18, -0.2), fill=color, outline="")
        rect((-0.1, -0.78), (-0.04, -0.6), fill="#0b1220", outline="")
        rect((0.04, -0.78), (0.1, -0.6), fill="#0b1220", outline="")
    elif name == "shield":
        poly([(0, -0.95), (0.8, -0.6), (0.7, 0.3), (0, 0.95), (-0.7, 0.3), (-0.8, -0.6)],
             outline=color, fill="", width=w)
        line([(-0.3, 0.0), (-0.05, 0.28), (0.35, -0.25)])
    elif name == "chip":
        rect((-0.55, -0.55), (0.55, 0.55), outline=color, width=w)
        rect((-0.25, -0.25), (0.25, 0.25), fill=color, outline="")
        for p in (-0.3, 0.0, 0.3):
            line([(p, -0.55), (p, -0.9)])
            line([(p, 0.55), (p, 0.9)])
            line([(-0.55, p), (-0.9, p)])
            line([(0.55, p), (0.9, p)])
    elif name == "check":
        line([(-0.75, 0.05), (-0.25, 0.6), (0.8, -0.6)])
    elif name == "warning":
        poly([(0, -0.9), (0.95, 0.8), (-0.95, 0.8)], outline=color, fill="", width=w)
        line([(0, -0.3), (0, 0.25)])
        oval((-0.06, 0.45), (0.06, 0.57), fill=color, outline="")
    elif name == "download":
        line([(0, -0.85), (0, 0.4)])
        line([(-0.5, -0.1), (0, 0.45), (0.5, -0.1)])
        line([(-0.8, 0.85), (0.8, 0.85)])
    elif name == "disk":
        rect((-0.9, -0.35), (0.9, 0.55), outline=color, width=w)
        oval((0.5, 0.05), (0.7, 0.25), fill=color, outline="")
        line([(-0.7, 0.15), (0.1, 0.15)])
    elif name == "arrow":
        line([(-0.8, 0), (0.8, 0)])
        line([(0.2, -0.6), (0.8, 0), (0.2, 0.6)])
    elif name == "globe":
        oval((-0.9, -0.9), (0.9, 0.9), outline=color, width=w)
        oval((-0.4, -0.9), (0.4, 0.9), outline=color, width=w)
        line([(-0.9, 0), (0.9, 0)])
    elif name == "hammer":
        rect((-0.8, -0.85), (0.3, -0.25), fill=color, outline="")
        line([(-0.25, -0.25), (-0.25, 0.9)])
        line([(0.3, -0.55), (0.8, -0.55)])
    return ids

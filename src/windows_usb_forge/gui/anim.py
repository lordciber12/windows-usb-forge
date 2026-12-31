"""Pure animation helpers (no tkinter): easing, colour blending, tweens."""


def clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


def lerp(a, b, f):
    return a + (b - a) * f


def linear(t):
    return clamp(t)


def ease_in_out_cubic(t):
    t = clamp(t)
    return 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2


def ease_out_cubic(t):
    t = clamp(t)
    return 1 - pow(1 - t, 3)


def ease_out_quad(t):
    t = clamp(t)
    return 1 - (1 - t) * (1 - t)


EASINGS = {"linear": linear, "in_out": ease_in_out_cubic, "out": ease_out_cubic, "out_quad": ease_out_quad}


def hex_to_rgb(color):
    c = color.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6:
        raise ValueError("bad colour: %r" % (color,))
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(int(round(clamp(v, 0, 255))) for v in rgb)


def blend(c1, c2, f):
    """Blend two '#rrggbb' colours; f=0 gives c1, f=1 gives c2."""
    f = clamp(f)
    a, b = hex_to_rgb(c1), hex_to_rgb(c2)
    return rgb_to_hex(lerp(a[i], b[i], f) for i in range(3))


class Tween(object):
    """Time-based value from start to end over `duration` seconds. Caller supplies the clock."""

    def __init__(self, start, end, duration, easing=ease_in_out_cubic, t0=0.0):
        self.start, self.end, self.duration, self.easing, self.t0 = start, end, duration, easing, t0

    def progress(self, now):
        if self.duration <= 0:
            return 1.0
        return clamp((now - self.t0) / self.duration)

    def value(self, now):
        return lerp(self.start, self.end, self.easing(self.progress(now)))

    def done(self, now):
        return self.progress(now) >= 1.0

    def retarget(self, end, now, duration=None):
        """Start moving to a new end from the current value (no jump)."""
        self.start, self.end, self.t0 = self.value(now), end, now
        if duration is not None:
            self.duration = duration


def approach(current, target, dt, rate=8.0):
    """Exponential smoothing step; frame-rate independent. Snaps when very close."""
    if dt <= 0:
        return current
    k = 1.0 - pow(2.718281828459045, -rate * dt)
    nxt = current + (target - current) * k
    return target if abs(target - nxt) < 1e-3 else nxt

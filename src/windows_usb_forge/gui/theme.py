"""Dark palette and ttk styles."""

COLORS = {
    "bg": "#0b1220", "panel": "#101a2e", "card": "#14213a", "card_hover": "#1a2b4c",
    "border": "#22345a", "text": "#e8eefc", "muted": "#8fa3c8", "accent": "#2d8cff",
    "accent2": "#19d3c5", "ok": "#2ecc71", "warn": "#f5a623", "bad": "#ff5c6c",
    "btn": "#1d3157", "btn_hover": "#27447a",
}
FONT = "Segoe UI"
FONT_FALLBACK = ("Segoe UI", "Noto Sans", "DejaVu Sans", "Helvetica")
STATUS_COLORS = {"pass": "ok", "ok": "ok", "match": "ok", "warn": "warn", "fail": "bad",
                 "mismatch": "bad", "not_compared": "warn", "todo": "muted"}


def color(name):
    return COLORS.get(name, name)


def status_color(status):
    return COLORS[STATUS_COLORS.get(status, "muted")]


def font(size=11, weight="normal"):
    return (FONT, size, weight)


def apply_ttk(root):
    """Configure ttk widgets for the dark look. Needs a live tkinter root."""
    from tkinter import ttk
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except Exception:
        pass
    c = COLORS
    st.configure(".", background=c["bg"], foreground=c["text"], fieldbackground=c["card"],
                 bordercolor=c["border"], lightcolor=c["border"], darkcolor=c["border"], font=font())
    st.configure("TFrame", background=c["bg"])
    st.configure("TLabel", background=c["bg"], foreground=c["text"])
    st.configure("TEntry", fieldbackground=c["card"], foreground=c["text"], insertcolor=c["text"])
    st.configure("TCheckbutton", background=c["bg"], foreground=c["text"])
    st.map("TCheckbutton", background=[("active", c["bg"])])
    st.configure("TCombobox", fieldbackground=c["card"], foreground=c["text"], background=c["btn"])
    return st

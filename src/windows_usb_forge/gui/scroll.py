"""Small vertically scrollable frame for pages whose content can be taller than the window."""
import tkinter as tk

from .theme import COLORS as C


def scroll_area(parent, padx=36):
    """Pack a scrollable area into `parent`; returns (inner frame, canvas)."""
    holder = tk.Frame(parent, bg=C["bg"])
    holder.pack(fill="both", expand=True, padx=padx)
    cv = tk.Canvas(holder, bg=C["bg"], highlightthickness=0, bd=0)
    sb = tk.Scrollbar(holder, orient="vertical", command=cv.yview)
    cv.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    cv.pack(side="left", fill="both", expand=True)
    inner = tk.Frame(cv, bg=C["bg"])
    win = cv.create_window(0, 0, window=inner, anchor="nw")
    inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
    cv.bind("<Configure>", lambda e: cv.itemconfigure(win, width=e.width))
    for widget in (cv, inner):
        widget.bind("<MouseWheel>", lambda e: cv.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        widget.bind("<Button-4>", lambda e: cv.yview_scroll(-1, "units"))
        widget.bind("<Button-5>", lambda e: cv.yview_scroll(1, "units"))
    return inner, cv

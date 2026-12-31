"""Worker-thread helpers shared by the page controllers (no tkinter).

Workers never touch widgets or wizard state: they put events on a queue and the UI
thread applies them in drain(). `spawn` is injectable so tests can run jobs inline.
"""
import queue
import threading


def spawn_thread(fn):
    th = threading.Thread(target=fn, daemon=True)
    th.start()
    return th


def spawn_inline(fn):
    fn()


class Mailbox(object):
    def __init__(self):
        self._q = queue.Queue()

    def put(self, *event):
        self._q.put(event)

    def drain(self):
        out = []
        while True:
            try:
                out.append(self._q.get_nowait())
            except queue.Empty:
                return out

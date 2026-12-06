"""Hand the newest frames to live viewers, without ever slowing the clock.

The clock thread publishes, each tick, the researcher's frame plus one view per
agent that someone is currently watching as a player. Each viewer's connection
thread waits for a newer frame than the one it last sent. A viewer that falls
behind simply skips frames (live viewing shows the present; replay is for the
past). With no viewers this costs one assignment per tick.

`watch(identity)` registers a player viewer, so the service knows whose views
to render; views are computed only for agents being watched.
"""
import threading
from collections import Counter
from contextlib import contextmanager


class Broadcast:
    def __init__(self):
        self.condition = threading.Condition()
        self.frame = None
        self.views = {}
        self.watchers = Counter()
        self.closed = False

    def publish(self, frame, views=None):
        with self.condition:
            self.frame = frame
            self.views = views or {}
            self.condition.notify_all()

    def watched(self):
        with self.condition:
            return [identity for identity, n in self.watchers.items() if n > 0]

    @contextmanager
    def watch(self, identity):
        with self.condition:
            self.watchers[identity] += 1
        try:
            yield
        finally:
            with self.condition:
                self.watchers[identity] -= 1
                if self.watchers[identity] <= 0:
                    del self.watchers[identity]

    def next_after(self, tick, viewer=None, timeout=15):
        """The newest frame (or this viewer's view) with a later tick, or None on timeout or shutdown."""
        def latest():
            return self.frame if viewer is None else self.views.get(viewer)
        with self.condition:
            self.condition.wait_for(lambda: self.closed or (latest() and latest()['t'] > tick), timeout)
            found = latest()
            if self.closed or not found or found['t'] <= tick:
                return None
            return found

    def close(self):
        with self.condition:
            self.closed = True
            self.condition.notify_all()

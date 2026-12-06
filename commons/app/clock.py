"""A monotonic real-time clock that never waits for agent decisions.

Only a researcher can pause it (god mode). While paused, no time passes for
anyone; `Service.step` advances one tick by hand."""
import threading
import time


class SimulationClock:
    def __init__(self, service):
        self.service = service
        self.condition = threading.Condition()
        settings = service.clock_settings()
        self.seconds = settings['tick_seconds']
        self.paused = settings.get('paused', False)
        self.deadline = None
        self.stopped = False
        self.error = None
        self.thread = threading.Thread(target=self._run, name='commons-clock', daemon=True)
        service.clock = self

    def start(self):
        with self.condition:
            self.deadline = time.monotonic() + self.seconds
        self.thread.start()

    def set_interval(self, seconds):
        with self.condition:
            self.seconds = seconds
            self.deadline = time.monotonic() + seconds
            self.condition.notify_all()

    def set_paused(self, paused):
        with self.condition:
            self.paused = paused
            self.deadline = time.monotonic() + self.seconds
            self.condition.notify_all()

    def status(self):
        with self.condition:
            return {'running': self.thread.is_alive() and not self.stopped and self.error is None,
                    'tick_seconds': self.seconds, 'paused': self.paused,
                    'next_tick_in_seconds': None if self.paused or not self.deadline
                    else max(0, self.deadline - time.monotonic()),
                    'error': self.error}

    def stop(self):
        with self.condition:
            self.stopped = True
            self.condition.notify_all()
        if self.thread.is_alive():
            self.thread.join(timeout=15)

    def _run(self):
        try:
            while True:
                with self.condition:
                    if self.stopped:
                        return
                    if self.paused:
                        self.condition.wait()
                        continue
                    remaining = self.deadline - time.monotonic()
                    if remaining > 0:
                        self.condition.wait(timeout=remaining)
                        continue
                    # Advance from the scheduled deadline, not processing completion:
                    # delayed ticks catch up sequentially instead of drifting/skipping.
                    self.deadline += self.seconds
                self.service.advance_tick()
        except Exception as error:
            with self.condition:
                self.error = f'{type(error).__name__}: {error}'

"""The record of what happened, and who may know it.

audience=None means public (anyone may read it, e.g. the clock ticking).
Otherwise it lists the internal ids of agents who perceived the event. Before an
agent reads an event, other agents' ids in it are replaced by faces
(see senses/observation.py).
"""
from typing import NamedTuple, Optional


class Event(NamedTuple):
    kind: str
    actor: Optional[str]
    data: dict
    audience: Optional[list] = None
    # A spot {x, y} where the event can be seen. Whoever sees that cell at the
    # time is added to the audience (tick.py does this, since it needs the senses).
    seen_at: Optional[dict] = None

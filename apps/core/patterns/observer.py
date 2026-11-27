"""Observer pattern (behavioral) - publishing application events.

Problem
    When something happens (a user rates a recipe) several independent
    reactions are needed: recalculate the recipe's average rating, refresh
    the cached "popular recipes" list, write an audit log entry. If the code
    that saves the rating called each of these directly, it would depend on
    all of them, and every new reaction would mean editing it.

Solution
    The code that saves the rating only *publishes an event* to an
    :class:`EventManager` (the *Subject*). Objects interested in that event
    (*Observers*) subscribe once at startup and are notified automatically.
    The publisher does not know who is listening.

Participants
    Subject           EventManager (subscribe / unsubscribe / notify)
    Observer          Observer (abstract, method ``update(event)``)
    Event             Event (base dataclass); e.g. RatingSubmitted
    Concrete observers apps/reviews/observers.py
"""

import logging
from abc import ABC, abstractmethod
from collections import defaultdict
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Event:
    """Base class for events. Subclasses add the event's data as fields."""


class Observer(ABC):
    """Something that reacts to events it subscribed to."""

    @abstractmethod
    def update(self, event: Event) -> None:
        """Handle a published event."""


class EventManager:
    """Subject: keeps observer lists per event type and notifies them.

    Observers are called synchronously, in subscription order. If an observer
    raises, the exception propagates to the publisher - so when the publisher
    runs inside a database transaction, the whole operation is rolled back
    and data never ends up half-updated.
    """

    def __init__(self) -> None:
        self._observers: dict[type[Event], list[Observer]] = defaultdict(list)

    def subscribe(self, event_type: type[Event], observer: Observer) -> None:
        if observer not in self._observers[event_type]:
            self._observers[event_type].append(observer)

    def unsubscribe(self, event_type: type[Event], observer: Observer) -> None:
        if observer in self._observers[event_type]:
            self._observers[event_type].remove(observer)

    def observers_for(self, event_type: type[Event]) -> list[Observer]:
        return list(self._observers[event_type])

    def notify(self, event: Event) -> None:
        observers = self._observers.get(type(event), [])
        logger.debug("Publishing %s to %d observer(s)", type(event).__name__, len(observers))
        for observer in list(observers):
            observer.update(event)


# The application-wide event manager. Apps subscribe their observers to it in
# AppConfig.ready(); services publish to it. Tests can create their own
# EventManager instances for isolation.
_event_manager = EventManager()


def get_event_manager() -> EventManager:
    return _event_manager

"""Observer pattern: EventManager (subject) behaviour in isolation."""

from dataclasses import dataclass

import pytest

from apps.core.patterns.observer import Event, EventManager, Observer

pytestmark = pytest.mark.unit


@dataclass(frozen=True)
class SomethingHappened(Event):
    value: int


@dataclass(frozen=True)
class SomethingElse(Event):
    pass


class RecordingObserver(Observer):
    def __init__(self, name, log):
        self.name = name
        self.log = log

    def update(self, event):
        self.log.append((self.name, event))


def test_notify_calls_subscribers_in_order():
    log = []
    manager = EventManager()
    manager.subscribe(SomethingHappened, RecordingObserver("first", log))
    manager.subscribe(SomethingHappened, RecordingObserver("second", log))

    event = SomethingHappened(value=1)
    manager.notify(event)

    assert log == [("first", event), ("second", event)]


def test_observers_only_receive_their_event_type():
    log = []
    manager = EventManager()
    manager.subscribe(SomethingElse, RecordingObserver("other", log))

    manager.notify(SomethingHappened(value=1))

    assert log == []


def test_unsubscribe_stops_notifications():
    log = []
    manager = EventManager()
    observer = RecordingObserver("o", log)
    manager.subscribe(SomethingHappened, observer)
    manager.unsubscribe(SomethingHappened, observer)

    manager.notify(SomethingHappened(value=1))

    assert log == []


def test_subscribing_twice_does_not_duplicate():
    log = []
    manager = EventManager()
    observer = RecordingObserver("o", log)
    manager.subscribe(SomethingHappened, observer)
    manager.subscribe(SomethingHappened, observer)

    manager.notify(SomethingHappened(value=1))

    assert len(log) == 1


def test_notify_without_observers_is_harmless():
    EventManager().notify(SomethingHappened(value=1))


def test_observer_errors_propagate_to_publisher():
    class Failing(Observer):
        def update(self, event):
            raise RuntimeError("boom")

    manager = EventManager()
    manager.subscribe(SomethingHappened, Failing())
    with pytest.raises(RuntimeError):
        manager.notify(SomethingHappened(value=1))

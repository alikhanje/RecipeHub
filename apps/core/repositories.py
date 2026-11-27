"""Base class of the Data Access Layer (Repository pattern).

Why a repository layer on top of the Django ORM?
    * Services and views never build queries themselves; they ask a
      repository for "popular recipes" or "a user's favorites". Query details
      (select_related, annotations, ordering) live in one place.
    * Business logic can be unit-tested by passing a fake repository.
    * All queries go through the ORM, which always uses parameterized SQL, so
      user input is never concatenated into a query string.

Concrete repositories live in each app's ``repositories.py``.
"""

from typing import Any

from django.db import models


class BaseRepository:
    """Generic CRUD operations shared by all repositories.

    Subclasses set ``model`` and may override ``get_queryset`` to add
    default ``select_related`` / ``prefetch_related`` calls.
    """

    model: type[models.Model]

    def get_queryset(self) -> models.QuerySet:
        return self.model._default_manager.all()

    def get_by_id(self, pk: Any) -> models.Model | None:
        """Return the object with this primary key, or ``None``."""
        return self.get_queryset().filter(pk=pk).first()

    def list_all(self) -> models.QuerySet:
        return self.get_queryset()

    def count(self) -> int:
        return self.get_queryset().count()

    def create(self, **fields: Any) -> models.Model:
        return self.model._default_manager.create(**fields)

    def update(self, instance: models.Model, **fields: Any) -> models.Model:
        """Set the given fields and save only those columns."""
        for name, value in fields.items():
            setattr(instance, name, value)
        instance.save(update_fields=list(fields))
        return instance

    def delete(self, instance: models.Model) -> None:
        instance.delete()

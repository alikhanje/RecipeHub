"""Reusable, framework-independent design-pattern building blocks.

Concrete uses of these patterns live in the apps that need them:

* Singleton  - ``apps.core.config.ConfigurationService``
* Observer   - ``apps.reviews.observers`` (rating events)
* Factory Method - ``apps.recipes.factories``
* Adapter    - ``apps.recipes.adapters``
* Strategy   - ``apps.recommendations.strategies``
"""

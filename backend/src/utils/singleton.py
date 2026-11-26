import threading


class Singleton(type):
    """
    All classes that inherit from Singleton will have only one instance
    https://refactoring.guru/fr/design-patterns/singleton
    """

    _instances = {}
    _lock = threading.RLock()

    def __call__(cls, *args, **kwargs):
        """Return the cached singleton instance, creating it thread-safely on first call."""
        instance = cls._instances.get(cls)
        if instance is not None:
            return instance
        with Singleton._lock:
            instance = cls._instances.get(cls)
            if instance is None:
                instance = super().__call__(*args, **kwargs)
                cls._instances[cls] = instance
        return instance

class Singleton(type):
    """
    All classes that inherit from Singleton will have only one instance
    https://refactoring.guru/fr/design-patterns/singleton
    """

    _instances = {}

    def __call__(cls, *args, **kwargs):
        """Return the cached singleton instance, creating it on first call."""
        if cls not in cls._instances:
            instance = super().__call__(*args, **kwargs)
            cls._instances[cls] = instance
        return cls._instances[cls]

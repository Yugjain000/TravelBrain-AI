"""Exceptions shared by the provider layer and the agents."""


class ProviderError(Exception):
    """A data provider failed. ``transient`` says whether a retry may help."""

    def __init__(self, message: str, transient: bool = False):
        super().__init__(message)
        self.transient = transient


class NotConfigured(ProviderError):
    """No provider (or no API key) is set up for this capability."""

    def __init__(self, message: str):
        super().__init__(message, transient=False)


class ParseError(Exception):
    """The model's reply could not be turned into a trip request."""

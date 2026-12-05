"""Typed failures raised by services. api/errors.py turns each into the contract's error JSON."""


class GeocodeFailedError(Exception):
    def __init__(self, fields: dict[str, str]) -> None:
        names = " and ".join(fields)
        super().__init__(f"Could not find the {names}.")
        self.fields = fields


class NoRouteError(Exception):
    def __init__(self) -> None:
        super().__init__("No truck route was found between these places.")


class UpstreamError(Exception):
    """An external API failed, timed out or answered with something unusable."""


class HeatmapNotFoundError(Exception):
    def __init__(self) -> None:
        super().__init__("This heatmap has expired. Search again to refresh it.")

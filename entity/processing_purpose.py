class ProcessingPurpose:
    """Entity representing a record in the processing_purpose table."""

    def __init__(
        self,
        purpose_id: int | None = None,
        purpose_name: str | None = None,
        description: str | None = None,
    ) -> None:
        self._purpose_id = purpose_id
        self._purpose_name = purpose_name
        self._description = description

    @property
    def purpose_id(self) -> int | None:
        return self._purpose_id

    @purpose_id.setter
    def purpose_id(self, value: int | None) -> None:
        self._purpose_id = value

    @property
    def purpose_name(self) -> str | None:
        return self._purpose_name

    @purpose_name.setter
    def purpose_name(self, value: str | None) -> None:
        self._purpose_name = value

    @property
    def description(self) -> str | None:
        return self._description

    @description.setter
    def description(self, value: str | None) -> None:
        self._description = value

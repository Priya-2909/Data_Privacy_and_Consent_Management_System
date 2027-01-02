class PurposeDataCategory:
    """Entity representing a record in the purpose_data_category table."""

    def __init__(
        self,
        purpose_id: int | None = None,
        category_id: int | None = None,
    ) -> None:
        self._purpose_id = purpose_id
        self._category_id = category_id

    @property
    def purpose_id(self) -> int | None:
        return self._purpose_id

    @purpose_id.setter
    def purpose_id(self, value: int | None) -> None:
        self._purpose_id = value

    @property
    def category_id(self) -> int | None:
        return self._category_id

    @category_id.setter
    def category_id(self, value: int | None) -> None:
        self._category_id = value

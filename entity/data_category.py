class DataCategory:
    """Entity representing a record in the data_category table."""

    def __init__(
        self,
        category_id: int | None = None,
        category_name: str | None = None,
        description: str | None = None,
    ) -> None:
        self._category_id = category_id
        self._category_name = category_name
        self._description = description

    @property
    def category_id(self) -> int | None:
        return self._category_id

    @category_id.setter
    def category_id(self, value: int | None) -> None:
        self._category_id = value

    @property
    def category_name(self) -> str | None:
        return self._category_name

    @category_name.setter
    def category_name(self, value: str | None) -> None:
        self._category_name = value

    @property
    def description(self) -> str | None:
        return self._description

    @description.setter
    def description(self, value: str | None) -> None:
        self._description = value

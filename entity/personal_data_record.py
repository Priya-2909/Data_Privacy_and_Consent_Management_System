from datetime import datetime


class PersonalDataRecord:
    """Entity representing a record in the personal_data_record table."""

    def __init__(
        self,
        record_id: int | None = None,
        principal_id: int | None = None,
        purpose_id: int | None = None,
        category_id: int | None = None,
        data_value: str | None = None,
        collected_at: datetime | None = None,
        erased_at: datetime | None = None,
    ) -> None:
        self._record_id = record_id
        self._principal_id = principal_id
        self._purpose_id = purpose_id
        self._category_id = category_id
        self._data_value = data_value
        self._collected_at = collected_at
        self._erased_at = erased_at

    @property
    def record_id(self) -> int | None:
        return self._record_id

    @record_id.setter
    def record_id(self, value: int | None) -> None:
        self._record_id = value

    @property
    def principal_id(self) -> int | None:
        return self._principal_id

    @principal_id.setter
    def principal_id(self, value: int | None) -> None:
        self._principal_id = value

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

    @property
    def data_value(self) -> str | None:
        return self._data_value

    @data_value.setter
    def data_value(self, value: str | None) -> None:
        self._data_value = value

    @property
    def collected_at(self) -> datetime | None:
        return self._collected_at

    @collected_at.setter
    def collected_at(self, value: datetime | None) -> None:
        self._collected_at = value

    @property
    def erased_at(self) -> datetime | None:
        return self._erased_at

    @erased_at.setter
    def erased_at(self, value: datetime | None) -> None:
        self._erased_at = value

from datetime import datetime


class DataPrincipal:
    """Entity representing a record in the data_principal table."""

    def __init__(
        self,
        principal_id: int | None = None,
        full_name: str | None = None,
        email: str | None = None,
        registered_at: datetime | None = None,
        erased_at: datetime | None = None,
    ) -> None:
        self._principal_id = principal_id
        self._full_name = full_name
        self._email = email
        self._registered_at = registered_at
        self._erased_at = erased_at

    @property
    def principal_id(self) -> int | None:
        return self._principal_id

    @principal_id.setter
    def principal_id(self, value: int | None) -> None:
        self._principal_id = value

    @property
    def full_name(self) -> str | None:
        return self._full_name

    @full_name.setter
    def full_name(self, value: str | None) -> None:
        self._full_name = value

    @property
    def email(self) -> str | None:
        return self._email

    @email.setter
    def email(self, value: str | None) -> None:
        self._email = value

    @property
    def registered_at(self) -> datetime | None:
        return self._registered_at

    @registered_at.setter
    def registered_at(self, value: datetime | None) -> None:
        self._registered_at = value

    @property
    def erased_at(self) -> datetime | None:
        return self._erased_at

    @erased_at.setter
    def erased_at(self, value: datetime | None) -> None:
        self._erased_at = value

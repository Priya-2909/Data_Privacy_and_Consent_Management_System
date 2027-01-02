from datetime import datetime


class ConsentRecord:
    """Entity representing a record in the consent_record table."""

    def __init__(
        self,
        consent_id: int | None = None,
        principal_id: int | None = None,
        purpose_id: int | None = None,
        consent_status: str | None = None,
        granted_at: datetime | None = None,
        expires_at: datetime | None = None,
        withdrawn_at: datetime | None = None,
    ) -> None:
        self._consent_id = consent_id
        self._principal_id = principal_id
        self._purpose_id = purpose_id
        self._consent_status = consent_status
        self._granted_at = granted_at
        self._expires_at = expires_at
        self._withdrawn_at = withdrawn_at

    @property
    def consent_id(self) -> int | None:
        return self._consent_id

    @consent_id.setter
    def consent_id(self, value: int | None) -> None:
        self._consent_id = value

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
    def consent_status(self) -> str | None:
        return self._consent_status

    @consent_status.setter
    def consent_status(self, value: str | None) -> None:
        self._consent_status = value

    @property
    def granted_at(self) -> datetime | None:
        return self._granted_at

    @granted_at.setter
    def granted_at(self, value: datetime | None) -> None:
        self._granted_at = value

    @property
    def expires_at(self) -> datetime | None:
        return self._expires_at

    @expires_at.setter
    def expires_at(self, value: datetime | None) -> None:
        self._expires_at = value

    @property
    def withdrawn_at(self) -> datetime | None:
        return self._withdrawn_at

    @withdrawn_at.setter
    def withdrawn_at(self, value: datetime | None) -> None:
        self._withdrawn_at = value

class RetentionPolicy:
    """Entity representing a record in the retention_policy table."""

    def __init__(
        self,
        policy_id: int | None = None,
        purpose_id: int | None = None,
        retention_days: int | None = None,
        is_legal_retention: bool | None = None,
        legal_reason: str | None = None,
    ) -> None:
        self._policy_id = policy_id
        self._purpose_id = purpose_id
        self._retention_days = retention_days
        self._is_legal_retention = is_legal_retention
        self._legal_reason = legal_reason

    @property
    def policy_id(self) -> int | None:
        return self._policy_id

    @policy_id.setter
    def policy_id(self, value: int | None) -> None:
        self._policy_id = value

    @property
    def purpose_id(self) -> int | None:
        return self._purpose_id

    @purpose_id.setter
    def purpose_id(self, value: int | None) -> None:
        self._purpose_id = value

    @property
    def retention_days(self) -> int | None:
        return self._retention_days

    @retention_days.setter
    def retention_days(self, value: int | None) -> None:
        self._retention_days = value

    @property
    def is_legal_retention(self) -> bool | None:
        return self._is_legal_retention

    @is_legal_retention.setter
    def is_legal_retention(self, value: bool | None) -> None:
        self._is_legal_retention = value

    @property
    def legal_reason(self) -> str | None:
        return self._legal_reason

    @legal_reason.setter
    def legal_reason(self, value: str | None) -> None:
        self._legal_reason = value

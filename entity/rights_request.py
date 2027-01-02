from datetime import datetime


class RightsRequest:
    """Entity representing a record in the rights_request table.

    due_at holds the value computed by SQL Server (not calculated here).
    """

    def __init__(
        self,
        request_id: int | None = None,
        principal_id: int | None = None,
        request_type: str | None = None,
        request_status: str | None = None,
        requested_at: datetime | None = None,
        due_at: datetime | None = None,
        completed_at: datetime | None = None,
        rejected_at: datetime | None = None,
        escalated_at: datetime | None = None,
        rejection_reason: str | None = None,
    ) -> None:
        self._request_id = request_id
        self._principal_id = principal_id
        self._request_type = request_type
        self._request_status = request_status
        self._requested_at = requested_at
        self._due_at = due_at
        self._completed_at = completed_at
        self._rejected_at = rejected_at
        self._escalated_at = escalated_at
        self._rejection_reason = rejection_reason

    @property
    def request_id(self) -> int | None:
        return self._request_id

    @request_id.setter
    def request_id(self, value: int | None) -> None:
        self._request_id = value

    @property
    def principal_id(self) -> int | None:
        return self._principal_id

    @principal_id.setter
    def principal_id(self, value: int | None) -> None:
        self._principal_id = value

    @property
    def request_type(self) -> str | None:
        return self._request_type

    @request_type.setter
    def request_type(self, value: str | None) -> None:
        self._request_type = value

    @property
    def request_status(self) -> str | None:
        return self._request_status

    @request_status.setter
    def request_status(self, value: str | None) -> None:
        self._request_status = value

    @property
    def requested_at(self) -> datetime | None:
        return self._requested_at

    @requested_at.setter
    def requested_at(self, value: datetime | None) -> None:
        self._requested_at = value

    @property
    def due_at(self) -> datetime | None:
        return self._due_at

    @due_at.setter
    def due_at(self, value: datetime | None) -> None:
        self._due_at = value

    @property
    def completed_at(self) -> datetime | None:
        return self._completed_at

    @completed_at.setter
    def completed_at(self, value: datetime | None) -> None:
        self._completed_at = value

    @property
    def rejected_at(self) -> datetime | None:
        return self._rejected_at

    @rejected_at.setter
    def rejected_at(self, value: datetime | None) -> None:
        self._rejected_at = value

    @property
    def escalated_at(self) -> datetime | None:
        return self._escalated_at

    @escalated_at.setter
    def escalated_at(self, value: datetime | None) -> None:
        self._escalated_at = value

    @property
    def rejection_reason(self) -> str | None:
        return self._rejection_reason

    @rejection_reason.setter
    def rejection_reason(self, value: str | None) -> None:
        self._rejection_reason = value

class PrivacyException(Exception):
    """Base exception for all Data Privacy and Consent Management System errors."""


class ConsentNotPermittedException(PrivacyException):
    """Raised when processing is attempted without valid active consent."""


class ConsentWithdrawalException(PrivacyException):
    """Raised when a consent withdrawal cannot be completed."""


class RequestDeadlineExceededException(PrivacyException):
    """Raised when a rights request has exceeded its statutory deadline."""


class LegalRetentionException(PrivacyException):
    """Raised when an erasure is blocked by a legal retention policy."""


class RecordNotFoundException(PrivacyException):
    """Raised when a requested record cannot be found."""


class InvalidInputException(PrivacyException):
    """Raised when supplied input values are missing or invalid."""


class InvalidRequestStatusException(PrivacyException):
    """Raised when a rights request status transition is not allowed."""


class DuplicateRecordException(PrivacyException):
    """Raised when creating a record would violate a uniqueness rule."""


class DatabaseOperationException(PrivacyException):
    """Raised when a relational database operation fails."""


class ActivityLogException(PrivacyException):
    """Raised when a MongoDB activity log operation fails."""

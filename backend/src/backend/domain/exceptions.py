class DocumentValidationError(ValueError):
    """Base exception for document validation failures."""


class InvalidFilenameError(DocumentValidationError):
    """The provided filename is invalid."""


class UnsupportedFileTypeError(DocumentValidationError):
    """The document extension is not supported."""


class EmptyFileError(DocumentValidationError):
    """The uploaded document contains no data."""


class FileTooLargeError(DocumentValidationError):
    """The uploaded document exceeds the configured size limit."""


class InvalidFileContentError(DocumentValidationError):
    """The document content does not match its expected format."""


class ArchiveLimitExceededError(DocumentValidationError):
    """The archive exceeds configured safety limits."""


class InvalidStoragePathError(ValueError):
    """The provided storage key is invalid or unsafe."""

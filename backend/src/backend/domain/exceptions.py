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


class DocumentProcessingError(DocumentValidationError):
    """Base exception for document processing rejections."""


class InvalidDocumentError(DocumentProcessingError):
    """The document cannot be processed as a supported format."""


class ProcessingLimitExceededError(DocumentProcessingError):
    """The document exceeds configured processing limits."""


class EncryptedPdfError(DocumentProcessingError):
    """Encrypted PDF documents are not supported."""


class EmptyWorkbookError(DocumentProcessingError):
    """The workbook does not contain any non-empty cells."""


class JobNotFoundError(LookupError):
    """The requested processing job does not exist."""


class InvalidJobStateError(ValueError):
    """The requested operation is not allowed for this job."""


class RetryableJobError(RuntimeError):
    """A temporary processing failure requires another attempt."""


class JobPublicationError(RuntimeError):
    """The processing job was persisted but publication is unconfirmed."""

    def __init__(self, job_id: str) -> None:
        self.job_id = job_id

        super().__init__(f"Publication unconfirmed for job {job_id}")

export interface ErrorResponse {
  code: string;
  message: string;
  job_id: string | null;
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
    public readonly requestId: string | null,
    public readonly jobId: string | null = null,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export function isErrorResponse(value: unknown): value is ErrorResponse {
  return (
    typeof value === 'object' &&
    value !== null &&
    'code' in value &&
    typeof value.code === 'string' &&
    'message' in value &&
    typeof value.message === 'string' &&
    'job_id' in value &&
    (value.job_id === null || typeof value.job_id === 'string')
  );
}

export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) {
    return error;
  }

  return new ApiError(0, 'UNEXPECTED_ERROR', 'An unexpected error occurred.', null);
}

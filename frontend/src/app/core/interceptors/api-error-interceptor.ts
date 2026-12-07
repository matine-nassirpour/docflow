import { HttpErrorResponse, type HttpInterceptorFn } from '@angular/common/http';
import { catchError, throwError } from 'rxjs';

import { ApiError, isErrorResponse } from '../models/api-error';

function normalizeHttpError(error: HttpErrorResponse): ApiError {
  const requestId = error.headers.get('X-Request-ID');

  if (error.status === 0) {
    return new ApiError(0, 'NETWORK_ERROR', 'Unable to reach the DocFlow API.', requestId);
  }

  const body: unknown = error.error;

  if (isErrorResponse(body)) {
    return new ApiError(error.status, body.code, body.message, requestId, body.job_id);
  }

  return new ApiError(
    error.status,
    'HTTP_ERROR',
    `The request failed with HTTP status ${error.status}.`,
    requestId,
  );
}

export const apiErrorInterceptor: HttpInterceptorFn = (request, next) => {
  if (!request.url.startsWith('/api/v1/')) {
    return next(request);
  }

  return next(request).pipe(
    catchError((error: unknown) => {
      if (error instanceof HttpErrorResponse) {
        return throwError(() => normalizeHttpError(error));
      }

      return throwError(() => error);
    }),
  );
};

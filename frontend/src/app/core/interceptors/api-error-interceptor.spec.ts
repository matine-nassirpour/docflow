import {
  HttpClient,
  HttpErrorResponse,
  provideHttpClient,
  withInterceptors,
} from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { firstValueFrom } from 'rxjs';

import { ApiError } from '../models/api-error';
import { apiErrorInterceptor } from './api-error-interceptor';

const REQUEST_ID = '66a4e7e8-c185-47b6-a357-31a06326bd13';
const JOB_ID = '550e8400-e29b-41d4-a716-446655440000';

describe('apiErrorInterceptor', () => {
  let client: HttpClient;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([apiErrorInterceptor])),
        provideHttpClientTesting(),
      ],
    });

    client = TestBed.inject(HttpClient);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('should preserve successful responses', async () => {
    const result = firstValueFrom(client.get('/api/v1/jobs'));

    const request = http.expectOne('/api/v1/jobs');

    request.flush({ items: [] });

    expect(await result).toEqual({ items: [] });
  });

  it('should normalize a structured API error', async () => {
    const result = firstValueFrom(client.get('/api/v1/jobs/missing'));

    const assertion = expect(result).rejects.toMatchObject({
      name: 'ApiError',
      status: 404,
      code: 'JOB_NOT_FOUND',
      message: 'Processing job not found',
      requestId: REQUEST_ID,
      jobId: null,
    });

    const request = http.expectOne('/api/v1/jobs/missing');

    request.flush(
      {
        code: 'JOB_NOT_FOUND',
        message: 'Processing job not found',
        job_id: null,
      },
      {
        status: 404,
        statusText: 'Not Found',
        headers: { 'X-Request-ID': REQUEST_ID },
      },
    );

    await assertion;
  });

  it('should preserve the persisted job ID after publication failure', async () => {
    const result = firstValueFrom(client.post('/api/v1/documents', new FormData()));

    const assertion = expect(result).rejects.toMatchObject({
      name: 'ApiError',
      status: 503,
      code: 'JOB_PUBLICATION_UNCONFIRMED',
      jobId: JOB_ID,
      requestId: REQUEST_ID,
    });

    const request = http.expectOne('/api/v1/documents');

    request.flush(
      {
        code: 'JOB_PUBLICATION_UNCONFIRMED',
        message: 'Job saved but publication could not be confirmed',
        job_id: JOB_ID,
      },
      {
        status: 503,
        statusText: 'Service Unavailable',
        headers: { 'X-Request-ID': REQUEST_ID },
      },
    );

    await assertion;

    http.expectNone('/api/v1/documents');
  });

  it('should normalize network failures', async () => {
    const result = firstValueFrom(client.get('/api/v1/jobs'));

    const assertion = expect(result).rejects.toMatchObject({
      name: 'ApiError',
      status: 0,
      code: 'NETWORK_ERROR',
      requestId: null,
    });

    const request = http.expectOne('/api/v1/jobs');

    request.error(new ProgressEvent('error'));

    await assertion;
  });

  it('should sanitize unexpected error bodies', async () => {
    const result = firstValueFrom(client.get('/api/v1/jobs'));

    const assertion = expect(result).rejects.toMatchObject({
      name: 'ApiError',
      status: 502,
      code: 'HTTP_ERROR',
      message: 'The request failed with HTTP status 502.',
    });

    const request = http.expectOne('/api/v1/jobs');

    request.flush('Private proxy diagnostic', {
      status: 502,
      statusText: 'Bad Gateway',
    });

    await assertion;
  });

  it('should preserve readiness HTTP errors', async () => {
    const result = firstValueFrom(client.get('/health/ready'));

    const assertion = expect(result).rejects.toBeInstanceOf(HttpErrorResponse);

    const request = http.expectOne('/health/ready');

    request.flush(
      {
        status: 'not_ready',
        dependencies: { postgres: false },
      },
      {
        status: 503,
        statusText: 'Service Unavailable',
      },
    );

    await assertion;
  });

  it('should return an ApiError instance', async () => {
    const result = firstValueFrom(client.get('/api/v1/jobs'));

    const assertion = expect(result).rejects.toBeInstanceOf(ApiError);

    const request = http.expectOne('/api/v1/jobs');

    request.flush(null, {
      status: 500,
      statusText: 'Internal Server Error',
    });

    await assertion;
  });
});

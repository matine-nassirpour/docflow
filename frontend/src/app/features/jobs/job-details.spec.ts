import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { inject } from '@angular/core';
import { type ComponentFixture, TestBed } from '@angular/core/testing';
import {
  ActivatedRoute,
  convertToParamMap,
  type ParamMap,
  provideRouter,
  Router,
} from '@angular/router';
import { BehaviorSubject } from 'rxjs';
import { vi } from 'vitest';

import { apiErrorInterceptor } from '../../core/interceptors/api-error-interceptor';
import type { JobStatus } from '../../core/models/job';
import { JobDetails } from './job-details';
import { CHILD_JOB_ID, JOB_ID, REQUEST_ID, makeJob, PDF_RESULT } from './job-test-data';

describe('JobDetails', () => {
  let fixture: ComponentFixture<JobDetails>;
  let http: HttpTestingController;
  let parameters: BehaviorSubject<ParamMap>;

  function root(): HTMLElement {
    return fixture.nativeElement as HTMLElement;
  }

  function jobUrl(jobId = JOB_ID): string {
    return `/api/v1/jobs/${jobId}`;
  }

  function flushJob(status: JobStatus): void {
    http.expectOne(jobUrl()).flush(makeJob(status));

    fixture.detectChanges();
  }

  function clickButton(label: string): void {
    const button = Array.from(root().querySelectorAll('button')).find(
      (candidate) => candidate.textContent?.trim() === label,
    );

    if (!button) {
      throw new Error(`Button not found: ${label}`);
    }

    button.click();

    fixture.detectChanges();
  }

  function failPublication(jobId: string, operation: string): void {
    http.expectOne(`${jobUrl(jobId)}/${operation}`).flush(
      {
        code: 'JOB_PUBLICATION_UNCONFIRMED',
        message: 'Job saved but publication could not be confirmed',
        job_id: operation === 'retry' ? CHILD_JOB_ID : jobId,
      },
      {
        status: 503,
        statusText: 'Service Unavailable',
        headers: {
          'X-Request-ID': REQUEST_ID,
        },
      },
    );

    fixture.detectChanges();
  }

  beforeEach(async () => {
    parameters = new BehaviorSubject(convertToParamMap({ jobId: JOB_ID }));

    await TestBed.configureTestingModule({
      imports: [JobDetails],
      providers: [
        provideRouter([]),
        provideHttpClient(withInterceptors([apiErrorInterceptor])),
        provideHttpClientTesting(),
        {
          provide: ActivatedRoute,
          useFactory: () => ({
            paramMap: parameters.asObservable(),
            snapshot: inject(Router).routerState.snapshot.root,
          }),
        },
      ],
    }).compileComponents();

    http = TestBed.inject(HttpTestingController);

    vi.useFakeTimers();

    fixture = TestBed.createComponent(JobDetails);
    fixture.detectChanges();

    vi.advanceTimersByTime(0);
    fixture.detectChanges();
  });

  afterEach(() => {
    http.verify();

    fixture.destroy();
    parameters.complete();

    vi.clearAllTimers();
    vi.useRealTimers();
  });

  it('should retrieve the job identified by the route', () => {
    const request = http.expectOne(jobUrl());

    expect(request.request.method).toBe('GET');

    request.flush(makeJob('QUEUED'));

    fixture.detectChanges();

    expect(root().textContent).toContain(JOB_ID);
    expect(root().textContent).toContain('sales.xlsx');
    expect(root().textContent).toContain('Queued');
    expect(root().textContent).toContain('4.00 KiB');
  });

  it('should display an initial loading state', () => {
    expect(root().textContent).toContain('Loading processing job');

    flushJob('QUEUED');

    expect(root().textContent).not.toContain('Loading processing job');
  });

  it('should update the job status every two seconds', () => {
    flushJob('QUEUED');

    vi.advanceTimersByTime(2_000);

    flushJob('PROCESSING');

    expect(root().textContent).toContain('Processing');
    expect(root().textContent).toContain('worker-1');
    expect(root().textContent).toContain('Automatic refresh');
  });

  it('should render the terminal result and stop polling', () => {
    flushJob('SUCCEEDED');

    expect(root().textContent).toContain('Excel processing result');
    expect(root().textContent).toContain('Sales');
    expect(root().textContent).toContain('Automatic refresh stopped');

    vi.advanceTimersByTime(10_000);

    http.expectNone(jobUrl());
  });

  it('should render a PDF result', () => {
    const job = makeJob('SUCCEEDED', {
      document: {
        ...makeJob().document,
        original_filename: 'report.pdf',
        document_type: 'PDF',
        mime_type: 'application/pdf',
      },
      result: PDF_RESULT,
    });

    http.expectOne(jobUrl()).flush(job);

    fixture.detectChanges();

    expect(root().textContent).toContain('PDF processing result');
    expect(root().textContent).toContain('Sample report');
    expect(root().textContent).toContain(PDF_RESULT.text_preview);
  });

  it('should cancel an outdated request after a route change', () => {
    const previous = http.expectOne(jobUrl());

    parameters.next(convertToParamMap({ jobId: CHILD_JOB_ID }));

    expect(previous.cancelled).toBe(true);

    vi.advanceTimersByTime(0);

    const current = http.expectOne(jobUrl(CHILD_JOB_ID));

    current.flush(
      makeJob('SUCCEEDED', {
        id: CHILD_JOB_ID,
        parent_job_id: JOB_ID,
        celery_task_id: CHILD_JOB_ID,
      }),
    );

    fixture.detectChanges();

    expect(root().querySelector('.identifier')?.textContent?.trim()).toBe(CHILD_JOB_ID);
  });

  it('should reset previous job information on a route change', () => {
    flushJob('SUCCEEDED');

    parameters.next(convertToParamMap({ jobId: CHILD_JOB_ID }));

    vi.advanceTimersByTime(0);
    fixture.detectChanges();

    expect(root().textContent).not.toContain('sales.xlsx');
    expect(root().textContent).not.toContain('Excel processing result');

    http.expectOne(jobUrl(CHILD_JOB_ID)).flush(
      makeJob('SUCCEEDED', {
        id: CHILD_JOB_ID,
        celery_task_id: CHILD_JOB_ID,
      }),
    );
  });

  it('should preserve the last valid information after a polling error', () => {
    flushJob('PROCESSING');

    vi.advanceTimersByTime(2_000);

    http.expectOne(jobUrl()).flush(
      {
        code: 'DATABASE_UNAVAILABLE',
        message: 'Database temporarily unavailable',
        job_id: null,
      },
      {
        status: 503,
        statusText: 'Service Unavailable',
        headers: {
          'X-Request-ID': REQUEST_ID,
        },
      },
    );

    fixture.detectChanges();

    expect(root().textContent).toContain('Unable to load job details');
    expect(root().textContent).toContain('sales.xlsx');
    expect(root().textContent).toContain('last successful refresh');
    expect(root().textContent).toContain(REQUEST_ID);

    vi.advanceTimersByTime(10_000);

    http.expectNone(jobUrl());
  });

  it('should recover from an error through manual refresh', () => {
    http.expectOne(jobUrl()).flush(null, {
      status: 503,
      statusText: 'Service Unavailable',
    });

    fixture.detectChanges();

    clickButton('Refresh job');

    vi.advanceTimersByTime(0);

    flushJob('SUCCEEDED');

    expect(root().textContent).not.toContain('Unable to load job details');
    expect(root().textContent).toContain('Excel processing result');
  });

  it('should display a job not found error', () => {
    http.expectOne(jobUrl()).flush(
      {
        code: 'JOB_NOT_FOUND',
        message: 'Processing job not found',
        job_id: null,
      },
      {
        status: 404,
        statusText: 'Not Found',
      },
    );

    fixture.detectChanges();

    expect(root().textContent).toContain('Processing job not found');
    expect(root().textContent).not.toContain('sales.xlsx');

    vi.advanceTimersByTime(10_000);

    http.expectNone(jobUrl());
  });

  it('should display business diagnostics for rejected documents', () => {
    flushJob('REJECTED');

    expect(root().textContent).toContain('DOCUMENT_REJECTED');
    expect(root().textContent).toContain('Invalid document');
    expect(root().textContent).not.toContain('Retry / View retry job');
    expect(root().textContent).not.toContain('Republish existing job');
  });

  it('should render a link to the parent job', () => {
    http.expectOne(jobUrl()).flush(
      makeJob('SUCCEEDED', {
        parent_job_id: CHILD_JOB_ID,
      }),
    );

    fixture.detectChanges();

    const parentLink = root().querySelector<HTMLAnchorElement>(`a[href="/jobs/${CHILD_JOB_ID}"]`);

    expect(parentLink).not.toBeNull();
  });

  it('should expose the retry action for a failed job', () => {
    flushJob('FAILED');

    expect(root().textContent).toContain('PROCESSING_ERROR');
    expect(root().textContent).toContain('Retry / View retry job');
  });

  it('should obtain the retry child and render its navigation link', () => {
    flushJob('FAILED');

    clickButton('Retry / View retry job');

    const request = http.expectOne(`${jobUrl()}/retry`);

    expect(request.request.method).toBe('POST');
    expect(request.request.body).toBeNull();

    request.flush(
      {
        job_id: CHILD_JOB_ID,
        status_url: jobUrl(CHILD_JOB_ID),
      },
      {
        status: 202,
        statusText: 'Accepted',
      },
    );

    fixture.detectChanges();

    expect(root().textContent).toContain('Retry job is available');
    expect(root().querySelector(`a[href="/jobs/${CHILD_JOB_ID}"]`)).not.toBeNull();
  });

  it('should prevent overlapping retry requests', () => {
    flushJob('FAILED');

    clickButton('Retry / View retry job');
    clickButton('Retry / View retry job');

    const request = http.expectOne(`${jobUrl()}/retry`);

    http.expectNone(`${jobUrl()}/retry`);

    request.flush(
      {
        job_id: CHILD_JOB_ID,
        status_url: jobUrl(CHILD_JOB_ID),
      },
      {
        status: 202,
        statusText: 'Accepted',
      },
    );

    fixture.detectChanges();
  });

  it('should preserve the child after an unconfirmed retry publication', () => {
    flushJob('FAILED');

    clickButton('Retry / View retry job');

    failPublication(JOB_ID, 'retry');

    expect(root().textContent).toContain('The retry job exists');
    expect(root().textContent).toContain(CHILD_JOB_ID);
    expect(root().textContent).toContain(REQUEST_ID);

    expect(root().querySelector(`a[href="/jobs/${CHILD_JOB_ID}"]`)).not.toBeNull();

    http.expectNone(`${jobUrl()}/retry`);
  });

  it('should republish an existing queued job', () => {
    flushJob('QUEUED');

    clickButton('Republish existing job');

    const request = http.expectOne(`${jobUrl()}/republish`);

    expect(request.request.method).toBe('POST');
    expect(request.request.body).toBeNull();

    request.flush(
      {
        job_id: JOB_ID,
        status_url: jobUrl(),
      },
      {
        status: 202,
        statusText: 'Accepted',
      },
    );

    vi.advanceTimersByTime(0);

    flushJob('PROCESSING');

    expect(root().textContent).toContain('Job publication accepted');

    http.expectNone(`${jobUrl()}/retry`);
    http.expectNone('/api/v1/documents');
  });

  it('should refresh a job after a conflicting republication', () => {
    flushJob('QUEUED');

    clickButton('Republish existing job');

    http.expectOne(`${jobUrl()}/republish`).flush(
      {
        code: 'INVALID_JOB_STATE',
        message: 'Terminal jobs cannot be republished',
        job_id: null,
      },
      {
        status: 409,
        statusText: 'Conflict',
      },
    );

    vi.advanceTimersByTime(0);

    flushJob('SUCCEEDED');

    expect(root().textContent).toContain('Excel processing result');
    expect(root().textContent).toContain('INVALID_JOB_STATE');
    expect(root().textContent).not.toContain('Republish existing job');
  });

  it('should not offer republication during automatic retries', () => {
    flushJob('RETRYING');

    expect(root().textContent).toContain('automatic retry is scheduled');
    expect(root().textContent).not.toContain('Republish existing job');
  });

  it('should cancel the previous action subscription after a route change', () => {
    flushJob('FAILED');

    clickButton('Retry / View retry job');

    const action = http.expectOne(`${jobUrl()}/retry`);

    parameters.next(convertToParamMap({ jobId: CHILD_JOB_ID }));

    expect(action.cancelled).toBe(true);

    vi.advanceTimersByTime(0);

    http.expectOne(jobUrl(CHILD_JOB_ID)).flush(
      makeJob('SUCCEEDED', {
        id: CHILD_JOB_ID,
        celery_task_id: CHILD_JOB_ID,
      }),
    );

    fixture.detectChanges();

    expect(root().textContent).not.toContain('Submitting job action');
  });

  it('should cancel a pending GET when destroyed', () => {
    const request = http.expectOne(jobUrl());

    if (!fixture.componentRef.hostView.destroyed) {
      fixture.destroy();
    }

    expect(request.cancelled).toBe(true);

    vi.advanceTimersByTime(10_000);

    http.expectNone(jobUrl());
  });
});

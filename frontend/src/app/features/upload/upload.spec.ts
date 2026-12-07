import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { type ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { vi } from 'vitest';

import { apiErrorInterceptor } from '../../core/interceptors/api-error-interceptor';
import type { JobAccepted } from '../../core/models/job';
import { Upload } from './upload';

const JOB_ID = '550e8400-e29b-41d4-a716-446655440000';
const REQUEST_ID = '66a4e7e8-c185-47b6-a357-31a06326bd13';

const ACCEPTED: JobAccepted = {
  job_id: JOB_ID,
  status_url: `/api/v1/jobs/${JOB_ID}`,
};

describe('Upload', () => {
  let fixture: ComponentFixture<Upload>;
  let http: HttpTestingController;
  let router: Router;

  function root(): HTMLElement {
    return fixture.nativeElement as HTMLElement;
  }

  function selectFile(file: File): void {
    const input = root().querySelector<HTMLInputElement>('input[type="file"]');

    if (!input) {
      throw new Error('File input not found');
    }

    const files = {
      0: file,
      length: 1,
      item: (index: number) => (index === 0 ? file : null),
    };

    Object.defineProperty(input, 'files', {
      configurable: true,
      value: files,
    });

    input.dispatchEvent(new Event('change'));
    fixture.detectChanges();
  }

  function submit(): void {
    const form = root().querySelector('form');

    if (!form) {
      throw new Error('Upload form not found');
    }

    form.dispatchEvent(new Event('submit', { cancelable: true }));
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

  function failPublication(): void {
    http.expectOne('/api/v1/documents').flush(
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

    fixture.detectChanges();
  }

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [Upload],
      providers: [
        provideRouter([]),
        provideHttpClient(withInterceptors([apiErrorInterceptor])),
        provideHttpClientTesting(),
      ],
    }).compileComponents();

    http = TestBed.inject(HttpTestingController);
    router = TestBed.inject(Router);

    vi.spyOn(router, 'navigate').mockResolvedValue(true);

    fixture = TestBed.createComponent(Upload);
    fixture.detectChanges();
  });

  afterEach(() => {
    http.verify();
    vi.restoreAllMocks();
  });

  it('should disable submission until a file is selected', () => {
    const button = root().querySelector<HTMLButtonElement>('button[type="submit"]');

    expect(button?.disabled).toBe(true);
  });

  it('should not submit an empty form', () => {
    submit();

    http.expectNone('/api/v1/documents');

    expect(root().textContent).toContain('Select a document');
  });

  it('should display selected file metadata', () => {
    selectFile(new File(['sample'], 'report.pdf'));

    expect(root().textContent).toContain('report.pdf');
    expect(root().textContent).toContain('PDF');
    expect(root().textContent).toContain('6 B');
  });

  it('should remove a selected file', () => {
    selectFile(new File(['sample'], 'report.pdf'));

    clickButton('Remove');

    expect(root().querySelector('.selected-file')).toBeNull();

    const button = root().querySelector<HTMLButtonElement>('button[type="submit"]');

    expect(button?.disabled).toBe(true);
  });

  it('should reject an unsupported file before sending HTTP', () => {
    selectFile(new File(['sample'], 'sample.exe'));

    submit();

    expect(root().textContent).toContain('This file format is not supported');

    http.expectNone('/api/v1/documents');
  });

  it('should reject an empty file before sending HTTP', () => {
    selectFile(new File([], 'empty.pdf'));

    submit();

    expect(root().textContent).toContain('The selected file is empty');

    http.expectNone('/api/v1/documents');
  });

  it('should submit the selected file as multipart form data', () => {
    selectFile(new File(['sample'], 'report.pdf'));

    submit();

    const request = http.expectOne('/api/v1/documents');

    expect(request.request.method).toBe('POST');
    expect(request.request.body).toBeInstanceOf(FormData);

    const body = request.request.body as FormData;
    const file = body.get('file');

    expect(file).toBeInstanceOf(File);
    expect((file as File).name).toBe('report.pdf');
    expect(Array.from(body.keys())).toEqual(['file']);

    request.flush(ACCEPTED, {
      status: 202,
      statusText: 'Accepted',
      headers: { 'X-Request-ID': REQUEST_ID },
    });

    expect(router.navigate).toHaveBeenCalledWith(['/jobs', JOB_ID]);
  });

  it('should prevent overlapping submissions', () => {
    selectFile(new File(['sample'], 'report.pdf'));

    submit();
    submit();

    const request = http.expectOne('/api/v1/documents');

    expect(root().textContent).toContain('Submitting request');

    http.expectNone('/api/v1/documents');

    request.flush(ACCEPTED, {
      status: 202,
      statusText: 'Accepted',
    });

    expect(router.navigate).toHaveBeenCalledTimes(1);
  });

  it('should display a successful submission and its job reference', () => {
    selectFile(new File(['sample'], 'report.pdf'));

    submit();

    http.expectOne('/api/v1/documents').flush(ACCEPTED, {
      status: 202,
      statusText: 'Accepted',
      headers: { 'X-Request-ID': REQUEST_ID },
    });

    fixture.detectChanges();

    expect(root().textContent).toContain('Document accepted');
    expect(root().textContent).toContain(JOB_ID);
    expect(root().textContent).toContain(REQUEST_ID);
  });

  it('should display a backend validation rejection', () => {
    selectFile(new File(['sample'], 'report.pdf'));

    submit();

    http.expectOne('/api/v1/documents').flush(
      {
        code: 'INVALID_FILE_CONTENT',
        message: 'File content does not match its extension',
        job_id: null,
      },
      {
        status: 422,
        statusText: 'Unprocessable Entity',
        headers: { 'X-Request-ID': REQUEST_ID },
      },
    );

    fixture.detectChanges();

    expect(root().textContent).toContain('INVALID_FILE_CONTENT');
    expect(root().textContent).toContain(REQUEST_ID);
    expect(router.navigate).not.toHaveBeenCalled();

    const input = root().querySelector<HTMLInputElement>('input[type="file"]');

    expect(input?.disabled).toBe(false);
  });

  it('should preserve the job after an unconfirmed publication', () => {
    selectFile(new File(['sample'], 'report.pdf'));

    submit();
    failPublication();

    expect(root().textContent).toContain('Document already saved');
    expect(root().textContent).toContain(JOB_ID);
    expect(root().textContent).toContain(REQUEST_ID);

    expect(router.navigate).not.toHaveBeenCalled();

    submit();

    http.expectNone('/api/v1/documents');
  });

  it('should republish the existing job without uploading again', () => {
    selectFile(new File(['sample'], 'report.pdf'));

    submit();
    failPublication();

    clickButton('Republish existing job');

    const request = http.expectOne(`/api/v1/jobs/${JOB_ID}/republish`);

    expect(request.request.method).toBe('POST');
    expect(request.request.body).toBeNull();

    http.expectNone('/api/v1/documents');

    request.flush(ACCEPTED, {
      status: 202,
      statusText: 'Accepted',
    });

    expect(router.navigate).toHaveBeenCalledWith(['/jobs', JOB_ID]);
  });

  it('should retain the existing job when republication fails', () => {
    selectFile(new File(['sample'], 'report.pdf'));

    submit();
    failPublication();

    clickButton('Republish existing job');

    http.expectOne(`/api/v1/jobs/${JOB_ID}/republish`).flush(
      {
        code: 'JOB_PUBLICATION_UNCONFIRMED',
        message: 'Job saved but publication could not be confirmed',
        job_id: JOB_ID,
      },
      {
        status: 503,
        statusText: 'Service Unavailable',
      },
    );

    fixture.detectChanges();

    expect(root().textContent).toContain('Document already saved');
    expect(root().textContent).toContain(JOB_ID);
    expect(router.navigate).not.toHaveBeenCalled();

    http.expectNone('/api/v1/documents');
  });

  it('should block automatic resubmission after a network failure', () => {
    selectFile(new File(['sample'], 'report.pdf'));

    submit();

    http.expectOne('/api/v1/documents').error(new ProgressEvent('error'));

    fixture.detectChanges();

    expect(root().textContent).toContain('Submission outcome unknown');

    submit();

    http.expectNone('/api/v1/documents');
  });

  it('should allow an explicit reset after an unknown outcome', () => {
    selectFile(new File(['sample'], 'report.pdf'));

    submit();

    http.expectOne('/api/v1/documents').error(new ProgressEvent('error'));

    fixture.detectChanges();

    clickButton('Start another upload');

    expect(root().querySelector('.selected-file')).toBeNull();
    expect(root().textContent).not.toContain('Submission outcome unknown');

    http.expectNone('/api/v1/documents');
  });

  it('should handle an accepted response without a job reference', () => {
    selectFile(new File(['sample'], 'report.pdf'));

    submit();

    http.expectOne('/api/v1/documents').flush(null, {
      status: 202,
      statusText: 'Accepted',
    });

    fixture.detectChanges();

    expect(root().textContent).toContain('Submission outcome unknown');
    expect(router.navigate).not.toHaveBeenCalled();
  });

  it('should keep the existing job if republication returns a different ID', () => {
    selectFile(new File(['sample'], 'report.pdf'));

    submit();
    failPublication();

    clickButton('Republish existing job');

    http.expectOne(`/api/v1/jobs/${JOB_ID}/republish`).flush(
      {
        job_id: '550e8400-e29b-41d4-a716-446655440099',
        status_url: '/api/v1/jobs/550e8400-e29b-41d4-a716-446655440099',
      },
      {
        status: 202,
        statusText: 'Accepted',
      },
    );

    fixture.detectChanges();

    expect(root().textContent).toContain('Document already saved');
    expect(root().textContent).toContain(JOB_ID);
    expect(router.navigate).not.toHaveBeenCalled();
  });
});

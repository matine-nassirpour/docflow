import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { type ComponentFixture, TestBed } from '@angular/core/testing';
import { vi } from 'vitest';

import { CHILD_JOB_ID, EXCEL_RESULT, IMAGE_RESULT, JOB_ID, PDF_RESULT } from '../job-test-data';
import { ExcelResultView } from './excel-result';
import { ImageResultView } from './image-result';
import { PdfResultView } from './pdf-result';

describe('ExcelResultView', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ExcelResultView],
    }).compileComponents();
  });

  it('should display the worksheet count and worksheets', () => {
    const fixture = TestBed.createComponent(ExcelResultView);

    fixture.componentRef.setInput('result', EXCEL_RESULT);
    fixture.detectChanges();

    const element = fixture.nativeElement as HTMLElement;

    expect(element.textContent).toContain('Worksheet count: 2');

    const rows = element.querySelectorAll('tbody tr');

    expect(rows.length).toBe(2);

    expect(rows[0].textContent).toContain('Sales');
    expect(rows[0].textContent).toContain('120');
    expect(rows[0].textContent).toContain('8');

    expect(rows[1].textContent).toContain('Summary');
  });
});

describe('PdfResultView', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [PdfResultView],
    }).compileComponents();
  });

  it('should display page count, metadata and extracted text', () => {
    const fixture = TestBed.createComponent(PdfResultView);

    fixture.componentRef.setInput('result', PDF_RESULT);
    fixture.detectChanges();

    const element = fixture.nativeElement as HTMLElement;

    expect(element.textContent).toContain('Page count: 3');
    expect(element.textContent).toContain('Sample report');
    expect(element.textContent).toContain('DocFlow');

    expect(element.querySelector('pre')?.textContent).toContain(PDF_RESULT.text_preview);
  });

  it('should handle documents without extractable text', () => {
    const fixture = TestBed.createComponent(PdfResultView);

    fixture.componentRef.setInput('result', {
      ...PDF_RESULT,
      text_preview: '',
    });

    fixture.detectChanges();

    const element = fixture.nativeElement as HTMLElement;

    expect(element.textContent).toContain('No extractable text');
    expect(element.querySelector('pre')).toBeNull();
  });

  it('should indicate a truncated preview', () => {
    const fixture = TestBed.createComponent(PdfResultView);

    fixture.componentRef.setInput('result', {
      ...PDF_RESULT,
      text_preview_truncated: true,
    });

    fixture.detectChanges();

    const element = fixture.nativeElement as HTMLElement;

    expect(element.textContent).toContain('has been truncated');
  });

  it('should display extracted HTML-like text without interpreting it', () => {
    const fixture = TestBed.createComponent(PdfResultView);

    const text = '<strong>Extracted document content</strong>';

    fixture.componentRef.setInput('result', {
      ...PDF_RESULT,
      text_preview: text,
    });

    fixture.detectChanges();

    const element = fixture.nativeElement as HTMLElement;
    const preview = element.querySelector('pre');

    expect(preview?.textContent).toBe(text);
    expect(preview?.querySelector('strong')).toBeNull();
  });
});

describe('ImageResultView', () => {
  let fixture: ComponentFixture<ImageResultView>;
  let http: HttpTestingController;

  const createObjectURL = vi.fn<(blob: Blob) => string>();
  const revokeObjectURL = vi.fn<(url: string) => void>();

  const FIRST_URL = 'blob:http://localhost/thumbnail-1';
  const SECOND_URL = 'blob:http://localhost/thumbnail-2';

  function thumbnailUrl(jobId = JOB_ID): string {
    return `/api/v1/jobs/${jobId}/thumbnail`;
  }

  function root(): HTMLElement {
    return fixture.nativeElement as HTMLElement;
  }

  function createView(available = true): void {
    fixture = TestBed.createComponent(ImageResultView);

    fixture.componentRef.setInput('result', IMAGE_RESULT);
    fixture.componentRef.setInput('jobId', JOB_ID);
    fixture.componentRef.setInput('thumbnailAvailable', available);

    fixture.detectChanges();
  }

  function makeBlob(): Blob {
    return new Blob(['synthetic PNG sample'], {
      type: 'image/png',
    });
  }

  function clickReload(): void {
    const button = root().querySelector<HTMLButtonElement>('button');

    if (!button) {
      throw new Error('Reload thumbnail button not found');
    }

    button.click();
    fixture.detectChanges();
  }

  beforeEach(async () => {
    createObjectURL.mockReset();
    revokeObjectURL.mockReset();

    createObjectURL.mockReturnValueOnce(FIRST_URL).mockReturnValue(SECOND_URL);

    vi.stubGlobal(
      'URL',
      Object.assign(class extends URL {}, {
        createObjectURL,
        revokeObjectURL,
      }),
    );

    await TestBed.configureTestingModule({
      imports: [ImageResultView],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    try {
      http.verify();
    } finally {
      if (fixture && !fixture.componentRef.hostView.destroyed) {
        fixture.destroy();
      }

      vi.unstubAllGlobals();
    }
  });

  it('should retrieve and display a binary thumbnail', () => {
    createView();

    const request = http.expectOne(thumbnailUrl());

    expect(request.request.responseType).toBe('blob');

    const blob = makeBlob();

    request.flush(blob);

    fixture.detectChanges();

    expect(createObjectURL).toHaveBeenCalledWith(blob);

    expect(root().querySelector('img')?.getAttribute('src')).toBe(FIRST_URL);

    expect(root().textContent).toContain('1920 × 1080 px');
    expect(root().textContent).toContain('256 × 144 px');
    expect(root().textContent).toContain('JPEG');
  });

  it('should not request a thumbnail when unavailable', () => {
    createView(false);

    http.expectNone(thumbnailUrl());

    expect(root().textContent).toContain('No thumbnail is available');
    expect(createObjectURL).not.toHaveBeenCalled();
  });

  it('should revoke the Object URL when destroyed', () => {
    createView();

    http.expectOne(thumbnailUrl()).flush(makeBlob());

    fixture.detectChanges();

    fixture.destroy();

    expect(revokeObjectURL).toHaveBeenCalledExactlyOnceWith(FIRST_URL);
  });

  it('should revoke the previous Object URL when reloaded', () => {
    createView();

    http.expectOne(thumbnailUrl()).flush(makeBlob());

    fixture.detectChanges();

    clickReload();

    expect(revokeObjectURL).toHaveBeenCalledWith(FIRST_URL);

    http.expectOne(thumbnailUrl()).flush(makeBlob());

    fixture.detectChanges();

    expect(root().querySelector('img')?.getAttribute('src')).toBe(SECOND_URL);
  });

  it('should cancel an outdated thumbnail request on job change', () => {
    createView();

    const previous = http.expectOne(thumbnailUrl());

    fixture.componentRef.setInput('jobId', CHILD_JOB_ID);

    fixture.detectChanges();

    expect(previous.cancelled).toBe(true);

    http.expectOne(thumbnailUrl(CHILD_JOB_ID)).flush(makeBlob());

    fixture.detectChanges();

    expect(createObjectURL).toHaveBeenCalledTimes(1);
  });

  it('should revoke the old thumbnail when the job changes', () => {
    createView();

    http.expectOne(thumbnailUrl()).flush(makeBlob());

    fixture.detectChanges();

    fixture.componentRef.setInput('jobId', CHILD_JOB_ID);
    fixture.detectChanges();

    expect(revokeObjectURL).toHaveBeenCalledWith(FIRST_URL);

    http.expectOne(thumbnailUrl(CHILD_JOB_ID)).flush(makeBlob());

    fixture.detectChanges();

    expect(root().querySelector('img')?.getAttribute('src')).toBe(SECOND_URL);
  });

  it('should handle a thumbnail HTTP error and allow reloading', () => {
    createView();

    http.expectOne(thumbnailUrl()).flush(null, {
      status: 404,
      statusText: 'Not Found',
    });

    fixture.detectChanges();

    expect(root().querySelector('[role="alert"]')).not.toBeNull();
    expect(root().querySelector('img')).toBeNull();

    clickReload();

    http.expectOne(thumbnailUrl()).flush(makeBlob());

    fixture.detectChanges();

    expect(root().querySelector('img')).not.toBeNull();
    expect(root().querySelector('[role="alert"]')).toBeNull();
  });

  it('should reject a thumbnail with an unexpected MIME type', () => {
    createView();

    http.expectOne(thumbnailUrl()).flush(
      new Blob(['unexpected response'], {
        type: 'text/plain',
      }),
    );

    fixture.detectChanges();

    expect(root().textContent).toContain('invalid image thumbnail');
    expect(createObjectURL).not.toHaveBeenCalled();
  });

  it('should cancel a pending thumbnail request on destruction', () => {
    createView();

    const request = http.expectOne(thumbnailUrl());

    fixture.destroy();

    expect(request.cancelled).toBe(true);
    expect(createObjectURL).not.toHaveBeenCalled();
  });
});

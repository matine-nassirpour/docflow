import type { JobDetail, JobStatus } from '../../core/models/job';
import type { ExcelResult, ImageResult, PdfResult } from '../../core/models/processing-result';

export const JOB_ID = '550e8400-e29b-41d4-a716-446655440000';
export const CHILD_JOB_ID = '550e8400-e29b-41d4-a716-446655440001';
export const DOCUMENT_ID = '550e8400-e29b-41d4-a716-446655440002';
export const REQUEST_ID = '66a4e7e8-c185-47b6-a357-31a06326bd13';

export const EXCEL_RESULT: ExcelResult = {
  document_type: 'EXCEL',
  worksheet_count: 2,
  worksheets: [
    {
      name: 'Sales',
      rows: 120,
      columns: 8,
    },
    {
      name: 'Summary',
      rows: 12,
      columns: 4,
    },
  ],
};

export const PDF_RESULT: PdfResult = {
  document_type: 'PDF',
  page_count: 3,
  metadata: {
    title: 'Sample report',
    author: 'DocFlow',
    subject: null,
    creator: null,
    producer: 'Sample PDF producer',
  },
  text_preview: 'Sample extracted document text.',
  text_preview_truncated: false,
};

export const IMAGE_RESULT: ImageResult = {
  document_type: 'IMAGE',
  format: 'JPEG',
  width: 1920,
  height: 1080,
  mode: 'RGB',
  thumbnail_storage_path: `thumbnail-${DOCUMENT_ID}.png`,
  thumbnail_width: 256,
  thumbnail_height: 144,
};

export function makeJob(
  status: JobStatus = 'QUEUED',
  overrides: Partial<JobDetail> = {},
): JobDetail {
  const started = status !== 'QUEUED';

  const finished = status === 'SUCCEEDED' || status === 'FAILED' || status === 'REJECTED';

  return {
    id: JOB_ID,
    parent_job_id: null,
    status,
    attempt_count: started ? 1 : 0,
    worker_name: started ? 'worker-1' : null,
    created_at: '2026-12-07T08:00:00Z',
    started_at: started ? '2026-12-07T08:00:01Z' : null,
    finished_at: finished ? '2026-12-07T08:00:02Z' : null,
    duration_ms: finished ? 1000 : null,
    document: {
      id: DOCUMENT_ID,
      original_filename: 'sales.xlsx',
      document_type: 'EXCEL',
      mime_type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      size_bytes: 4096,
      created_at: '2026-12-07T08:00:00Z',
    },
    celery_task_id: JOB_ID,
    result: status === 'SUCCEEDED' ? EXCEL_RESULT : null,
    error_code:
      status === 'FAILED' ? 'PROCESSING_ERROR' : status === 'REJECTED' ? 'DOCUMENT_REJECTED' : null,
    error_message:
      status === 'FAILED'
        ? 'Unexpected processing failure'
        : status === 'REJECTED'
          ? 'Invalid document'
          : null,
    thumbnail_url: null,
    ...overrides,
  };
}

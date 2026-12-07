import type { ProcessingResult } from './processing-result';

export const DOCUMENT_TYPES = ['EXCEL', 'PDF', 'IMAGE'] as const;

export type DocumentType = (typeof DOCUMENT_TYPES)[number];

export const JOB_STATUSES = [
  'QUEUED',
  'PROCESSING',
  'RETRYING',
  'SUCCEEDED',
  'FAILED',
  'REJECTED',
] as const;

export type JobStatus = (typeof JOB_STATUSES)[number];

export interface JobAccepted {
  job_id: string;
  status_url: string;
}

export interface DocumentResponse {
  id: string;
  original_filename: string;
  document_type: DocumentType;
  mime_type: string;
  size_bytes: number;
  created_at: string;
}

export interface JobSummary {
  id: string;
  parent_job_id: string | null;
  status: JobStatus;
  attempt_count: number;
  worker_name: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  document: DocumentResponse;
}

export interface JobDetail extends JobSummary {
  celery_task_id: string | null;
  result: ProcessingResult | null;
  error_code: string | null;
  error_message: string | null;
  thumbnail_url: string | null;
}

export interface JobFilters {
  page?: number;
  page_size?: number;
  status?: JobStatus;
  document_type?: DocumentType;
  search?: string;
}

export interface JobPage {
  items: JobSummary[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface JobStats {
  total_jobs: number;
  queued: number;
  processing: number;
  retrying: number;
  succeeded: number;
  failed: number;
  rejected: number;
  total_documents: number;
  average_duration_ms: number | null;
  success_rate: number;
}

export const DEFAULT_PAGE_SIZE = 20;
export const MAX_PAGE_SIZE = 100;
export const MAX_SEARCH_LENGTH = 255;

export function isTerminalStatus(status: JobStatus): boolean {
  return status === 'SUCCEEDED' || status === 'FAILED' || status === 'REJECTED';
}

export interface WorksheetResult {
  name: string;
  rows: number;
  columns: number;
}

export interface ExcelResult {
  document_type: 'EXCEL';
  worksheet_count: number;
  worksheets: WorksheetResult[];
}

export interface PdfMetadata {
  title: string | null;
  author: string | null;
  subject: string | null;
  creator: string | null;
  producer: string | null;
}

export interface PdfResult {
  document_type: 'PDF';
  page_count: number;
  metadata: PdfMetadata;
  text_preview: string;
  text_preview_truncated: boolean;
}

export interface ImageResult {
  document_type: 'IMAGE';
  format: 'PNG' | 'JPEG';
  width: number;
  height: number;
  mode: string;
  thumbnail_storage_path: string;
  thumbnail_width: number;
  thumbnail_height: number;
}

export type ProcessingResult = ExcelResult | PdfResult | ImageResult;

import type { AbstractControl, ValidationErrors, ValidatorFn } from '@angular/forms';

import type { DocumentType } from '../../core/models/job';

export const MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024;
export const MAX_FILENAME_LENGTH = 255;

export const ACCEPTED_FILE_EXTENSIONS = ['.xlsx', '.pdf', '.png', '.jpg', '.jpeg'] as const;

export const FILE_ACCEPT = ACCEPTED_FILE_EXTENSIONS.join(',');

const DOCUMENT_TYPE_BY_EXTENSION: Readonly<Record<string, DocumentType>> = {
  '.xlsx': 'EXCEL',
  '.pdf': 'PDF',
  '.png': 'IMAGE',
  '.jpg': 'IMAGE',
  '.jpeg': 'IMAGE',
};

function getExtension(filename: string): string {
  const index = filename.lastIndexOf('.');

  return index > 0 ? filename.slice(index).toLowerCase() : '';
}

export function getDocumentType(filename: string): DocumentType | null {
  return DOCUMENT_TYPE_BY_EXTENSION[getExtension(filename)] ?? null;
}

function isValidFilename(filename: string): boolean {
  if (
    !filename ||
    Array.from(filename).length > MAX_FILENAME_LENGTH ||
    filename.trim() !== filename
  ) {
    return false;
  }

  return !Array.from(filename).some((character) => {
    const code = character.codePointAt(0) ?? 0;

    return (
      character === '/' || character === '\\' || character === ':' || code < 32 || code === 127
    );
  });
}

export function documentFileValidator(maxBytes = MAX_UPLOAD_SIZE_BYTES): ValidatorFn {
  return (control: AbstractControl): ValidationErrors | null => {
    const value: unknown = control.value;

    if (value === null || value === undefined) {
      return null;
    }

    if (!(value instanceof File)) {
      return { invalidFile: true };
    }

    const errors: ValidationErrors = {};

    if (!isValidFilename(value.name)) {
      errors['invalidFilename'] = true;
    }

    if (getDocumentType(value.name) === null) {
      errors['unsupportedFileType'] = true;
    }

    if (value.size === 0) {
      errors['emptyFile'] = true;
    }

    if (value.size > maxBytes) {
      errors['fileTooLarge'] = {
        actualBytes: value.size,
        maxBytes,
      };
    }

    return Object.keys(errors).length > 0 ? errors : null;
  };
}

import { FormControl, Validators } from '@angular/forms';

import { documentFileValidator, getDocumentType, MAX_UPLOAD_SIZE_BYTES } from './file-validators';

function makeControl(file: File | null): FormControl<File | null> {
  return new FormControl<File | null>(file, {
    validators: [Validators.required, documentFileValidator()],
  });
}

describe('getDocumentType', () => {
  it.each([
    ['sales.xlsx', 'EXCEL'],
    ['report.pdf', 'PDF'],
    ['photo.png', 'IMAGE'],
    ['photo.jpg', 'IMAGE'],
    ['photo.jpeg', 'IMAGE'],
    ['REPORT.PDF', 'PDF'],
    ['PHOTO.JPEG', 'IMAGE'],
  ])('should recognize %s as %s', (filename, expected) => {
    expect(getDocumentType(filename)).toBe(expected);
  });

  it.each([
    'document.docx',
    'spreadsheet.xls',
    'image.gif',
    'sample.exe',
    'sample',
    'sample.pdf.exe',
    '.pdf',
  ])('should reject unsupported filename %s', (filename) => {
    expect(getDocumentType(filename)).toBeNull();
  });
});

describe('documentFileValidator', () => {
  it('should require a file', () => {
    const control = makeControl(null);

    expect(control.hasError('required')).toBe(true);
    expect(control.invalid).toBe(true);
  });

  it.each(['sales.xlsx', 'report.pdf', 'photo.png', 'photo.jpg', 'photo.jpeg'])(
    'should accept %s',
    (filename) => {
      const control = makeControl(new File(['sample'], filename));

      expect(control.valid).toBe(true);
    },
  );

  it('should accept a supported extension without a MIME type', () => {
    const file = new File(['sample'], 'report.pdf');

    expect(file.type).toBe('');
    expect(makeControl(file).valid).toBe(true);
  });

  it('should reject an empty file', () => {
    const control = makeControl(new File([], 'empty.pdf'));

    expect(control.hasError('emptyFile')).toBe(true);
  });

  it('should reject an unsupported extension', () => {
    const control = makeControl(new File(['sample'], 'sample.exe'));

    expect(control.hasError('unsupportedFileType')).toBe(true);
  });

  it('should reject an invalid control value', () => {
    const control = new FormControl('not a file', {
      validators: [documentFileValidator()],
    });

    expect(control.hasError('invalidFile')).toBe(true);
  });

  it.each([
    ' report.pdf',
    'report.pdf ',
    'folder/report.pdf',
    'folder\\report.pdf',
    'invalid:name.pdf',
    'report\nname.pdf',
    `${'a'.repeat(252)}.pdf`,
  ])('should reject invalid filename %s', (filename) => {
    const control = makeControl(new File(['sample'], filename));

    expect(control.hasError('invalidFilename')).toBe(true);
  });

  it('should accept a file exactly at the configured size limit', () => {
    const file = new File([new Uint8Array(MAX_UPLOAD_SIZE_BYTES)], 'large.pdf');

    expect(makeControl(file).valid).toBe(true);
  });

  it('should reject a file one byte above the configured size limit', () => {
    const file = new File([new Uint8Array(MAX_UPLOAD_SIZE_BYTES + 1)], 'large.pdf');

    const control = makeControl(file);

    expect(control.hasError('fileTooLarge')).toBe(true);
    expect(control.getError('fileTooLarge')).toEqual({
      actualBytes: MAX_UPLOAD_SIZE_BYTES + 1,
      maxBytes: MAX_UPLOAD_SIZE_BYTES,
    });
  });

  it('should support a custom maximum upload size', () => {
    const file = new File(['12345'], 'sample.pdf');

    const control = new FormControl(file, {
      validators: [documentFileValidator(4)],
    });

    expect(control.hasError('fileTooLarge')).toBe(true);
  });

  it('should report multiple validation errors', () => {
    const control = makeControl(new File([], 'sample.exe'));

    expect(control.hasError('emptyFile')).toBe(true);
    expect(control.hasError('unsupportedFileType')).toBe(true);
  });
});

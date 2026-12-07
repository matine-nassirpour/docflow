import { Pipe, type PipeTransform } from '@angular/core';

const KIBIBYTE = 1024;
const MEBIBYTE = KIBIBYTE ** 2;
const GIBIBYTE = KIBIBYTE ** 3;

@Pipe({
  name: 'fileSize',
})
export class FileSizePipe implements PipeTransform {
  transform(bytes: number | null | undefined): string {
    if (bytes === null || bytes === undefined || !Number.isFinite(bytes) || bytes < 0) {
      return '—';
    }

    if (bytes >= GIBIBYTE) {
      return `${(bytes / GIBIBYTE).toFixed(2)} GiB`;
    }

    if (bytes >= MEBIBYTE) {
      return `${(bytes / MEBIBYTE).toFixed(2)} MiB`;
    }

    if (bytes >= KIBIBYTE) {
      return `${(bytes / KIBIBYTE).toFixed(2)} KiB`;
    }

    return `${bytes} B`;
  }
}

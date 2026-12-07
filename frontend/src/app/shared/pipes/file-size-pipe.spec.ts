import { FileSizePipe } from './file-size-pipe';

describe('FileSizePipe', () => {
  const pipe = new FileSizePipe();

  it.each([
    [0, '0 B'],
    [512, '512 B'],
    [1024, '1.00 KiB'],
    [1536, '1.50 KiB'],
    [1024 ** 2, '1.00 MiB'],
    [10 * 1024 ** 2, '10.00 MiB'],
    [1024 ** 3, '1.00 GiB'],
  ])('should format %s bytes as %s', (bytes, expected) => {
    expect(pipe.transform(bytes)).toBe(expected);
  });

  it.each([null, undefined, -1, Number.NaN, Number.POSITIVE_INFINITY])(
    'should handle invalid or missing values: %s',
    (value) => {
      expect(pipe.transform(value)).toBe('—');
    },
  );
});

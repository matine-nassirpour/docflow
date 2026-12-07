import { TestBed } from '@angular/core/testing';

import { isTerminalStatus, type JobStatus as ProcessingStatus } from '../../../core/models/job';
import { JobStatus } from './job-status';

const STATUS_CASES: [ProcessingStatus, string, string][] = [
  ['QUEUED', 'Queued', 'queued'],
  ['PROCESSING', 'Processing', 'processing'],
  ['RETRYING', 'Retrying', 'retrying'],
  ['SUCCEEDED', 'Succeeded', 'succeeded'],
  ['FAILED', 'Failed', 'failed'],
  ['REJECTED', 'Rejected', 'rejected'],
];

describe('JobStatus', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [JobStatus],
    }).compileComponents();
  });

  it.each(STATUS_CASES)('should render the %s status', async (status, label, className) => {
    const fixture = TestBed.createComponent(JobStatus);

    fixture.componentRef.setInput('status', status);

    await fixture.whenStable();

    const element = fixture.nativeElement as HTMLElement;
    const badge = element.querySelector('.status');

    expect(badge?.textContent?.trim()).toBe(label);
    expect(badge?.classList.contains(className)).toBe(true);
  });

  it('should update when the input status changes', async () => {
    const fixture = TestBed.createComponent(JobStatus);

    fixture.componentRef.setInput('status', 'QUEUED');

    await fixture.whenStable();

    const element = fixture.nativeElement as HTMLElement;

    expect(element.textContent).toContain('Queued');

    fixture.componentRef.setInput('status', 'SUCCEEDED');

    await fixture.whenStable();

    expect(element.textContent).toContain('Succeeded');
  });
});

describe('isTerminalStatus', () => {
  const terminalStatuses: ProcessingStatus[] = ['SUCCEEDED', 'FAILED', 'REJECTED'];

  const activeStatuses: ProcessingStatus[] = ['QUEUED', 'PROCESSING', 'RETRYING'];

  it.each(terminalStatuses)('should identify %s as terminal', (status) => {
    expect(isTerminalStatus(status)).toBe(true);
  });

  it.each(activeStatuses)('should identify %s as non-terminal', (status) => {
    expect(isTerminalStatus(status)).toBe(false);
  });
});

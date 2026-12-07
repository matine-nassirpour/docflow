import { ChangeDetectionStrategy, Component, input } from '@angular/core';

import type { PdfResult } from '../../../core/models/processing-result';

@Component({
  selector: 'app-pdf-result',
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './result-views.scss',
  template: `
    <h2>PDF processing result</h2>

    <p>Page count: {{ result().page_count }}</p>

    <h2>Document metadata</h2>

    <dl class="metadata">
      <div>
        <dt>Title</dt>
        <dd>{{ result().metadata.title ?? '—' }}</dd>
      </div>

      <div>
        <dt>Author</dt>
        <dd>{{ result().metadata.author ?? '—' }}</dd>
      </div>

      <div>
        <dt>Subject</dt>
        <dd>{{ result().metadata.subject ?? '—' }}</dd>
      </div>

      <div>
        <dt>Creator</dt>
        <dd>{{ result().metadata.creator ?? '—' }}</dd>
      </div>

      <div>
        <dt>Producer</dt>
        <dd>{{ result().metadata.producer ?? '—' }}</dd>
      </div>
    </dl>

    <h2>Extracted text preview</h2>

    @if (result().text_preview; as text) {
      <pre class="text-preview">{{ text }}</pre>
    } @else {
      <p>No extractable text was found in the document.</p>
    }

    @if (result().text_preview_truncated) {
      <p class="preview-note">The extracted text preview has been truncated by the backend.</p>
    }
  `,
})
export class PdfResultView {
  readonly result = input.required<PdfResult>();
}

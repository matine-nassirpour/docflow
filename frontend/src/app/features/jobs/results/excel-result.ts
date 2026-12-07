import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { MatTableModule } from '@angular/material/table';

import type { ExcelResult } from '../../../core/models/processing-result';

@Component({
  selector: 'app-excel-result',
  imports: [MatTableModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './result-views.scss',
  template: `
    <h2>Excel processing result</h2>

    <p>Worksheet count: {{ result().worksheet_count }}</p>

    <div class="table-container">
      <table mat-table [dataSource]="result().worksheets" aria-label="Excel worksheets">
        <ng-container matColumnDef="name">
          <th mat-header-cell *matHeaderCellDef>Worksheet</th>
          <td mat-cell *matCellDef="let worksheet">
            {{ worksheet.name }}
          </td>
        </ng-container>

        <ng-container matColumnDef="rows">
          <th mat-header-cell *matHeaderCellDef>Rows</th>
          <td mat-cell *matCellDef="let worksheet">
            {{ worksheet.rows }}
          </td>
        </ng-container>

        <ng-container matColumnDef="columns">
          <th mat-header-cell *matHeaderCellDef>Columns</th>
          <td mat-cell *matCellDef="let worksheet">
            {{ worksheet.columns }}
          </td>
        </ng-container>

        <tr mat-header-row *matHeaderRowDef="displayedColumns"></tr>
        <tr mat-row *matRowDef="let row; columns: displayedColumns"></tr>
      </table>
    </div>

    <p class="preview-note">Counts are calculated by the backend document processor.</p>
  `,
})
export class ExcelResultView {
  readonly result = input.required<ExcelResult>();

  protected readonly displayedColumns = ['name', 'rows', 'columns'];
}

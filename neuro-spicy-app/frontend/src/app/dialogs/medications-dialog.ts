import { Component, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Observable } from 'rxjs';
import { ApiService } from '../core/api.service';
import { Medication } from '../core/models';
import { StoreService } from '../core/store.service';
import { ToastService } from '../core/toast.service';

export function to12h(hhmm: string): string {
  if (!hhmm) return '';
  const [h, m] = hhmm.split(':').map(Number);
  if (Number.isNaN(h)) return hhmm;
  return `${h % 12 || 12}:${String(m).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}`;
}

@Component({
  selector: 'app-medications-dialog',
  imports: [FormsModule],
  template: `
    <details class="add-panel">
      <summary>➕ Add new medication schedule</summary>
      <form class="tile-form" (ngSubmit)="add()">
        <label>
          Medication name
          <input name="name" [(ngModel)]="name" maxlength="200" placeholder="e.g. Advil, Vitamin D" required />
        </label>
        <label>
          Dosage
          <input name="dosage" [(ngModel)]="dosage" maxlength="200" placeholder="e.g. 200mg, 1 tablet" />
        </label>
        <label>
          Scheduled time
          <input name="time" type="time" [(ngModel)]="time" />
        </label>
        <button type="submit" class="btn primary" [disabled]="!name.trim() || busy()">Add Medication</button>
      </form>
    </details>

    @if (meds().length) {
      <ul class="rows">
        @for (m of meds(); track m.id) {
          <li>
            <div class="grow">
              <strong>{{ m.name }}</strong> <code>{{ m.dosage || 'N/A' }}</code>
              <small>Scheduled: {{ m.time || 'N/A' }}</small>
            </div>
            @if (m.taken_today) {
              <span class="status ok">Taken at {{ m.logged_at_time }}</span>
              <button type="button" class="btn secondary" [disabled]="busy()" (click)="reset(m)">Reset</button>
            } @else {
              <span class="status">Pending</span>
              <button type="button" class="btn primary" [disabled]="busy()" (click)="take(m)">Mark Taken</button>
            }
            <button type="button" class="icon-btn" [disabled]="busy()" [attr.aria-label]="'Remove ' + m.name" (click)="remove(m)">🗑️</button>
          </li>
        }
      </ul>
    } @else {
      <p class="empty">No medications added yet. Use the form above to schedule your doses.</p>
    }
  `,
})
export class MedicationsDialog implements OnInit {
  private api = inject(ApiService);
  private store = inject(StoreService);
  private toast = inject(ToastService);

  protected meds = signal<Medication[]>([]);
  protected busy = signal(false);
  protected name = '';
  protected dosage = '';
  protected time = new Date().toTimeString().slice(0, 5);

  ngOnInit() {
    this.store.run(this.api.getMedications(), (m) => this.meds.set(m));
  }

  /** One change at a time, so a double click doesn't send it twice. */
  private change(request: Observable<Medication[]>, done: () => void = () => {}) {
    if (this.busy()) return;
    this.busy.set(true);
    this.store.run(
      request,
      (m) => {
        this.meds.set(m);
        this.busy.set(false);
        done();
      },
      () => this.busy.set(false),
    );
  }

  add() {
    const name = this.name.trim();
    if (!name) return;
    this.change(this.api.addMedication({ name, dosage: this.dosage.trim(), time: to12h(this.time) }), () => {
      this.toast.show(`Added ${name} to schedule!`);
      this.name = '';
      this.dosage = '';
    });
  }

  take(med: Medication) {
    this.change(this.api.takeMedication(med.id), () => {
      this.toast.show(`Logged ${med.name} as taken!`);
      this.store.refreshEvents();
    });
  }

  reset(med: Medication) {
    this.change(this.api.resetMedication(med.id), () => this.store.refreshEvents());
  }

  remove(med: Medication) {
    if (!confirm(`Remove ${med.name} from your medication schedule?`)) return;
    this.change(this.api.deleteMedication(med.id));
  }
}

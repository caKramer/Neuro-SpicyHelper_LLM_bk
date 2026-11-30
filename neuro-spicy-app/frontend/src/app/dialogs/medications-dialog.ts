import { Component, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../core/api.service';
import { Medication } from '../core/models';
import { StoreService } from '../core/store.service';
import { ToastService } from '../core/toast.service';

function to12h(hhmm: string): string {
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
          <input name="name" [(ngModel)]="name" placeholder="e.g. Advil, Vitamin D" required />
        </label>
        <label>
          Dosage
          <input name="dosage" [(ngModel)]="dosage" placeholder="e.g. 200mg, 1 tablet" />
        </label>
        <label>
          Scheduled time
          <input name="time" type="time" [(ngModel)]="time" />
        </label>
        <button type="submit" class="btn primary" [disabled]="!name.trim()">Add Medication</button>
      </form>
    </details>

    @if (meds().length) {
      <ul class="rows">
        @for (m of meds(); track m.index) {
          <li>
            <div class="grow">
              <strong>{{ m.name }}</strong> <code>{{ m.dosage || 'N/A' }}</code>
              <small>Scheduled: {{ m.time || 'N/A' }}</small>
            </div>
            @if (m.taken_today) {
              <span class="status ok">Taken at {{ m.logged_at_time }}</span>
              <button type="button" class="btn secondary" (click)="reset(m)">Reset</button>
            } @else {
              <span class="status">Pending</span>
              <button type="button" class="btn primary" (click)="take(m)">Mark Taken</button>
            }
            <button type="button" class="icon-btn" [attr.aria-label]="'Remove ' + m.name" (click)="remove(m)">🗑️</button>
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
  protected name = '';
  protected dosage = '';
  protected time = new Date().toTimeString().slice(0, 5);

  ngOnInit() {
    this.store.run(this.api.getMedications(), (m) => this.meds.set(m));
  }

  add() {
    const name = this.name.trim();
    if (!name) return;
    this.store.run(this.api.addMedication({ name, dosage: this.dosage.trim(), time: to12h(this.time) }), (m) => {
      this.meds.set(m);
      this.toast.show(`Added ${name} to schedule!`);
      this.name = '';
      this.dosage = '';
    });
  }

  take(med: Medication) {
    this.store.run(this.api.takeMedication(med.index), (m) => {
      this.meds.set(m);
      this.toast.show(`Logged ${med.name} as taken!`);
      this.store.refreshEvents();
    });
  }

  reset(med: Medication) {
    this.store.run(this.api.resetMedication(med.index), (m) => this.meds.set(m));
  }

  remove(med: Medication) {
    if (!confirm(`Remove ${med.name} from your medication schedule?`)) return;
    this.store.run(this.api.deleteMedication(med.index), (m) => this.meds.set(m));
  }
}

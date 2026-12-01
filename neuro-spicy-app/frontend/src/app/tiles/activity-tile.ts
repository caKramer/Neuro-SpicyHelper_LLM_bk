import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../core/api.service';
import { chipColor, INTENSITIES, SENSORY_ENVIRONMENTS } from '../core/models';
import { StoreService } from '../core/store.service';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-activity-tile',
  imports: [FormsModule],
  template: `
    <div class="tile-head">
      <h3>🧘 Today's Activity Log</h3>
    </div>

    <form class="tile-form" (ngSubmit)="logActivity()">
      <label>
        Activity Name
        <input name="name" [(ngModel)]="name" maxlength="200" placeholder="e.g. Walking, Stretches, Dancing" required />
      </label>
      <label>
        Intensity Level
        <select name="intensity" [(ngModel)]="intensity">
          @for (i of intensities; track i) {
            <option>{{ i }}</option>
          }
        </select>
      </label>
      <label>
        Duration (minutes)
        <input name="duration" type="number" min="1" max="300" step="5" [(ngModel)]="duration" />
      </label>
      <label>
        Sensory Environment
        <select name="sensory" [(ngModel)]="sensory">
          @for (s of environments; track s) {
            <option>{{ s }}</option>
          }
        </select>
      </label>
      <button type="submit" class="btn primary span-2" [disabled]="!name.trim() || saving()">Log Activity</button>
    </form>

    @if (store.activities().length) {
      <p class="count">Today's logged movement ({{ store.activities().length }})</p>
      <ul class="log">
        @for (a of store.activities().slice().reverse(); track a.timestamp) {
          <li>
            <strong>{{ a.name }}</strong>
            <div class="chips">
              <span class="chip" style="background:#fbcfe8">Time · {{ a.time || a.time_str }}</span>
              @if (a.intensity !== 'N/A' || a.sensory !== 'N/A') {
                <span class="chip">Duration · {{ a.duration || 0 }} mins</span>
                <span class="chip" [style.background]="chip(a.intensity)">Intensity · {{ a.intensity }}</span>
                <span class="chip" [style.background]="chip(a.sensory)">Environment · {{ a.sensory }}</span>
              }
            </div>
          </li>
        }
      </ul>
    } @else {
      <p class="empty">No movement logged for today yet.</p>
    }
  `,
})
export class ActivityTile {
  protected store = inject(StoreService);
  private api = inject(ApiService);
  private toast = inject(ToastService);

  protected intensities = INTENSITIES;
  protected environments = SENSORY_ENVIRONMENTS;
  protected chip = chipColor;

  protected name = '';
  protected duration = 15;
  protected intensity = INTENSITIES[0];
  protected sensory = SENSORY_ENVIRONMENTS[0];
  protected saving = signal(false);

  logActivity() {
    const name = this.name.trim();
    if (!name) return;
    this.saving.set(true);
    const duration = Math.min(300, Math.max(1, Math.round(this.duration || 15)));
    this.api.logActivity({ name, duration, intensity: this.intensity, sensory: this.sensory }).subscribe({
      next: () => {
        this.toast.show(`Logged ${name}!`);
        this.name = '';
        this.saving.set(false);
        this.store.afterActivityLogged();
      },
      error: () => {
        this.toast.error(`Could not log ${name}.`);
        this.saving.set(false);
      },
    });
  }
}

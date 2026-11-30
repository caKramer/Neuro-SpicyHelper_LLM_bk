import { Component, inject, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../core/api.service';
import { ColorPair, TileId } from '../core/models';
import { StoreService } from '../core/store.service';
import { ToastService } from '../core/toast.service';

const TILES: { id: TileId; label: string }[] = [
  { id: 'calendar', label: '📅 Calendar' },
  { id: 'meal', label: '🍽️ Meal Tracker' },
  { id: 'activity', label: '🧘 Activity' },
  { id: 'foods', label: '🍱 Decision Assistant' },
];

@Component({
  selector: 'app-settings',
  imports: [FormsModule],
  template: `
    <section class="card">
      <h2>👤 User Profile</h2>
      <form class="inline" (ngSubmit)="saveName()">
        <label>
          Your name
          <input name="user_name" [(ngModel)]="name" placeholder="e.g. Callista" />
        </label>
        <button type="submit" class="btn primary">Save Name</button>
      </form>
    </section>

    <section class="card">
      <h2>🎨 Style Customization</h2>
      <div class="swatches">
        @for (t of tiles; track t.id) {
          <fieldset>
            <legend>{{ t.label }}</legend>
            <div class="preview" [style.background]="colors[t.id].bg" [style.color]="colors[t.id].text">Aa</div>
            <label>Background <input type="color" [name]="t.id + '_bg'" [(ngModel)]="colors[t.id].bg" /></label>
            <label>Text <input type="color" [name]="t.id + '_text'" [(ngModel)]="colors[t.id].text" /></label>
          </fieldset>
        }
      </div>
      <button type="button" class="btn primary" (click)="saveColors()">💾 Save Style Preferences</button>
    </section>

    <section class="card">
      <h2>⚙️ Data Management</h2>
      <p class="hint">Manage dashboard layout and calendar data.</p>
      <div class="actions">
        <button type="button" class="btn secondary" (click)="resetLayout()">Reset Dashboard Layout to Default (2×2 Grid)</button>
        <button type="button" class="btn secondary" (click)="purge()">🧹 Purge Duplicate Calendar Sync Events</button>
      </div>
    </section>
  `,
  styles: `
    .card {
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 18px 20px;
      margin-bottom: 18px;
    }
    h2 {
      margin: 0 0 12px;
      font-size: 1.1rem;
    }
    .inline {
      display: flex;
      gap: 12px;
      align-items: end;
      flex-wrap: wrap;
    }
    .inline label {
      display: flex;
      flex-direction: column;
      gap: 4px;
      min-width: 260px;
    }
    .swatches {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
      gap: 12px;
      margin-bottom: 14px;
    }
    fieldset {
      border: 1px solid var(--line);
      border-radius: 10px;
      padding: 10px 12px;
      display: grid;
      gap: 8px;
    }
    legend {
      font-weight: 600;
      padding: 0 4px;
    }
    fieldset label {
      display: flex;
      align-items: center;
      justify-content: space-between;
    }
    .preview {
      border-radius: 8px;
      padding: 10px;
      font-weight: 700;
      text-align: center;
    }
    .actions {
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
    }
  `,
})
export class SettingsPage implements OnInit {
  private api = inject(ApiService);
  private store = inject(StoreService);
  private toast = inject(ToastService);

  protected tiles = TILES;
  protected name = '';
  protected colors = {} as Record<TileId, ColorPair>;

  ngOnInit() {
    const s = this.store.settings()!;
    this.name = s.user_name;
    this.colors = structuredClone(s.colors);
  }

  saveName() {
    this.store.run(this.api.updateSettings({ user_name: this.name.trim() }), (s) => {
      this.store.settings.set(s);
      this.toast.show('Name saved!');
    });
  }

  saveColors() {
    this.store.run(this.api.updateSettings({ colors: this.colors }), (s) => {
      this.store.settings.set(s);
      this.toast.show('Preferences saved!');
    });
  }

  resetLayout() {
    this.store.run(this.api.resetLayout(), (s) => {
      this.store.settings.set(s);
      this.toast.show('Layout reset to the default 2×2 grid.');
    });
  }

  purge() {
    this.store.run(this.api.purgeDuplicateEvents(), ({ removed }) => {
      this.store.refreshEvents();
      this.toast.show(removed ? `Removed ${removed} duplicate event(s).` : 'Calendar is already clean!');
    });
  }
}

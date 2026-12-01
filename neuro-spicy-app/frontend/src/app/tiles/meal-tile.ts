import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../core/api.service';
import { chipColor, EFFORT_LEVELS, MEAL_TYPES } from '../core/models';
import { StoreService } from '../core/store.service';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-meal-tile',
  imports: [FormsModule],
  template: `
    <div class="tile-head">
      <h3>🍽️ Today's Meal Tracker</h3>
      <button type="button" class="btn secondary" (click)="logWater()">🥛 Quick Log Water</button>
    </div>

    <form class="tile-form" (ngSubmit)="logMeal()">
      <label>
        Meal / Food Item
        <input name="name" [(ngModel)]="name" maxlength="200" placeholder="e.g. Oatmeal with berries" required />
      </label>
      <label>
        Meal Type
        <select name="type" [(ngModel)]="type">
          @for (t of mealTypes; track t) {
            <option>{{ t }}</option>
          }
        </select>
      </label>
      <label>
        Est. Calories
        <input name="calories" type="number" min="0" max="3000" step="50" [(ngModel)]="calories" />
      </label>
      <label>
        Prep Effort
        <select name="effort" [(ngModel)]="effort">
          @for (e of effortLevels; track e) {
            <option>{{ e }}</option>
          }
        </select>
      </label>
      <button type="submit" class="btn primary span-2" [disabled]="!name.trim() || saving()">Log Meal</button>
    </form>

    @if (store.meals().length) {
      <p class="count">Today's logged items ({{ store.meals().length }})</p>
      <ul class="log">
        @for (m of store.meals().slice().reverse(); track $index) {
          <li>
            <strong>{{ m.name }}</strong>
            <div class="chips">
              @if (m.time_str || m.time) {
                <span class="chip" style="background:#fbcfe8">Time · {{ m.time_str || m.time }}</span>
              }
              <span class="chip" [style.background]="chip(m.type)">Type · {{ m.type }}</span>
              <span class="chip">Calories · {{ m.calories || 0 }} kcal</span>
              <span class="chip" [style.background]="chip(m.effort)">Prep · {{ m.effort || 'N/A' }}</span>
            </div>
          </li>
        }
      </ul>
    } @else {
      <p class="empty">No meals logged yet today.</p>
    }
  `,
})
export class MealTile {
  protected store = inject(StoreService);
  private api = inject(ApiService);
  private toast = inject(ToastService);

  protected mealTypes = MEAL_TYPES;
  protected effortLevels = EFFORT_LEVELS;
  protected chip = chipColor;

  protected name = '';
  protected type = 'Breakfast';
  protected calories = 300;
  protected effort = 'None';
  protected saving = signal(false);

  logWater() {
    this.store.run(this.api.logWater(), () => {
      this.toast.show('Logged 1 cup of water!');
      this.store.afterMealLogged();
    });
  }

  logMeal() {
    const name = this.name.trim();
    if (!name) return;
    this.saving.set(true);
    this.api.logMeal({ name, type: this.type, calories: this.calories || 0, effort: this.effort }).subscribe({
      next: () => {
        this.toast.show(`Logged ${name}!`);
        this.name = '';
        this.saving.set(false);
        this.store.afterMealLogged();
      },
      error: () => {
        this.toast.error(`Could not log ${name}.`);
        this.saving.set(false);
      },
    });
  }
}

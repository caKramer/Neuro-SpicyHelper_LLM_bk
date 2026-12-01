import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../core/api.service';
import { EFFORT_LEVELS, FOOD_CATEGORIES, SafeFood, TASTES, TEMPERATURES, TEXTURES } from '../core/models';
import { StoreService } from '../core/store.service';
import { ToastService } from '../core/toast.service';

const blankFood = (): Omit<SafeFood, 'id'> => ({
  name: '',
  category: 'Breakfast',
  texture: 'Soft',
  taste: 'Sweet',
  temp: 'Cold',
  effort: 'Low',
  notes: '',
});

@Component({
  selector: 'app-foods-dialog',
  imports: [FormsModule],
  template: `
    <p class="hint">A low-demand registry of go-to favorite foods and meal options. Edits save as you go.</p>

    <div class="toolbar">
      <input type="search" [ngModel]="query()" (ngModelChange)="query.set($event)"
             placeholder="Search by name, category, texture…" aria-label="Filter foods" />
      <button type="button" class="btn primary" (click)="adding.set(!adding())">
        {{ adding() ? 'Cancel' : '➕ Add Favorite Food' }}
      </button>
    </div>

    @if (adding()) {
      <form class="tile-form add-food" (ngSubmit)="add()">
        <label>Food name <input name="name" [(ngModel)]="draft.name" maxlength="200" required /></label>
        <label>Category
          <select name="category" [(ngModel)]="draft.category">
            @for (o of categories; track o) { <option>{{ o }}</option> }
          </select>
        </label>
        <label>Texture
          <select name="texture" [(ngModel)]="draft.texture">
            @for (o of textures; track o) { <option>{{ o }}</option> }
          </select>
        </label>
        <label>Taste
          <select name="taste" [(ngModel)]="draft.taste">
            @for (o of tastes; track o) { <option>{{ o }}</option> }
          </select>
        </label>
        <label>Temperature
          <select name="temp" [(ngModel)]="draft.temp">
            @for (o of temps; track o) { <option>{{ o }}</option> }
          </select>
        </label>
        <label>Preparation effort
          <select name="effort" [(ngModel)]="draft.effort">
            @for (o of efforts; track o) { <option>{{ o }}</option> }
          </select>
        </label>
        <label class="span-2">Notes / prep tips
          <input name="notes" [(ngModel)]="draft.notes" maxlength="2000" placeholder="e.g. Microwave for 90s" />
        </label>
        <button type="submit" class="btn primary span-2" [disabled]="!draft.name.trim()">Save Food to Registry</button>
      </form>
    }

    @if (visible().length) {
      <div class="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Food item</th><th>Category</th><th>Texture</th><th>Taste</th>
              <th>Effort</th><th>Temperature</th><th>Notes & prep tips</th><th></th>
            </tr>
          </thead>
          <tbody>
            @for (f of visible(); track f.id) {
              <tr>
                <td><input [(ngModel)]="f.name" maxlength="200" (change)="save(f)" aria-label="Food item" /></td>
                <td><select [(ngModel)]="f.category" (change)="save(f)" aria-label="Category">
                  @for (o of categories; track o) { <option>{{ o }}</option> }
                </select></td>
                <td><select [(ngModel)]="f.texture" (change)="save(f)" aria-label="Texture">
                  @for (o of textures; track o) { <option>{{ o }}</option> }
                </select></td>
                <td><select [(ngModel)]="f.taste" (change)="save(f)" aria-label="Taste">
                  @for (o of tastes; track o) { <option>{{ o }}</option> }
                </select></td>
                <td><select [(ngModel)]="f.effort" (change)="save(f)" aria-label="Effort">
                  @for (o of efforts; track o) { <option>{{ o }}</option> }
                </select></td>
                <td><select [(ngModel)]="f.temp" (change)="save(f)" aria-label="Temperature">
                  @for (o of temps; track o) { <option>{{ o }}</option> }
                </select></td>
                <td><input class="notes" [(ngModel)]="f.notes" maxlength="2000" (change)="save(f)" aria-label="Notes" /></td>
                <td><button type="button" class="icon-btn" [attr.aria-label]="'Delete ' + f.name" (click)="remove(f)">🗑️</button></td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    } @else {
      <p class="empty">No favorite foods found matching your search.</p>
    }
  `,
  styles: `
    .toolbar {
      display: flex;
      gap: 10px;
      margin-bottom: 12px;
    }
    .toolbar input {
      flex: 1;
    }
    .add-food {
      margin-bottom: 14px;
      padding: 12px;
      border: 1px solid var(--line);
      border-radius: 10px;
    }
    .table-scroll {
      overflow-x: auto;
    }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.9rem;
    }
    th {
      text-align: left;
      font-weight: 600;
      padding: 6px;
      border-bottom: 1px solid var(--line);
      white-space: nowrap;
    }
    td {
      padding: 4px;
      border-bottom: 1px solid var(--line);
    }
    td input,
    td select {
      width: 100%;
      min-width: 90px;
    }
    td .notes {
      min-width: 200px;
    }
  `,
})
export class FoodsDialog implements OnInit {
  private api = inject(ApiService);
  private store = inject(StoreService);
  private toast = inject(ToastService);

  protected categories = FOOD_CATEGORIES;
  protected textures = TEXTURES;
  protected tastes = TASTES;
  protected temps = TEMPERATURES;
  protected efforts = EFFORT_LEVELS;

  protected foods = signal<SafeFood[]>([]);
  protected query = signal('');
  protected adding = signal(false);
  protected draft = blankFood();

  protected visible = computed(() => {
    const q = this.query().trim().toLowerCase();
    if (!q) return this.foods();
    return this.foods().filter((f) =>
      [f.name, f.category, f.texture, f.taste, f.effort, f.temp, f.notes].some((v) => (v ?? '').toLowerCase().includes(q)),
    );
  });

  ngOnInit() {
    this.store.run(this.api.getSafeFoods(), (f) => this.foods.set(f));
  }

  add() {
    const name = this.draft.name.trim();
    if (!name) return;
    this.store.run(this.api.addSafeFood({ ...this.draft, name }), (food) => {
      this.foods.update((f) => [...f, food]);
      this.toast.show(`Added ${name}!`);
      this.draft = blankFood();
      this.adding.set(false);
    });
  }

  save(food: SafeFood) {
    if (!food.name.trim()) {
      this.toast.error('A food needs a name.');
      return;
    }
    this.store.run(this.api.updateSafeFood(food));
  }

  remove(food: SafeFood) {
    if (!confirm(`Delete ${food.name} from your favorite foods?`)) return;
    this.store.run(this.api.deleteSafeFood(food.id), () => this.foods.update((f) => f.filter((x) => x.id !== food.id)));
  }
}

import { Component, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../core/api.service';
import { SHOPPING_CATEGORIES, ShoppingItem } from '../core/models';
import { StoreService } from '../core/store.service';

@Component({
  selector: 'app-shopping-dialog',
  imports: [FormsModule],
  template: `
    <form class="tile-form" (ngSubmit)="add()">
      <label>
        Add item
        <input name="item" [(ngModel)]="newItem" placeholder="e.g. Bananas" />
      </label>
      <label>
        Category
        <select name="category" [(ngModel)]="newCategory">
          @for (c of categories; track c) {
            <option>{{ c }}</option>
          }
        </select>
      </label>
      <button type="submit" class="btn primary span-2" [disabled]="!newItem.trim()">Add Item</button>
    </form>

    @if (items().length) {
      <ul class="rows">
        @for (entry of items(); track $index) {
          <li [class.done]="entry.bought">
            <label class="checkbox grow">
              <input type="checkbox" [checked]="entry.bought" (change)="toggle($index)" />
              {{ entry.item }} <small>({{ entry.category }})</small>
            </label>
            <button type="button" class="icon-btn" [attr.aria-label]="'Remove ' + entry.item" (click)="remove($index)">🗑️</button>
          </li>
        }
      </ul>
      <button type="button" class="btn secondary" (click)="clearBought()">Clear bought items</button>
    } @else {
      <p class="empty">Your shopping list is empty.</p>
    }
  `,
  styles: `
    .done {
      opacity: 0.55;
      text-decoration: line-through;
    }
    .checkbox {
      display: flex;
      align-items: center;
      gap: 8px;
      cursor: pointer;
    }
  `,
})
export class ShoppingDialog implements OnInit {
  private api = inject(ApiService);
  private store = inject(StoreService);

  protected categories = SHOPPING_CATEGORIES;
  protected items = signal<ShoppingItem[]>([]);
  protected newItem = '';
  protected newCategory = SHOPPING_CATEGORIES[0];

  ngOnInit() {
    this.store.run(this.api.getShopping(), (items) => this.items.set(items));
  }

  /** Every change saves immediately; no separate "Save Changes" step to forget. */
  private save(items: ShoppingItem[]) {
    this.items.set(items);
    this.store.run(this.api.saveShopping(items));
  }

  add() {
    const item = this.newItem.trim();
    if (!item) return;
    this.save([...this.items(), { item, category: this.newCategory, bought: false }]);
    this.newItem = '';
  }

  toggle(index: number) {
    this.save(this.items().map((it, i) => (i === index ? { ...it, bought: !it.bought } : it)));
  }

  remove(index: number) {
    this.save(this.items().filter((_, i) => i !== index));
  }

  clearBought() {
    this.save(this.items().filter((it) => !it.bought));
  }
}

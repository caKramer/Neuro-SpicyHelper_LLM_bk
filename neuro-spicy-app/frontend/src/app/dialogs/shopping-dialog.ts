import { Component, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../core/api.service';
import { SHOPPING_CATEGORIES, ShoppingItem } from '../core/models';
import { StoreService } from '../core/store.service';

@Component({
  selector: 'app-shopping-dialog',
  imports: [FormsModule],
  template: `
    @if (items(); as list) {
      <form class="tile-form" (ngSubmit)="add()">
        <label>
          Add item
          <input name="item" [(ngModel)]="newItem" maxlength="200" placeholder="e.g. Bananas" />
        </label>
        <label>
          Category
          <select name="category" [(ngModel)]="newCategory">
            @for (c of categories; track c) {
              <option>{{ c }}</option>
            }
          </select>
        </label>
        <button type="submit" class="btn primary span-2" [disabled]="!newItem.trim() || adding()">Add Item</button>
      </form>

      @if (list.length) {
        <ul class="rows">
          @for (entry of list; track entry.id) {
            <li [class.done]="entry.bought">
              <label class="checkbox grow">
                <input #box type="checkbox" [checked]="entry.bought" (change)="toggle(entry, box)" />
                {{ entry.item }} <small>({{ entry.category }})</small>
              </label>
              <button type="button" class="icon-btn" [attr.aria-label]="'Remove ' + entry.item" (click)="remove(entry)">🗑️</button>
            </li>
          }
        </ul>
        <button type="button" class="btn secondary" (click)="clearBought()">Clear bought items</button>
      } @else {
        <p class="empty">Your shopping list is empty.</p>
      }
    } @else if (failed()) {
      <p class="empty">Your shopping list could not be loaded.</p>
      <button type="button" class="btn primary" (click)="load()">Try again</button>
    } @else {
      <p class="empty">Loading…</p>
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
  /** null until loaded */
  protected items = signal<ShoppingItem[] | null>(null);
  protected failed = signal(false);
  protected adding = signal(false);
  protected newItem = '';
  protected newCategory = SHOPPING_CATEGORIES[0];

  ngOnInit() {
    this.load();
  }

  protected load() {
    this.failed.set(false);
    this.store.run(this.api.getShopping(), (items) => this.items.set(items), () => this.failed.set(true));
  }

  private update(change: (items: ShoppingItem[]) => ShoppingItem[]) {
    this.items.update((items) => items && change(items));
  }

  add() {
    const item = this.newItem.trim();
    if (!item || this.adding()) return;
    this.adding.set(true);
    this.store.run(
      this.api.addShoppingItem({ item, category: this.newCategory }),
      (added) => {
        this.update((items) => [...items, added]);
        this.newItem = '';
        this.adding.set(false);
      },
      () => this.adding.set(false),
    );
  }

  toggle(entry: ShoppingItem, box: HTMLInputElement) {
    this.store.run(
      this.api.setShoppingItemBought(entry.id, box.checked),
      (changed) => this.update((items) => items.map((it) => (it.id === changed.id ? changed : it))),
      () => {
        box.checked = entry.bought;
        this.load();
      },
    );
  }

  remove(entry: ShoppingItem) {
    this.store.run(
      this.api.deleteShoppingItem(entry.id),
      () => this.update((items) => items.filter((it) => it.id !== entry.id)),
      () => this.load(),
    );
  }

  clearBought() {
    this.store.run(this.api.clearBoughtShopping(), (items) => this.items.set(items), () => this.load());
  }
}

import { Component, computed, DestroyRef, inject, signal } from '@angular/core';
import { Gridster, GridsterConfig, GridsterItem, GridsterItemConfig } from 'angular-gridster2';
import { ApiService } from '../core/api.service';
import { Modal } from '../core/modal';
import { LayoutItem, TileId } from '../core/models';
import { StoreService } from '../core/store.service';
import { FoodsDialog } from '../dialogs/foods-dialog';
import { MedicationsDialog } from '../dialogs/medications-dialog';
import { ShoppingDialog } from '../dialogs/shopping-dialog';
import { ActivityTile } from '../tiles/activity-tile';
import { AssistantTile } from '../tiles/assistant-tile';
import { CalendarTile } from '../tiles/calendar-tile';
import { MealTile } from '../tiles/meal-tile';

type DialogId = 'meds' | 'shopping' | 'foods';

interface TileItem extends GridsterItemConfig {
  id: TileId;
}

const TILE_LABELS: Record<TileId, string> = {
  calendar: 'Calendar',
  activity: 'Activity',
  meal: 'Meals',
  foods: 'Decision Assistant',
};

@Component({
  selector: 'app-dashboard',
  imports: [Gridster, GridsterItem, Modal, CalendarTile, ActivityTile, MealTile, AssistantTile, MedicationsDialog, ShoppingDialog, FoodsDialog],
  template: `
    @if (store.capacity(); as cap) {
      <section class="metrics">
        <article class="metric">
          <h3>🥄 Spoons Capacity</h3>
          <p class="value">{{ cap.spoons_count }} <span>/ {{ cap.max_spoons }}</span></p>
          <p class="desc">How much energy do you have today?</p>
          <input type="range" min="0" [max]="cap.max_spoons" [value]="cap.spoons_count"
                 aria-label="Adjust spoons" (change)="setSpoons($event)" />
        </article>
        <article class="metric">
          <h3>🥛 Hydration Log</h3>
          <p class="value">{{ cap.water_count }} <span>/ {{ cap.max_water }} cups</span></p>
          <p class="desc">Have you had anything to drink today?</p>
          <input type="range" min="0" [max]="cap.max_water" [value]="cap.water_count"
                 aria-label="Adjust cups of water" (change)="setWater($event)" />
        </article>
        <article class="metric">
          <h3>💊 Medications</h3>
          <p class="value small">Daily Log</p>
          <p class="desc">Did you remember to take your meds?</p>
          <button type="button" class="btn secondary" (click)="dialog.set('meds')">Open Meds Log</button>
        </article>
        <article class="metric">
          <h3>🛒 Shopping List</h3>
          <p class="value small">Manage Items</p>
          <p class="desc">What groceries or supplies do you need?</p>
          <button type="button" class="btn secondary" (click)="dialog.set('shopping')">Open Shopping List</button>
        </article>
        <article class="metric">
          <h3>🍱 Favorite Foods</h3>
          <p class="value small">Registry</p>
          <p class="desc">What are your favorite foods right now?</p>
          <button type="button" class="btn secondary" (click)="dialog.set('foods')">Open Favorite Foods</button>
        </article>
      </section>
    }

    @if (tiles().length) {
      <div class="grid-host">
        <gridster [options]="gridOptions">
          @for (tile of tiles(); track tile.id) {
            <gridster-item [item]="tile">
              <div class="tile" [style.background]="colors()[tile.id].bg" [style.color]="colors()[tile.id].text">
                <div class="drag-handle" [attr.aria-label]="'Drag to move the ' + labels[tile.id] + ' tile'">
                  <span>⠿ {{ labels[tile.id] }}</span>
                </div>
                <div class="tile-body">
                  @switch (tile.id) {
                    @case ('calendar') { <app-calendar-tile /> }
                    @case ('activity') { <app-activity-tile /> }
                    @case ('meal') { <app-meal-tile /> }
                    @case ('foods') { <app-assistant-tile /> }
                  }
                </div>
              </div>
            </gridster-item>
          }
        </gridster>
      </div>
    }

    <app-modal heading="Medication Tracker" [open]="dialog() === 'meds'" (closed)="dialog.set(null)">
      @if (dialog() === 'meds') { <app-medications-dialog /> }
    </app-modal>
    <app-modal heading="Shopping List" [open]="dialog() === 'shopping'" (closed)="dialog.set(null)">
      @if (dialog() === 'shopping') { <app-shopping-dialog /> }
    </app-modal>
    <app-modal heading="🍱 Favorite Food Registry" [wide]="true" [open]="dialog() === 'foods'" (closed)="dialog.set(null)">
      @if (dialog() === 'foods') { <app-foods-dialog /> }
    </app-modal>
  `,
  styleUrl: './dashboard.scss',
})
export class Dashboard {
  protected store = inject(StoreService);
  private api = inject(ApiService);

  protected labels = TILE_LABELS;
  protected dialog = signal<DialogId | null>(null);

  protected colors = computed(() => this.store.settings()!.colors);

  /** Gridster mutates these items in place while dragging, so build them once per loaded layout. */
  protected tiles = computed<TileItem[]>(() =>
    (this.store.settings()?.layout ?? []).map((l) => ({ id: l.i, x: l.x, y: l.y, cols: l.w, rows: l.h })),
  );

  private saveTimer?: ReturnType<typeof setTimeout>;

  protected readonly gridOptions: GridsterConfig = {
    gridType: 'verticalFixed',
    fixedRowHeight: 30,
    margin: 16,
    outerMargin: false,
    minCols: 12,
    maxCols: 12,
    minRows: 1,
    maxItemRows: 60,
    minItemCols: 3,
    minItemRows: 8,
    mobileBreakpoint: 760,
    keepFixedHeightInMobile: true,
    setGridSize: true, // grow the grid with its tiles so the page scrolls, not the grid
    compactType: 'compactUp',
    pushItems: true,
    displayGrid: 'onDrag&Resize',
    draggable: { enabled: true, dragHandleClass: 'drag-handle', ignoreContent: true },
    resizable: { enabled: true },
    itemChangeCallback: () => this.queueLayoutSave(),
  };

  setSpoons(event: Event) {
    const value = Number((event.target as HTMLInputElement).value);
    this.store.run(this.api.updateCapacity({ spoons_count: value }), (c) => this.store.capacity.set(c));
  }

  setWater(event: Event) {
    const value = Number((event.target as HTMLInputElement).value);
    this.store.run(this.api.updateCapacity({ water_count: value }), (c) => this.store.capacity.set(c));
  }

  constructor() {
    // Save now rather than later, when it could undo a layout reset made on the settings page
    inject(DestroyRef).onDestroy(() => {
      if (this.saveTimer !== undefined) this.saveLayout();
    });
  }

  private queueLayoutSave() {
    clearTimeout(this.saveTimer);
    this.saveTimer = setTimeout(() => this.saveLayout(), 400);
  }

  private saveLayout() {
    clearTimeout(this.saveTimer);
    this.saveTimer = undefined;
    const layout: LayoutItem[] = this.tiles().map((t) => ({ i: t.id, x: t.x, y: t.y, w: t.cols, h: t.rows }));
    // Patch the stored settings in place rather than via set(): the grid already shows this
    // layout, and notifying would rebuild every tile. The patch keeps it when switching tabs.
    this.store.settings()!.layout = layout;
    this.store.run(this.api.updateSettings({ layout }));
  }
}

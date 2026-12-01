import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Type } from '@angular/core';
import { Settings } from './core/models';
import { StoreService } from './core/store.service';
import { MedicationsDialog, to12h } from './dialogs/medications-dialog';
import { ShoppingDialog } from './dialogs/shopping-dialog';
import { Dashboard } from './pages/dashboard';
import { AssistantTile } from './tiles/assistant-tile';
import { CalendarTile } from './tiles/calendar-tile';

let http: HttpTestingController;

beforeEach(() => {
  TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
  http = TestBed.inject(HttpTestingController);
});

async function settle(f: ComponentFixture<unknown>) {
  f.detectChanges();
  await f.whenStable();
  f.detectChanges();
}

async function create<T>(type: Type<T>) {
  const f = TestBed.createComponent(type);
  await settle(f);
  return f;
}

const button = (f: ComponentFixture<unknown>, text: string) =>
  [...(f.nativeElement as HTMLElement).querySelectorAll('button')].find((b) => b.textContent!.includes(text))!;

const settings = { user_name: '', colors: {}, layout: [] } as unknown as Settings;

describe('ShoppingDialog', () => {
  const milk = { id: 7, item: 'Milk', category: 'Dairy', bought: false };

  it('does not claim the list is empty, or allow adding, when it could not be loaded', async () => {
    const f = await create(ShoppingDialog);
    http.expectOne('/api/shopping').flush(null, { status: 500, statusText: 'x' });
    await settle(f);
    expect(f.nativeElement.textContent).not.toContain('Your shopping list is empty');
    expect(f.nativeElement.querySelector('form')).toBeNull();
    button(f, 'Try again').click();
    http.expectOne('/api/shopping').flush([milk]);
    await settle(f);
    expect(f.nativeElement.textContent).toContain('Milk');
  });

  it('adds one item without sending the rest of the list', async () => {
    const f = await create(ShoppingDialog);
    http.expectOne('/api/shopping').flush([milk]);
    await settle(f);
    f.componentInstance['newItem'] = 'Eggs';
    f.componentInstance.add();
    const req = http.expectOne('/api/shopping');
    expect([req.request.method, req.request.body]).toEqual(['POST', { item: 'Eggs', category: 'Produce' }]);
    req.flush({ id: 8, item: 'Eggs', category: 'Produce', bought: false });
    await settle(f);
    expect(f.nativeElement.querySelectorAll('li').length).toBe(2);
  });

  it('goes back to what is saved when a change fails', async () => {
    const f = await create(ShoppingDialog);
    http.expectOne('/api/shopping').flush([milk]);
    await settle(f);
    f.nativeElement.querySelector('li input').click();
    http.expectOne('/api/shopping/7').flush(null, { status: 500, statusText: 'x' });
    http.expectOne('/api/shopping').flush([milk]);
    await settle(f);
    expect(f.nativeElement.querySelector('li input').checked).toBe(false);
  });
});

describe('MedicationsDialog', () => {
  const med = { id: 5, name: 'A', dosage: '', time: '', taken: false, taken_today: false, logged_at_time: null };

  it('leaves an empty time empty', () => {
    expect(to12h('')).toBe('');
    expect(to12h('00:05')).toBe('12:05 AM');
  });

  it('sends one request for a double click, addressed by id', async () => {
    const f = await create(MedicationsDialog);
    http.expectOne('/api/medications').flush([med]);
    await settle(f);
    const b = button(f, 'Mark Taken');
    b.click();
    b.click();
    http.expectOne('/api/medications/5/taken').flush([{ ...med, taken: true, taken_today: true }]);
    http.expectOne('/api/calendar/events');
    await settle(f);
    button(f, 'Reset').click();
    http.expectOne('/api/medications/5/reset').flush([med]);
    http.expectOne('/api/calendar/events');
  });

  it('works again after a failure', async () => {
    const f = await create(MedicationsDialog);
    http.expectOne('/api/medications').flush([med]);
    await settle(f);
    button(f, 'Mark Taken').click();
    http.expectOne('/api/medications/5/taken').flush(null, { status: 500, statusText: 'x' });
    await settle(f);
    expect(button(f, 'Mark Taken').disabled).toBe(false);
  });
});

describe('AssistantTile', () => {
  it('drops an answer that was asked for in another mode', async () => {
    const f = await create(AssistantTile);
    f.componentInstance.generate();
    const req = http.expectOne('/api/assistant');
    f.componentInstance.setMode('task');
    expect(req.cancelled).toBe(true);
    await settle(f);
    expect(f.componentInstance['loading']()).toBe(false);
  });
});

describe('CalendarTile', () => {
  it('shows the whole day', () => {
    const options = TestBed.runInInjectionContext(() => new CalendarTile())['options'];
    expect([options.slotMinTime, options.slotMaxTime]).toEqual(['00:00:00', '24:00:00']);
  });

  it('asks before cleaning', () => {
    const tile = TestBed.runInInjectionContext(() => new CalendarTile());
    const ask = vi.spyOn(window, 'confirm').mockReturnValue(false);
    tile['cleanStale']();
    http.expectNone('/api/calendar/clean-stale');
    ask.mockReturnValue(true);
    tile['cleanStale']();
    http.expectOne('/api/calendar/clean-stale');
    ask.mockRestore();
  });
});

describe('Dashboard', () => {
  it('shows the real hydration maximum', async () => {
    const store = TestBed.inject(StoreService);
    store.settings.set(settings);
    store.capacity.set({ spoons_count: 5, water_count: 2, energy: 'Low', max_spoons: 12, max_water: 16 });
    const f = await create(Dashboard);
    expect(f.nativeElement.textContent).toContain('/ 16 cups');
  });

  it('saves a pending layout when leaving, so it cannot undo a reset made afterwards', async () => {
    TestBed.inject(StoreService).settings.set(settings);
    const f = await create(Dashboard);
    f.componentInstance['gridOptions'].itemChangeCallback!({} as never, {} as never);
    f.destroy();
    http.expectOne('/api/settings');
    await new Promise((r) => setTimeout(r, 450));
    http.expectNone('/api/settings');
  });
});

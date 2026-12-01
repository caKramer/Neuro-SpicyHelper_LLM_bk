import { HttpErrorResponse } from '@angular/common/http';
import { inject, Injectable, signal } from '@angular/core';
import { Observable } from 'rxjs';
import { ApiService } from './api.service';
import { Activity, CalendarEvent, Capacity, Meal, Settings } from './models';
import { ToastService } from './toast.service';

/**
 * Shared, signal-based app state. Anything that changes what more than one tile shows
 * (e.g. logging a drink bumps hydration, and every log shows up on the calendar)
 * goes through here so the affected views refresh together.
 */
@Injectable({ providedIn: 'root' })
export class StoreService {
  private api = inject(ApiService);
  private toast = inject(ToastService);

  readonly settings = signal<Settings | null>(null);
  readonly settingsFailed = signal(false);
  readonly capacity = signal<Capacity | null>(null);
  readonly meals = signal<Meal[]>([]);
  readonly activities = signal<Activity[]>([]);
  readonly events = signal<CalendarEvent[]>([]);

  loadAll() {
    this.loadSettings();
    this.refreshCapacity();
    this.refreshMeals();
    this.refreshActivities();
    this.refreshEvents();
  }

  loadSettings() {
    this.settingsFailed.set(false);
    this.run(this.api.getSettings(), (s) => this.settings.set(s), () => this.settingsFailed.set(true));
  }
  refreshCapacity() {
    this.run(this.api.getCapacity(), (c) => this.capacity.set(c));
  }
  refreshMeals() {
    this.run(this.api.getMeals(), (m) => this.meals.set(m));
  }
  refreshActivities() {
    this.run(this.api.getActivities(), (a) => this.activities.set(a));
  }
  refreshEvents() {
    this.run(this.api.getEvents(), (e) => this.events.set(e));
  }

  /** After a meal/drink is logged: meal list, hydration and calendar all change. */
  afterMealLogged() {
    this.refreshMeals();
    this.refreshCapacity();
    this.refreshEvents();
  }

  afterActivityLogged() {
    this.refreshActivities();
    this.refreshEvents();
  }

  /** Subscribes with a shared error toast so every call reports failures the same way. */
  run<T>(obs: Observable<T>, next: (value: T) => void = () => {}, failed: () => void = () => {}) {
    obs.subscribe({
      next,
      error: (err) => {
        this.toast.error(describeError(err));
        failed();
      },
    });
  }
}

export function describeError(err: unknown): string {
  if (err instanceof HttpErrorResponse) {
    if (err.status === 0) return 'Cannot reach the backend. Is `uvicorn api:app` running?';
    const detail = err.error?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) return detail.map((d) => d.msg).join('; ');
    return `Request failed (HTTP ${err.status})`;
  }
  return String(err);
}

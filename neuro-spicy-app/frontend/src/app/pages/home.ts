import { Component, computed, DestroyRef, inject, OnInit, signal } from '@angular/core';
import { ApiService } from '../core/api.service';
import { SessionService } from '../core/session.service';
import { StoreService } from '../core/store.service';
import { ToastService } from '../core/toast.service';
import { Dashboard } from './dashboard';
import { SettingsPage } from './settings';

type Tab = 'dashboard' | 'settings';

/** How often to re-read today's data, so the day rolling over (or another tab's edits) shows up. */
const REFRESH_MS = 30_000;

@Component({
  selector: 'app-home',
  imports: [Dashboard, SettingsPage],
  templateUrl: './home.html',
  styleUrl: './home.scss',
})
export class Home implements OnInit {
  protected store = inject(StoreService);
  protected session = inject(SessionService);
  private toast = inject(ToastService);
  private api = inject(ApiService);
  private destroyRef = inject(DestroyRef);

  protected tab = signal<Tab>('dashboard');

  protected title = computed(() => {
    const user = this.store.settings()?.user_name.trim();
    if (!user) return 'Daily Capacity & Dashboard';
    return user.endsWith('s') ? `${user}' Daily Dashboard` : `${user}'s Daily Dashboard`;
  });

  ngOnInit() {
    this.store.loadAll();
    const timer = setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      this.store.refreshCapacity();
      this.store.refreshMeals();
      this.store.refreshActivities();
      this.store.refreshEvents();
    }, REFRESH_MS);
    this.destroyRef.onDestroy(() => clearInterval(timer));
  }

  logOut() {
    this.store.run(this.session.logOut());
  }

  wakeSleep(event: 'awake' | 'sleep') {
    this.store.run(this.api.wakeSleep(event), (entry) => {
      this.toast.show(`${event === 'awake' ? 'Wake' : 'Sleep'} time logged at ${entry.time_str}!`);
      this.store.afterActivityLogged();
    });
  }
}

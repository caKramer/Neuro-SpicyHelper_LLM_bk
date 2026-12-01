import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import {
  Activity,
  AssistantRequest,
  AssistantResponse,
  CalendarEvent,
  Capacity,
  LayoutItem,
  Meal,
  Medication,
  SafeFood,
  Settings,
  ShoppingItem,
  ColorPair,
  TileId,
} from './models';

@Injectable({ providedIn: 'root' })
export class ApiService {
  private http = inject(HttpClient);
  private base = '/api';

  getSettings() {
    return this.http.get<Settings>(`${this.base}/settings`);
  }
  updateSettings(changes: { user_name?: string; colors?: Partial<Record<TileId, ColorPair>>; layout?: LayoutItem[] }) {
    return this.http.put<Settings>(`${this.base}/settings`, changes);
  }
  resetLayout() {
    return this.http.post<Settings>(`${this.base}/settings/reset-layout`, {});
  }

  getCapacity() {
    return this.http.get<Capacity>(`${this.base}/capacity`);
  }
  updateCapacity(changes: { spoons_count?: number; water_count?: number }) {
    return this.http.put<Capacity>(`${this.base}/capacity`, changes);
  }

  wakeSleep(event: 'awake' | 'sleep') {
    return this.http.post<Activity>(`${this.base}/wake-sleep`, { event });
  }

  getActivities() {
    return this.http.get<Activity[]>(`${this.base}/activities/today`);
  }
  logActivity(a: { name: string; duration: number; intensity: string; sensory: string }) {
    return this.http.post<Activity>(`${this.base}/activities`, a);
  }

  getMeals() {
    return this.http.get<Meal[]>(`${this.base}/meals/today`);
  }
  logMeal(m: { name: string; type: string; calories: number; effort: string }) {
    return this.http.post<Meal>(`${this.base}/meals`, m);
  }
  logWater() {
    return this.http.post<Meal>(`${this.base}/meals/water`, {});
  }
  logSuggestion(name: string) {
    return this.http.post<Meal>(`${this.base}/meals/suggestion`, { name });
  }

  getMedications() {
    return this.http.get<Medication[]>(`${this.base}/medications`);
  }
  addMedication(m: { name: string; dosage: string; time: string }) {
    return this.http.post<Medication[]>(`${this.base}/medications`, m);
  }
  takeMedication(id: number) {
    return this.http.post<Medication[]>(`${this.base}/medications/${id}/taken`, {});
  }
  resetMedication(id: number) {
    return this.http.post<Medication[]>(`${this.base}/medications/${id}/reset`, {});
  }
  deleteMedication(id: number) {
    return this.http.delete<Medication[]>(`${this.base}/medications/${id}`);
  }

  getShopping() {
    return this.http.get<ShoppingItem[]>(`${this.base}/shopping`);
  }
  addShoppingItem(i: { item: string; category: string }) {
    return this.http.post<ShoppingItem>(`${this.base}/shopping`, i);
  }
  setShoppingItemBought(id: number, bought: boolean) {
    return this.http.patch<ShoppingItem>(`${this.base}/shopping/${id}`, { bought });
  }
  deleteShoppingItem(id: number) {
    return this.http.delete<void>(`${this.base}/shopping/${id}`);
  }
  clearBoughtShopping() {
    return this.http.post<ShoppingItem[]>(`${this.base}/shopping/clear-bought`, {});
  }

  getSafeFoods() {
    return this.http.get<SafeFood[]>(`${this.base}/safe-foods`);
  }
  addSafeFood(f: Omit<SafeFood, 'id'>) {
    return this.http.post<SafeFood>(`${this.base}/safe-foods`, f);
  }
  updateSafeFood(f: SafeFood) {
    return this.http.put<SafeFood>(`${this.base}/safe-foods/${encodeURIComponent(f.id)}`, f);
  }
  deleteSafeFood(id: string) {
    return this.http.delete<void>(`${this.base}/safe-foods/${encodeURIComponent(id)}`);
  }

  getEvents() {
    return this.http.get<CalendarEvent[]>(`${this.base}/calendar/events`);
  }
  addEvent(e: { title: string; start: string; end: string; allDay: boolean }) {
    return this.http.post<CalendarEvent>(`${this.base}/calendar/events`, e);
  }
  updateEvent(id: string, changes: Partial<CalendarEvent>) {
    return this.http.put<CalendarEvent>(`${this.base}/calendar/events/${encodeURIComponent(id)}`, changes);
  }
  deleteEvent(id: string) {
    return this.http.delete<void>(`${this.base}/calendar/events/${encodeURIComponent(id)}`);
  }
  cleanStaleEvents() {
    return this.http.post<CalendarEvent[]>(`${this.base}/calendar/clean-stale`, {});
  }

  askAssistant(req: AssistantRequest) {
    return this.http.post<AssistantResponse>(`${this.base}/assistant`, req);
  }
}

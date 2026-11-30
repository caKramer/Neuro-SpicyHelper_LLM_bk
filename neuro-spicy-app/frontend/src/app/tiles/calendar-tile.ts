import { Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { CalendarOptions, DateClickInfo, DateSelectInfo, EventChangeInfo, EventClickInfo, FullCalendarModule } from '@fullcalendar/angular';
import dayGridPlugin from '@fullcalendar/angular/daygrid';
import interactionPlugin from '@fullcalendar/angular/interaction';
import classicTheme from '@fullcalendar/angular/themes/classic';
import timeGridPlugin from '@fullcalendar/angular/timegrid';
import { ApiService } from '../core/api.service';
import { Modal } from '../core/modal';
import { toLocalDate, toLocalIso } from '../core/models';
import { StoreService } from '../core/store.service';
import { ToastService } from '../core/toast.service';

interface EventDraft {
  id: string | null; // null = new event
  title: string;
  date: string; // YYYY-MM-DD
  startTime: string; // HH:MM
  endTime: string;
  allDay: boolean;
}

const hhmm = (d: Date) => toLocalIso(d).slice(11, 16);

@Component({
  selector: 'app-calendar-tile',
  imports: [FullCalendarModule, FormsModule, Modal],
  template: `
    <div class="tile-head">
      <h3>📅 Schedule & Calendar</h3>
      <div class="actions">
        <button type="button" class="btn secondary" (click)="cleanStale()">🧹 Clean Stale Syncs</button>
        <button type="button" class="btn secondary" (click)="syncToday()">🔄 Sync Today's Logs</button>
      </div>
    </div>
    <div class="calendar-wrap">
      <full-calendar [options]="options" [events]="events()" />
    </div>

    <app-modal [heading]="draft()?.id ? '✏ Edit or Delete Event' : '➕ Add Schedule Event'"
               [open]="!!draft()" (closed)="draft.set(null)">
      @if (draft(); as d) {
        <form class="tile-form" (ngSubmit)="save(d)">
          <label class="span-2">
            Event name
            <input name="title" [(ngModel)]="d.title" placeholder="e.g. Take Morning Vitamin, Doctor Visit" required />
          </label>
          <label>
            Date
            <input name="date" type="date" [(ngModel)]="d.date" required />
          </label>
          <label class="checkbox">
            <input name="allDay" type="checkbox" [(ngModel)]="d.allDay" /> All day event
          </label>
          @if (!d.allDay) {
            <label>
              Start time
              <input name="start" type="time" [(ngModel)]="d.startTime" required />
            </label>
            <label>
              End time
              <input name="end" type="time" [(ngModel)]="d.endTime" required />
            </label>
          }
          <button type="submit" class="btn primary" [disabled]="!d.title.trim()">
            {{ d.id ? 'Update Event' : 'Save Event' }}
          </button>
          @if (d.id) {
            <button type="button" class="btn danger" (click)="remove(d.id)">🗑️ Delete Event</button>
          }
        </form>
      }
    </app-modal>
  `,
  styles: `
    .calendar-wrap {
      flex: 1;
      min-height: 0;
      background: #fff;
      color: #1e293b;
      border-radius: 10px;
      padding: 8px;
    }
    .checkbox {
      flex-direction: row !important;
      align-items: center;
      gap: 8px;
      align-self: end;
    }
  `,
})
export class CalendarTile {
  private api = inject(ApiService);
  private store = inject(StoreService);
  private toast = inject(ToastService);

  protected draft = signal<EventDraft | null>(null);

  protected events = computed(() => this.store.events().map((e) => ({ ...e })));

  protected readonly options: CalendarOptions = {
    plugins: [classicTheme, dayGridPlugin, timeGridPlugin, interactionPlugin],
    initialView: 'timeGridDay',
    headerToolbar: { start: 'prev,next today', center: 'title', end: 'timeGridDay,timeGridWeek,dayGridMonth' },
    height: '100%',
    editable: true,
    selectable: true,
    allDaySlot: true,
    nowIndicator: true,
    slotDuration: '00:30:00',
    slotMinTime: '06:00:00',
    slotMaxTime: '23:00:00',
    scrollTime: '07:00:00',
    eventTimeFormat: { hour: 'numeric', minute: '2-digit', meridiem: 'short' },
    select: (info: DateSelectInfo) => this.openNew(info.start, info.end, info.allDay),
    dateClick: (info: DateClickInfo) => this.openNew(info.date, null, info.allDay),
    eventClick: (info: EventClickInfo) => this.openExisting(info),
    eventDrop: (info: EventChangeInfo) => this.persistMove(info),
    eventResize: (info: EventChangeInfo) => this.persistMove(info),
  };

  private openNew(start: Date, end: Date | null, allDay: boolean) {
    let endDate = end && end > start ? end : new Date(start.getTime() + 60 * 60 * 1000);
    // Keep the event on the clicked day (late-evening clicks would otherwise wrap past midnight).
    const endTime = toLocalDate(endDate) !== toLocalDate(start) ? '23:59' : hhmm(endDate);
    this.draft.set({ id: null, title: '', date: toLocalDate(start), startTime: hhmm(start), endTime, allDay });
  }

  private openExisting(info: EventClickInfo) {
    const ev = info.event;
    const start = ev.start ?? new Date();
    const end = ev.end ?? new Date(start.getTime() + 30 * 60 * 1000);
    this.draft.set({
      id: ev.id,
      title: ev.title,
      date: toLocalDate(start),
      startTime: hhmm(start),
      endTime: hhmm(end),
      allDay: ev.allDay,
    });
  }

  protected save(d: EventDraft) {
    const title = d.title.trim();
    if (!title || !d.date) return;
    const start = d.allDay ? d.date : `${d.date}T${d.startTime}:00`;
    const end = d.allDay ? d.date : `${d.date}T${d.endTime}:00`;
    if (!d.allDay && end <= start) {
      this.toast.error('End time must be after the start time.');
      return;
    }
    const req = d.id
      ? this.api.updateEvent(d.id, { title, start, end, allDay: d.allDay })
      : this.api.addEvent({ title, start, end, allDay: d.allDay });
    this.store.run(req, () => {
      this.draft.set(null);
      this.store.refreshEvents();
    });
  }

  protected remove(id: string) {
    this.store.run(this.api.deleteEvent(id), () => {
      this.draft.set(null);
      this.store.refreshEvents();
    });
  }

  private persistMove(info: EventChangeInfo) {
    const ev = info.event;
    if (!ev.start) return;
    const fmt = (d: Date) => (ev.allDay ? toLocalDate(d) : toLocalIso(d));
    const end = ev.end ?? ev.start;
    this.api.updateEvent(ev.id, { start: fmt(ev.start), end: fmt(end), allDay: ev.allDay }).subscribe({
      next: () => this.store.refreshEvents(),
      error: () => {
        info.revert();
        this.toast.error('Could not move that event.');
      },
    });
  }

  protected syncToday() {
    this.store.refreshEvents(); // GET runs the backend sync first
    this.toast.show("Synced today's logs to your schedule!");
  }

  protected cleanStale() {
    this.store.run(this.api.cleanStaleEvents(), (events) => {
      this.store.events.set(events);
      this.toast.show('Cleaned and re-indexed calendar events!');
    });
  }
}

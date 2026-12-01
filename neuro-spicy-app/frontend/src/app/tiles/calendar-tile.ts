import { Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { CalendarOptions, DateClickInfo, DateSelectInfo, EventChangeInfo, EventClickInfo, FullCalendarModule } from '@fullcalendar/angular';
import dayGridPlugin from '@fullcalendar/angular/daygrid';
import interactionPlugin from '@fullcalendar/angular/interaction';
import classicTheme from '@fullcalendar/angular/themes/classic';
import timeGridPlugin from '@fullcalendar/angular/timegrid';
import { ApiService } from '../core/api.service';
import { Modal } from '../core/modal';
import { draftOf, draftTimes, EventDraft, movedTimes, newDraft } from '../core/event-draft';
import { StoreService } from '../core/store.service';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-calendar-tile',
  imports: [FullCalendarModule, FormsModule, Modal],
  template: `
    <div class="tile-head">
      <h3>📅 Schedule & Calendar</h3>
      <div class="actions">
        <button type="button" class="btn secondary" (click)="cleanStale()">🧹 Clean Stale Syncs</button>
        <button type="button" class="btn secondary" (click)="refresh()">🔄 Refresh</button>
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
            <input name="title" [(ngModel)]="d.title" maxlength="200" placeholder="e.g. Take Morning Vitamin, Doctor Visit" required />
          </label>
          <label>
            Start date
            <input name="date" type="date" [(ngModel)]="d.date" (ngModelChange)="startMoved(d)" required />
          </label>
          <label>
            End date
            <input name="endDate" type="date" [min]="d.date" [(ngModel)]="d.endDate" required />
          </label>
          <label class="checkbox span-2">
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
    slotMinTime: '00:00:00',
    slotMaxTime: '24:00:00',
    scrollTime: '07:00:00',
    eventTimeFormat: { hour: 'numeric', minute: '2-digit', meridiem: 'short' },
    select: (info: DateSelectInfo) => this.openNew(info.start, info.end, info.allDay),
    dateClick: (info: DateClickInfo) => this.openNew(info.date, null, info.allDay),
    eventClick: (info: EventClickInfo) => this.openExisting(info),
    eventDrop: (info: EventChangeInfo) => this.persistMove(info),
    eventResize: (info: EventChangeInfo) => this.persistMove(info),
  };

  private openNew(start: Date, end: Date | null, allDay: boolean) {
    this.draft.set(newDraft(start, end, allDay));
  }

  private openExisting({ event: ev }: EventClickInfo) {
    this.draft.set(draftOf({ id: ev.id, title: ev.title, start: ev.start ?? new Date(), end: ev.end, allDay: ev.allDay }));
  }

  protected save(d: EventDraft) {
    const title = d.title.trim();
    if (!title) return;
    const times = draftTimes(d);
    if (!times) {
      this.toast.error('The event must end after it starts.');
      return;
    }
    const changes = { title, ...times, allDay: d.allDay };
    const req = d.id ? this.api.updateEvent(d.id, changes) : this.api.addEvent(changes);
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
    const times = movedTimes({ start: ev.start, end: ev.end, allDay: ev.allDay });
    this.api.updateEvent(ev.id, { ...times, allDay: ev.allDay }).subscribe({
      next: () => this.store.refreshEvents(),
      error: () => {
        info.revert();
        this.toast.error('Could not move that event.');
      },
    });
  }

  /** Moving the start past the end takes the end along. */
  protected startMoved(d: EventDraft) {
    if (d.endDate < d.date) d.endDate = d.date;
  }

  protected refresh() {
    this.store.refreshEvents();
  }

  protected cleanStale() {
    if (!confirm('Remove calendar events whose meal, activity or dose no longer exists?')) return;
    this.store.run(this.api.cleanStaleEvents(), (events) => {
      this.store.events.set(events);
      this.toast.show('Removed events without a log.');
    });
  }
}

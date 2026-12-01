import { toLocalDate, toLocalIso } from './models';

export interface EventDraft {
  id: string | null; // null = new event
  title: string;
  date: string; // YYYY-MM-DD
  endDate: string;
  startTime: string; // HH:MM
  endTime: string;
  allDay: boolean;
}

const hhmm = (d: Date) => toLocalIso(d).slice(11, 16);
const addDays = (d: Date, days: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + days);
const addMinutes = (d: Date, minutes: number) => new Date(d.getTime() + minutes * 60 * 1000);
const parseDate = (s: string) => new Date(`${s}T00:00:00`);

/** All-day events are stored, and given by the calendar, with the day after as their end. */
function draft(id: string | null, title: string, start: Date, end: Date, allDay: boolean): EventDraft {
  return {
    id,
    title,
    date: toLocalDate(start),
    endDate: toLocalDate(allDay ? addDays(end, -1) : end),
    startTime: allDay ? '09:00' : hhmm(start),
    endTime: allDay ? '10:00' : hhmm(end),
    allDay,
  };
}

export function newDraft(start: Date, end: Date | null, allDay: boolean): EventDraft {
  const fallback = allDay ? addDays(start, 1) : addMinutes(start, 60);
  return draft(null, '', start, end && end > start ? end : fallback, allDay);
}

export function draftOf(ev: { id: string; title: string; start: Date; end: Date | null; allDay: boolean }): EventDraft {
  const fallback = ev.allDay ? addDays(ev.start, 1) : addMinutes(ev.start, 30);
  return draft(ev.id, ev.title, ev.start, ev.end ?? fallback, ev.allDay);
}

/** The times to save, or null if the event would not end after it starts. */
export function draftTimes(d: EventDraft): { start: string; end: string } | null {
  if (!d.date || !d.endDate) return null;
  const start = d.allDay ? d.date : `${d.date}T${d.startTime}:00`;
  const end = d.allDay ? toLocalDate(addDays(parseDate(d.endDate), 1)) : `${d.endDate}T${d.endTime}:00`;
  return end > start ? { start, end } : null;
}

/** The times to save after an event is dragged or resized. */
export function movedTimes(ev: { start: Date; end: Date | null; allDay: boolean }): { start: string; end: string } {
  const fmt = (d: Date) => (ev.allDay ? toLocalDate(d) : toLocalIso(d));
  return { start: fmt(ev.start), end: fmt(ev.end ?? (ev.allDay ? addDays(ev.start, 1) : addMinutes(ev.start, 60))) };
}

import { draftOf, draftTimes, movedTimes, newDraft } from './event-draft';

const at = (day: number, h = 0, m = 0) => new Date(2026, 10, day, h, m);
const saved = (id: string, start: Date, end: Date | null, allDay = false) => draftOf({ id, title: 'x', start, end, allDay });

describe('event drafts', () => {
  it('keeps an event that crosses midnight', () => {
    expect(draftTimes(saved('1', at(10, 23, 50), at(11, 0, 20)))).toEqual({
      start: '2026-11-10T23:50:00',
      end: '2026-11-11T00:20:00',
    });
  });

  it('keeps every day of an all-day event, whose stored end is the day after', () => {
    const d = saved('1', at(10), at(13), true);
    expect([d.date, d.endDate]).toEqual(['2026-11-10', '2026-11-12']);
    expect(draftTimes(d)).toEqual({ start: '2026-11-10', end: '2026-11-13' });
  });

  it('treats an all-day event without an end as one day', () => {
    expect(draftTimes(saved('1', at(10), null, true))).toEqual({ start: '2026-11-10', end: '2026-11-11' });
  });

  it('covers every selected day, across a month and a clock change', () => {
    const d = newDraft(new Date(2026, 9, 31), new Date(2026, 10, 3), true);
    expect([d.date, d.endDate]).toEqual(['2026-10-31', '2026-11-02']);
    expect(draftTimes(d)).toEqual({ start: '2026-10-31', end: '2026-11-03' });
  });

  it('gives a late click an hour, past midnight', () => {
    expect(draftTimes(newDraft(at(10, 23, 30), null, false))).toEqual({
      start: '2026-11-10T23:30:00',
      end: '2026-11-11T00:30:00',
    });
  });

  it('offers daytime hours if an all-day event is changed to a timed one', () => {
    expect(draftTimes({ ...newDraft(at(10), at(11), true), allDay: false })).toEqual({
      start: '2026-11-10T09:00:00',
      end: '2026-11-10T10:00:00',
    });
  });

  it('refuses an end that is not after the start', () => {
    const d = newDraft(at(10, 9), at(10, 10), false);
    expect(draftTimes({ ...d, endTime: '09:00' })).toBeNull();
    expect(draftTimes({ ...d, allDay: true, endDate: '2026-11-09' })).toBeNull();
    expect(draftTimes({ ...d, endDate: '' })).toBeNull();
  });

  it('gives an event a length when dragging between all-day and timed leaves it without an end', () => {
    expect(movedTimes({ start: at(10), end: null, allDay: true })).toEqual({ start: '2026-11-10', end: '2026-11-11' });
    expect(movedTimes({ start: at(10, 9), end: null, allDay: false })).toEqual({
      start: '2026-11-10T09:00:00',
      end: '2026-11-10T10:00:00',
    });
  });
});

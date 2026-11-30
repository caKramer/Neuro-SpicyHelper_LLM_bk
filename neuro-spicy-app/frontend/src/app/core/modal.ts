import { Component, ElementRef, effect, input, output, viewChild } from '@angular/core';

/** Thin wrapper around the native <dialog> element: focus trapping, Esc and backdrop for free. */
@Component({
  selector: 'app-modal',
  template: `
    <dialog #dlg [class.wide]="wide()" (close)="closed.emit()" (click)="onBackdrop($event)">
      <header>
        <h2>{{ heading() }}</h2>
        <button type="button" class="icon-btn" aria-label="Close" (click)="dlg.close()">✕</button>
      </header>
      <div class="body"><ng-content /></div>
    </dialog>
  `,
  styles: `
    dialog {
      border: none;
      border-radius: 14px;
      padding: 0;
      width: min(560px, calc(100vw - 32px));
      max-height: calc(100vh - 48px);
      box-shadow: 0 24px 60px rgb(15 23 42 / 0.3);
      color: var(--ink);
      background: var(--surface);
    }
    dialog.wide {
      width: min(1100px, calc(100vw - 32px));
    }
    dialog::backdrop {
      background: rgb(15 23 42 / 0.45);
    }
    header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 14px 18px;
      border-bottom: 1px solid var(--line);
      position: sticky;
      top: 0;
      background: var(--surface);
      z-index: 1;
    }
    h2 {
      margin: 0;
      font-size: 1.1rem;
    }
    .body {
      padding: 16px 18px 20px;
    }
  `,
})
export class Modal {
  readonly heading = input.required<string>();
  readonly open = input(false);
  readonly wide = input(false);
  readonly closed = output<void>();

  private dlg = viewChild.required<ElementRef<HTMLDialogElement>>('dlg');

  constructor() {
    effect(() => {
      const el = this.dlg().nativeElement;
      if (this.open() && !el.open) el.showModal();
      if (!this.open() && el.open) el.close();
    });
  }

  onBackdrop(event: MouseEvent) {
    if (event.target === this.dlg().nativeElement) this.dlg().nativeElement.close();
  }
}

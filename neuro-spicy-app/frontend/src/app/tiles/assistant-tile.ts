import { Component, computed, DestroyRef, effect, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Subscription } from 'rxjs';
import { ApiService } from '../core/api.service';
import { AssistantMode, AssistantResponse, EnergyLevel, EFFORT_LEVELS } from '../core/models';
import { describeError, StoreService } from '../core/store.service';
import { ToastService } from '../core/toast.service';

const MODES: { id: AssistantMode; label: string }[] = [
  { id: 'food', label: 'Food Options' },
  { id: 'task', label: 'Task Breakdown' },
  { id: 'overwhelm', label: 'Chat Help with Overwhelm' },
  { id: 'custom', label: 'Custom Prompt Input' },
];

@Component({
  selector: 'app-assistant-tile',
  imports: [FormsModule],
  template: `
    <div class="tile-head">
      <h3>🍱 Decision Assistant</h3>
    </div>
    <p class="hint">Need help deciding what to eat, breaking down a task, or de-escalating overload?</p>

    <div class="pills" role="tablist">
      @for (m of modes; track m.id) {
        <button type="button" role="tab" class="pill" [class.active]="mode() === m.id"
                [attr.aria-selected]="mode() === m.id" (click)="setMode(m.id)">
          {{ m.label }}
        </button>
      }
    </div>

    <form class="tile-form" (ngSubmit)="generate()">
      @switch (mode()) {
        @case ('food') {
          <label>
            Energy level (auto-set from {{ spoons() }} spoons)
            <select name="energy" [(ngModel)]="energy">
              @for (e of energyLevels; track e) {
                <option>{{ e }}</option>
              }
            </select>
          </label>
          <label>
            Texture preference
            <select name="texture" [(ngModel)]="texture">
              @for (t of textures; track t) {
                <option>{{ t }}</option>
              }
            </select>
          </label>
        }
        @case ('task') {
          <label class="span-2">
            What task feels overwhelming right now?
            <input name="task" maxlength="8000" [(ngModel)]="task"
                   placeholder="e.g. Cleaning the kitchen sink, sending a work email, folding laundry" />
            <small>The assistant will split it into ≤3 tiny steps.</small>
          </label>
        }
        @case ('overwhelm') {
          <label class="span-2">
            What is overwhelming you right now?
            <textarea name="overwhelm" rows="3" maxlength="8000" [(ngModel)]="overwhelm"></textarea>
            <small>Use this when overstimulated or in a brain freeze.</small>
          </label>
        }
        @case ('custom') {
          <label class="span-2">
            System prompt
            <textarea name="system" rows="2" maxlength="8000" [(ngModel)]="customSystem"></textarea>
          </label>
          <label class="span-2">
            User input
            <textarea name="user" rows="2" maxlength="8000" [(ngModel)]="customUser"></textarea>
          </label>
          <label class="span-2">
            Temperature: {{ temperature }}
            <input name="temperature" type="range" min="0" max="1" step="0.05" [(ngModel)]="temperature" />
          </label>
        }
      }
      <button type="submit" class="btn primary span-2" [disabled]="loading()">
        {{ loading() ? 'Generating with local Llama 3.2…' : '✨ ' + buttonLabel() }}
      </button>
    </form>

    @if (error()) {
      <p class="alert error">{{ error() }}</p>
    }
    @if (result(); as r) {
      <div class="alert success">
        <strong>Assistant response</strong>
        <p class="response">{{ r.response }}</p>
      </div>
      @if (r.suggestions.length) {
        <p class="count">Quick actions</p>
        <div class="quick-actions">
          @for (s of r.suggestions; track $index) {
            <button type="button" class="btn secondary" (click)="logSuggestion(s)">🍱 Log {{ s }}</button>
          }
        </div>
      }
    }
  `,
  styles: `
    .response {
      white-space: pre-wrap;
      margin: 6px 0 0;
    }
    .quick-actions {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }
  `,
})
export class AssistantTile {
  private api = inject(ApiService);
  private store = inject(StoreService);
  private toast = inject(ToastService);

  protected modes = MODES;
  protected energyLevels = EFFORT_LEVELS;
  protected textures = ['Soft', 'Crunchy', 'Smooth', 'Chewy', 'Any', 'Gloopy', 'Liquid'];

  protected mode = signal<AssistantMode>('food');
  protected loading = signal(false);
  protected result = signal<AssistantResponse | null>(null);
  protected error = signal('');

  protected spoons = computed(() => this.store.capacity()?.spoons_count ?? 12);
  protected energy: EnergyLevel = 'High';
  protected texture = 'Soft';
  protected task = '';
  protected overwhelm = 'Everything is too loud and I have too many things on my to-do list.';
  protected customSystem = 'You are an empathetic, low-demand assistant. Help the user gently.';
  protected customUser = 'I need help deciding what to do next.';
  protected temperature = 0.2;

  protected buttonLabel = computed(
    () =>
      ({
        food: 'Generate Food Options',
        task: 'Break Down Task',
        overwhelm: 'Get Support & De-stress',
        custom: 'Generate Custom Response',
      })[this.mode()],
  );

  // Only changes when the spoons-derived level changes, so a manual pick survives unrelated refreshes.
  private spoonsEnergy = computed(() => this.store.capacity()?.energy);

  private request?: Subscription;

  constructor() {
    inject(DestroyRef).onDestroy(() => this.request?.unsubscribe());

    // Keep the energy picker in step with the spoons slider, as the Streamlit app did.
    effect(() => {
      const energy = this.spoonsEnergy();
      if (energy) this.energy = energy;
    });
  }

  setMode(mode: AssistantMode) {
    if (mode === this.mode()) return;
    this.request?.unsubscribe();
    this.loading.set(false);
    this.mode.set(mode);
    this.result.set(null);
    this.error.set('');
  }

  generate() {
    this.request?.unsubscribe();
    this.loading.set(true);
    this.error.set('');
    this.result.set(null);
    this.request = this.api
      .askAssistant({
        mode: this.mode(),
        energy: this.energy,
        texture: this.texture,
        task: this.task,
        text: this.overwhelm,
        system: this.customSystem,
        user: this.customUser,
        temperature: Number(this.temperature),
      })
      .subscribe({
        next: (r) => {
          this.result.set(r);
          this.loading.set(false);
        },
        error: (err) => {
          this.error.set(describeError(err));
          this.loading.set(false);
        },
      });
  }

  logSuggestion(name: string) {
    this.store.run(this.api.logSuggestion(name), () => {
      this.toast.show(`Logged ${name} to today's meals!`);
      this.store.afterMealLogged();
    });
  }
}

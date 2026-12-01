import { Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { SessionService } from '../core/session.service';
import { describeError } from '../core/store.service';

type Mode = 'login' | 'signup';

const MIN_PASSWORD = 8;

@Component({
  selector: 'app-auth',
  imports: [FormsModule],
  template: `
    <section class="panel">
      <div class="brand"><span aria-hidden="true">🧠</span> Neuro-Spicy Support Assistant</div>
      <h1>{{ signup() ? 'Create your account' : 'Welcome back' }}</h1>

      @if (signup() && session.firstAccount()) {
        <p class="note">This is the first account, so it will include everything already saved in the app.</p>
      }

      <form (ngSubmit)="submit()">
        <label>
          Username
          <input name="username" [(ngModel)]="username" autocomplete="username" autocapitalize="none"
                 spellcheck="false" maxlength="32" required />
          @if (signup()) {
            <small>3 to 32 letters, numbers, dots, dashes or underscores</small>
          }
        </label>
        @if (signup()) {
          <label>
            What should we call you? (optional)
            <input name="display_name" [(ngModel)]="displayName" autocomplete="nickname" maxlength="60" />
          </label>
        }
        <label>
          Password
          <input name="password" [type]="showPassword() ? 'text' : 'password'" [(ngModel)]="password"
                 [autocomplete]="signup() ? 'new-password' : 'current-password'" maxlength="128" required />
          @if (signup()) {
            <small>At least 8 characters. It can't be reset by email, so save it somewhere safe.</small>
          }
        </label>
        @if (signup()) {
          <label>
            Password again
            <input name="confirm" [type]="showPassword() ? 'text' : 'password'" [(ngModel)]="confirm"
                   autocomplete="new-password" maxlength="128" required />
          </label>
        }
        @if (signup() && session.setupCodeRequired()) {
          <label>
            Setup code
            <input name="setup_code" [(ngModel)]="setupCode" autocomplete="off" maxlength="200" required />
            <small>Set by whoever runs the app. Only the first account needs it.</small>
          </label>
        }
        <label class="check">
          <input name="show" type="checkbox" [ngModel]="showPassword()" (ngModelChange)="showPassword.set($event)" />
          Show password
        </label>

        @if (error()) {
          <p class="alert error" role="alert">{{ error() }}</p>
        }
        <button type="submit" class="btn primary" [disabled]="busy()">{{ buttonLabel() }}</button>
      </form>

      @if (session.signupAllowed()) {
        <p class="switch">
          {{ signup() ? 'Already have an account?' : 'New here?' }}
          <button type="button" class="link" [disabled]="busy()" (click)="toggle()">
            {{ signup() ? 'Log in' : 'Create an account' }}
          </button>
        </p>
      }
    </section>
  `,
  styles: `
    :host {
      display: grid;
      place-items: center;
      min-height: 100dvh;
      padding: 24px 16px;
    }
    .panel {
      width: 100%;
      max-width: 420px;
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 28px;
    }
    .brand {
      font-weight: 700;
      color: var(--muted);
    }
    h1 {
      margin: 10px 0 16px;
      font-size: 1.6rem;
    }
    .note {
      background: #f3e8ff;
      color: #511ca5;
      border-radius: 10px;
      padding: 10px 12px;
      margin: 0 0 16px;
    }
    form {
      display: grid;
      gap: 14px;
    }
    label {
      display: grid;
      gap: 4px;
      font-weight: 600;
    }
    small {
      font-weight: 400;
      color: var(--muted);
    }
    .check {
      display: flex;
      align-items: center;
      gap: 8px;
      font-weight: 400;
    }
    .alert {
      margin: 0;
    }
    .switch {
      margin: 18px 0 0;
    }
    .link {
      font: inherit;
      font-weight: 600;
      color: var(--accent);
      background: none;
      border: none;
      padding: 4px;
      text-decoration: underline;
      cursor: pointer;
    }
  `,
})
export class AuthPage {
  protected session = inject(SessionService);

  protected mode = signal<Mode>(this.session.firstAccount() && this.session.signupAllowed() ? 'signup' : 'login');
  protected signup = computed(() => this.mode() === 'signup');
  protected busy = signal(false);
  protected error = signal('');
  protected showPassword = signal(false);
  protected buttonLabel = computed(() => {
    if (this.busy()) return 'One moment…';
    return this.signup() ? 'Create account' : 'Log in';
  });

  protected username = '';
  protected displayName = '';
  protected password = '';
  protected confirm = '';
  protected setupCode = '';

  toggle() {
    this.mode.set(this.signup() ? 'login' : 'signup');
    this.error.set('');
    this.confirm = '';
  }

  submit() {
    if (this.busy()) return;
    const problem = this.problem();
    this.error.set(problem);
    if (problem) return;
    this.busy.set(true);
    const username = this.username.trim();
    const request = this.signup()
      ? this.session.signUp(username, this.password, this.displayName.trim(), this.setupCode.trim())
      : this.session.logIn(username, this.password);
    request.subscribe({
      error: (err) => {
        this.error.set(describeError(err));
        this.busy.set(false);
      },
    });
  }

  private problem(): string {
    if (!this.username.trim() || !this.password) return 'Please enter your username and password.';
    if (!this.signup()) return '';
    if (this.password.length < MIN_PASSWORD) return `Password must be at least ${MIN_PASSWORD} characters.`;
    if (this.password !== this.confirm) return "The passwords don't match.";
    return '';
  }
}

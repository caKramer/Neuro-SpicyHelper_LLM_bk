import { HttpClient, HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { DOCUMENT, inject, Injectable, signal } from '@angular/core';
import { catchError, EMPTY, tap, throwError } from 'rxjs';
import { User } from './models';

interface AuthResponse {
  user: User | null;
  first_account?: boolean;
  signup_allowed?: boolean;
  setup_code_required?: boolean;
}

/** Who is logged in. The session itself is an HttpOnly cookie that scripts can't read. */
@Injectable({ providedIn: 'root' })
export class SessionService {
  private http = inject(HttpClient);
  private document = inject(DOCUMENT);

  /** undefined = not known yet, null = logged out */
  readonly user = signal<User | null | undefined>(undefined);
  /** No accounts exist yet, so the next signup takes over the data already saved. */
  readonly firstAccount = signal(false);
  readonly signupAllowed = signal(true);
  /** The first account can only be created with the code chosen by whoever runs the app. */
  readonly setupCodeRequired = signal(false);
  private restarting = false;

  check() {
    return this.http.get<AuthResponse>('/api/auth/me').pipe(
      tap((r) => {
        this.firstAccount.set(!!r.first_account);
        this.signupAllowed.set(r.signup_allowed ?? true);
        this.setupCodeRequired.set(!!r.setup_code_required);
        this.user.set(r.user);
      }),
    );
  }

  logIn(username: string, password: string) {
    return this.http
      .post<AuthResponse>('/api/auth/login', { username, password })
      .pipe(tap((r) => this.user.set(r.user)));
  }

  signUp(username: string, password: string, display_name: string, setup_code?: string) {
    return this.http
      .post<AuthResponse>('/api/auth/signup', { username, password, display_name, ...(setup_code ? { setup_code } : {}) })
      .pipe(tap((r) => this.user.set(r.user)));
  }

  logOut() {
    return this.http.post<void>('/api/auth/logout', {}).pipe(tap(() => this.restart()));
  }

  /** Reloads the page, so nothing from this account stays in memory for the next one. */
  restart() {
    if (this.restarting) return;
    this.restarting = true;
    this.document.defaultView?.location.reload();
  }
}

/**
 * Says which account each request is for; the server refuses it if this browser has since logged in
 * to a different one. A refused request means starting over at whatever the current login is.
 */
export const sessionInterceptor: HttpInterceptorFn = (req, next) => {
  if (!req.url.startsWith('/api/') || req.url.startsWith('/api/auth/')) return next(req);
  const session = inject(SessionService);
  const user = session.user();
  return next(user ? req.clone({ setHeaders: { 'X-Account': String(user.id) } }) : req).pipe(
    catchError((err) => {
      if (err instanceof HttpErrorResponse && err.status === 401) {
        session.restart();
        return EMPTY;
      }
      return throwError(() => err);
    }),
  );
};

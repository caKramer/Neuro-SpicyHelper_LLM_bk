import { Component, inject, OnInit, signal } from '@angular/core';
import { SessionService } from './core/session.service';
import { describeError } from './core/store.service';
import { ToastService } from './core/toast.service';
import { AuthPage } from './pages/auth';
import { Home } from './pages/home';

/** Shows the login screen or the app, depending on whether someone is logged in. */
@Component({
  selector: 'app-root',
  imports: [AuthPage, Home],
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App implements OnInit {
  protected session = inject(SessionService);
  protected toast = inject(ToastService);
  protected error = signal('');

  ngOnInit() {
    this.checkSession();
  }

  checkSession() {
    this.error.set('');
    this.session.check().subscribe({ error: (err) => this.error.set(describeError(err)) });
  }
}

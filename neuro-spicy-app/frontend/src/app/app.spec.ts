import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { App } from './app';
import { sessionInterceptor, SessionService } from './core/session.service';

describe('App', () => {
  let http: HttpTestingController;
  let fixture: ComponentFixture<App>;
  let page: HTMLElement;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [provideHttpClient(withInterceptors([sessionInterceptor])), provideHttpClientTesting()],
    }).compileComponents();
    http = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(App);
    page = fixture.nativeElement;
    fixture.detectChanges();
  });

  async function settle() {
    fixture.detectChanges();
    await fixture.whenStable();
    fixture.detectChanges();
  }

  async function start(user: { id: number; username: string } | null, first_account = false, extra = {}) {
    http
      .expectOne('/api/auth/me')
      .flush({ user, first_account, signup_allowed: true, setup_code_required: false, ...extra });
    await settle();
  }

  async function type(name: string, value: string) {
    const input = page.querySelector<HTMLInputElement>(`input[name=${name}]`)!;
    input.value = value;
    input.dispatchEvent(new Event('input'));
    await settle();
  }

  async function submit() {
    page.querySelector('form')!.dispatchEvent(new Event('submit'));
    await settle();
  }

  it('uses the saved name in the dashboard title', async () => {
    await start({ id: 1, username: 'sam' });
    const req = http.expectOne('/api/settings');
    expect(req.request.headers.get('X-Account')).toBe('1');
    req.flush({ user_name: 'Sam', colors: {}, layout: [] });
    await settle();
    expect(page.querySelector('h1')?.textContent).toContain("Sam's Daily Dashboard");
  });

  it('falls back to a generic title without a name', async () => {
    await start({ id: 1, username: 'sam' });
    http.expectOne('/api/settings').flush({ user_name: '', colors: {}, layout: [] });
    await settle();
    expect(page.querySelector('h1')?.textContent).toContain('Daily Capacity & Dashboard');
  });

  it('requests no data until someone logs in', async () => {
    await start(null);
    expect(page.querySelector('h1')?.textContent).toContain('Welcome back');
    http.expectNone('/api/settings');

    await type('username', 'sam');
    await type('password', 'correct horse');
    await submit();
    const req = http.expectOne('/api/auth/login');
    expect(req.request.body).toEqual({ username: 'sam', password: 'correct horse' });
    req.flush({ user: { id: 2, username: 'sam' } });
    await settle();
    expect(http.expectOne('/api/settings').request.headers.get('X-Account')).toBe('2');
  });

  it('shows why a login failed and allows another try', async () => {
    await start(null);
    await type('username', 'sam');
    await type('password', 'nope');
    await submit();
    http
      .expectOne('/api/auth/login')
      .flush({ detail: 'Wrong username or password.' }, { status: 401, statusText: 'Unauthorized' });
    await settle();
    expect(page.querySelector('[role=alert]')?.textContent).toContain('Wrong username or password.');
    expect(page.querySelector<HTMLButtonElement>('button[type=submit]')?.disabled).toBe(false);
  });

  it('opens on signup for the first account and checks the passwords match', async () => {
    await start(null, true);
    expect(page.textContent).toContain('everything already saved');
    await type('username', 'sam');
    await type('display_name', 'Sam');
    await type('password', 'correct horse');
    await type('confirm', 'different');
    await submit();
    http.expectNone('/api/auth/signup');
    expect(page.querySelector('[role=alert]')?.textContent).toContain("don't match");

    await type('confirm', 'correct horse');
    await submit();
    expect(http.expectOne('/api/auth/signup').request.body).toEqual({
      username: 'sam',
      password: 'correct horse',
      display_name: 'Sam',
    });
  });

  it('starts over when the session has ended, without an error toast', async () => {
    const restart = vi.spyOn(TestBed.inject(SessionService), 'restart').mockImplementation(() => {});
    await start({ id: 1, username: 'sam' });
    http.expectOne('/api/settings').flush({ detail: 'x' }, { status: 401, statusText: 'Unauthorized' });
    await settle();
    expect(restart).toHaveBeenCalled();
    expect(page.querySelector('.toast')).toBeNull();
  });

  it('asks for the setup code when the first account needs one', async () => {
    await start(null, true, { setup_code_required: true });
    await type('username', 'sam');
    await type('password', 'correct horse');
    await type('confirm', 'correct horse');
    await type('setup_code', 'let-me-in');
    await submit();
    expect(http.expectOne('/api/auth/signup').request.body.setup_code).toBe('let-me-in');
  });

  it('offers only logging in when signing up is turned off', async () => {
    await start(null, true, { signup_allowed: false });
    expect(page.querySelector('h1')?.textContent).toContain('Welcome back');
    expect(page.textContent).not.toContain('Create an account');
  });

  it('offers another try when the settings cannot be loaded', async () => {
    await start({ id: 1, username: 'sam' });
    http.expectOne('/api/settings').flush(null, { status: 500, statusText: 'x' });
    await settle();
    const retry = [...page.querySelectorAll('button')].find((b) => b.textContent!.includes('Try again'))!;
    expect(retry).toBeTruthy();
    retry.click();
    http.expectOne('/api/settings').flush({ user_name: 'Sam', colors: {}, layout: [] });
    await settle();
    expect(page.querySelector('h1')?.textContent).toContain("Sam's Daily Dashboard");
  });
});

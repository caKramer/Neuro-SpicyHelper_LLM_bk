import { bootstrapApplication } from '@angular/platform-browser';
import { appConfig } from './app/app.config';
import { App } from './app/app';

// Resizing grid tiles that contain the calendar triggers this benign browser notice;
// keep it from being reported as an application error.
window.addEventListener('error', (e) => {
  if (e.message?.includes('ResizeObserver loop')) e.stopImmediatePropagation();
});

bootstrapApplication(App, appConfig).catch((err) => console.error(err));

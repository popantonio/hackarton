import { Component } from '@angular/core';

/** Shown for links without a campaign. Organizer screens will live elsewhere. */
@Component({
  selector: 'app-home',
  template: `
    <section class="card">
      <h1>AI, Please!</h1>
      <p>Open the campaign link an organizer shared with you to reserve your spot for free.</p>
    </section>
  `,
  styles: `
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 2rem;
    }
  `,
})
export class Home {}

import { DatePipe } from '@angular/common';
import { Component, inject, OnInit, signal } from '@angular/core';
import { CampaignApi, CapturedEmail } from '../campaigns/campaign-api';

/**
 * Local demo inbox at /dev/inbox: shows verification emails the backend
 * captured instead of sending, so a demo fan can open their link.
 */
@Component({
  selector: 'app-dev-inbox',
  imports: [DatePipe],
  template: `
    <section class="card">
      <div class="heading">
        <h1>Dev inbox</h1>
        <button type="button" (click)="refresh()">Refresh</button>
      </div>
      <p class="muted">Emails the backend captured locally instead of sending. Not available in production.</p>
      @if (error(); as message) {
        <p class="error" role="alert">{{ message }}</p>
      } @else if (emails().length === 0) {
        <p>No emails yet. Reserve on a campaign page, then refresh.</p>
      } @else {
        <ul>
          @for (email of emails(); track email.id) {
            <li>
              <div class="meta">
                <strong>{{ email.to }}</strong>
                <span class="muted">{{ email.sent_at | date: 'HH:mm:ss' }}</span>
              </div>
              <div>{{ email.subject }}</div>
              @if (email.link) {
                <a [href]="email.link">Open confirmation link</a>
              }
            </li>
          }
        </ul>
      }
    </section>
  `,
  styles: `
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 2rem;
    }
    .heading {
      display: flex;
      align-items: center;
      justify-content: space-between;
    }
    h1 {
      margin: 0;
    }
    .muted {
      color: var(--muted);
    }
    ul {
      padding: 0;
      list-style: none;
    }
    li {
      padding: 0.75rem 0;
      border-top: 1px solid var(--border);
    }
    .meta {
      display: flex;
      justify-content: space-between;
    }
    a {
      color: var(--accent);
      font-weight: 600;
    }
    button {
      padding: 0.4rem 0.9rem;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: var(--surface);
      font: inherit;
      cursor: pointer;
    }
    .error {
      color: var(--error);
    }
  `,
})
export class DevInbox implements OnInit {
  private readonly api = inject(CampaignApi);

  protected readonly emails = signal<CapturedEmail[]>([]);
  protected readonly error = signal<string | null>(null);

  ngOnInit(): void {
    this.refresh();
  }

  protected refresh(): void {
    this.api.outbox().subscribe({
      next: (emails) => {
        this.emails.set(emails);
        this.error.set(null);
      },
      error: () => this.error.set('Email capture is off, or the backend is not running.'),
    });
  }
}

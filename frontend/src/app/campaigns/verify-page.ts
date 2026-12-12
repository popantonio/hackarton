import { HttpErrorResponse } from '@angular/common/http';
import { Component, inject, input, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { CampaignApi, VerifyResult } from './campaign-api';

type State = 'ready' | 'confirming' | 'confirmed' | 'failed';

/**
 * Opened from the verification email at /verify?token=...
 * The fan confirms with a button rather than on page load, so email scanners
 * that open links automatically cannot confirm reservations.
 */
@Component({
  selector: 'app-verify-page',
  imports: [RouterLink],
  templateUrl: './verify-page.html',
  styleUrl: './verify-page.css',
})
export class VerifyPage {
  /** Bound from the ?token= query parameter. */
  readonly token = input<string>();

  private readonly api = inject(CampaignApi);

  protected readonly state = signal<State>('ready');
  protected readonly result = signal<VerifyResult | null>(null);
  protected readonly error = signal('');

  protected confirm(): void {
    const token = this.token();
    if (!token) return;
    this.state.set('confirming');
    this.api.verify(token).subscribe({
      next: (result) => {
        this.result.set(result);
        this.state.set('confirmed');
      },
      error: (error: HttpErrorResponse) => {
        this.state.set('failed');
        this.error.set(
          typeof error.error?.detail === 'string'
            ? error.error.detail
            : 'Your reservation could not be confirmed. Please try again.',
        );
      },
    });
  }
}

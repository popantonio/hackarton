import { CurrencyPipe, DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { FormControl, ReactiveFormsModule, Validators } from '@angular/forms';
import { CampaignApi, PublicCampaign } from './campaign-api';

type SubmitState = 'idle' | 'sending' | 'sent' | 'error';

/** The public page for a published campaign, at /c/:slug. */
@Component({
  selector: 'app-campaign-page',
  imports: [CurrencyPipe, DatePipe, ReactiveFormsModule],
  templateUrl: './campaign-page.html',
  styleUrl: './campaign-page.css',
})
export class CampaignPage {
  /** Bound from the :slug route parameter. */
  readonly slug = input.required<string>();

  private readonly api = inject(CampaignApi);

  protected readonly campaign = signal<PublicCampaign | null>(null);
  protected readonly loadError = signal<string | null>(null);
  protected readonly submitState = signal<SubmitState>('idle');
  protected readonly submitMessage = signal('');
  protected readonly email = new FormControl('', {
    nonNullable: true,
    validators: [Validators.required, Validators.email],
  });

  protected readonly title = computed(() => {
    const campaign = this.campaign();
    return campaign ? (campaign.headliner ?? campaign.concept ?? '') : '';
  });

  protected readonly subtitle = computed(() => {
    const campaign = this.campaign();
    return campaign?.headliner && campaign.concept ? campaign.concept : null;
  });

  protected readonly progressPercent = computed(() => {
    const campaign = this.campaign();
    if (!campaign) return 0;
    return Math.min(100, Math.round((campaign.verified_count / campaign.target) * 100));
  });

  constructor() {
    effect(() => {
      const slug = this.slug();
      untracked(() => this.load(slug));
    });
  }

  private load(slug: string): void {
    this.api.get(slug).subscribe({
      next: (campaign) => {
        this.campaign.set(campaign);
        this.loadError.set(null);
      },
      error: (error: HttpErrorResponse) => {
        this.campaign.set(null);
        this.loadError.set(
          error.status === 404
            ? "We couldn't find this campaign. Check that you opened the full link."
            : 'The campaign could not be loaded. Please try again in a moment.',
        );
      },
    });
  }

  /** Ask for the confirmation email again, for the same address. */
  protected resend(): void {
    this.submitState.set('idle');
    this.reserve();
  }

  protected reserve(): void {
    if (this.email.invalid) {
      this.email.markAsTouched();
      return;
    }
    this.submitState.set('sending');
    this.api.reserve(this.slug(), this.email.value).subscribe({
      next: (response) => {
        this.submitState.set('sent');
        this.submitMessage.set(response.message);
      },
      error: (error: HttpErrorResponse) => {
        this.submitState.set('error');
        const detail = typeof error.error?.detail === 'string' ? error.error.detail : null;
        if (error.status === 409) {
          this.submitMessage.set('Reservations for this campaign have closed.');
          this.load(this.slug());
        } else if (detail) {
          // Invalid address (422), too many attempts (429) or email delivery trouble (503).
          this.submitMessage.set(detail);
        } else if (error.status === 422) {
          this.submitMessage.set('Enter a valid email address, for example ana@example.com.');
        } else {
          this.submitMessage.set('Your reservation could not be sent. Please try again.');
        }
      },
    });
  }
}

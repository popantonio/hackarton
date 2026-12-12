import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

/** A published campaign as anyone with its link sees it. See docs/campaign-contract.md. */
export interface PublicCampaign {
  slug: string;
  status: 'published' | 'confirmed' | 'unsuccessful';
  headliner: string | null;
  concept: string | null;
  price_eur: number;
  target: number;
  verified_count: number;
  deadline: string;
  accepting_reservations: boolean;
}

export interface ReservationAccepted {
  message: string;
}

export interface VerifyResult {
  slug: string;
  already_confirmed: boolean;
  message: string;
}

/** An email captured by the backend's local email capture (dev only). */
export interface CapturedEmail {
  id: string;
  to: string;
  subject: string;
  body: string;
  link: string | null;
  sent_at: string;
}

@Injectable({ providedIn: 'root' })
export class CampaignApi {
  private readonly http = inject(HttpClient);

  get(slug: string): Observable<PublicCampaign> {
    return this.http.get<PublicCampaign>(`/api/public/campaigns/${encodeURIComponent(slug)}`);
  }

  reserve(slug: string, email: string): Observable<ReservationAccepted> {
    return this.http.post<ReservationAccepted>(
      `/api/public/campaigns/${encodeURIComponent(slug)}/reservations`,
      { email },
    );
  }

  verify(token: string): Observable<VerifyResult> {
    return this.http.post<VerifyResult>('/api/public/reservations/verify', { token });
  }

  outbox(): Observable<CapturedEmail[]> {
    return this.http.get<CapturedEmail[]>('/api/dev/outbox');
  }
}

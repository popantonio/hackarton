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
}

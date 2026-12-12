import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { PublicCampaign } from './campaign-api';
import { CampaignPage } from './campaign-page';

const OPEN: PublicCampaign = {
  slug: 'kX3v9QmZ2bLp',
  status: 'published',
  headliner: 'The Night Ferries',
  concept: 'Open Air Sessions',
  price_eur: 35,
  target: 150,
  verified_count: 42,
  deadline: '2027-01-20T18:00:00Z',
  accepting_reservations: true,
};

describe('CampaignPage', () => {
  let fixture: ComponentFixture<CampaignPage>;
  let http: HttpTestingController;

  async function open(response: PublicCampaign | { status: number }) {
    fixture = TestBed.createComponent(CampaignPage);
    fixture.componentRef.setInput('slug', OPEN.slug);
    fixture.detectChanges();
    const request = http.expectOne(`/api/public/campaigns/${OPEN.slug}`);
    if ('slug' in response) {
      request.flush(response);
    } else {
      request.flush({ detail: 'Campaign not found.' }, { status: response.status, statusText: 'Error' });
    }
    await fixture.whenStable();
    return fixture.nativeElement as HTMLElement;
  }

  async function submit(page: HTMLElement, email: string) {
    const input = page.querySelector('input[type=email]') as HTMLInputElement;
    input.value = email;
    input.dispatchEvent(new Event('input'));
    page.querySelector('form')!.dispatchEvent(new Event('submit'));
    await fixture.whenStable();
  }

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [CampaignPage],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('shows the offer, price, progress, target and deadline', async () => {
    const page = await open(OPEN);
    const text = page.textContent ?? '';
    expect(page.querySelector('h1')?.textContent).toContain('The Night Ferries');
    expect(text).toContain('Open Air Sessions');
    expect(text).toContain('€35.00');
    expect(text).toContain('42 of 150 confirmed reservations needed');
    expect(text).toContain('2027');
    expect(page.querySelector('[role=progressbar]')?.getAttribute('aria-valuenow')).toBe('42');
  });

  it('explains that reserving requires no payment', async () => {
    const page = await open(OPEN);
    expect(page.querySelector('.no-payment')?.textContent).toContain('No payment needed');
  });

  it('sends a reservation request and asks the fan to confirm by email', async () => {
    const page = await open(OPEN);
    await submit(page, 'ana@example.com');
    const request = http.expectOne(`/api/public/campaigns/${OPEN.slug}/reservations`);
    expect(request.request.method).toBe('POST');
    expect(request.request.body).toEqual({ email: 'ana@example.com' });
    request.flush({ message: 'Thanks! Check your inbox for a link to confirm your reservation.' });
    await fixture.whenStable();
    expect(page.querySelector('[role=status]')?.textContent).toContain('Check your inbox');
    expect(page.querySelector('form')).toBeNull();
  });

  it('lets the fan ask for the email again', async () => {
    const page = await open(OPEN);
    await submit(page, 'ana@example.com');
    http.expectOne(`/api/public/campaigns/${OPEN.slug}/reservations`).flush({ message: 'Check your inbox' });
    await fixture.whenStable();
    (page.querySelector('button.link') as HTMLButtonElement).click();
    await fixture.whenStable();
    const again = http.expectOne(`/api/public/campaigns/${OPEN.slug}/reservations`);
    expect(again.request.body).toEqual({ email: 'ana@example.com' });
    again.flush({ message: 'Check your inbox' });
  });

  it('shows the reason when sending is refused or fails', async () => {
    const page = await open(OPEN);
    await submit(page, 'ana@example.com');
    http
      .expectOne(`/api/public/campaigns/${OPEN.slug}/reservations`)
      .flush(
        { detail: "We couldn't send your confirmation email right now. Please try again in a few minutes." },
        { status: 503, statusText: 'Service Unavailable' },
      );
    await fixture.whenStable();
    expect(page.querySelector('[role=alert]')?.textContent).toContain("couldn't send your confirmation email");
  });

  it('does not send an invalid email', async () => {
    const page = await open(OPEN);
    await submit(page, 'not-an-email');
    http.expectNone(`/api/public/campaigns/${OPEN.slug}/reservations`);
    expect(page.textContent).toContain('Enter a valid email address');
  });

  it('shows the confirmed outcome without a reservation form', async () => {
    const page = await open({ ...OPEN, status: 'confirmed', verified_count: 163, accepting_reservations: false });
    expect(page.textContent).toContain("It's happening! 163 fans confirmed");
    expect(page.querySelector('form')).toBeNull();
  });

  it('shows the unsuccessful outcome without a reservation form', async () => {
    const page = await open({ ...OPEN, status: 'unsuccessful', verified_count: 87, accepting_reservations: false });
    expect(page.textContent).toContain("won't go ahead: 87 of the 150");
    expect(page.querySelector('form')).toBeNull();
  });

  it('explains a missing campaign', async () => {
    const page = await open({ status: 404 });
    expect(page.textContent).toContain("couldn't find this campaign");
  });
});

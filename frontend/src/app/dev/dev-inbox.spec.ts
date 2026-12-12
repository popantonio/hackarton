import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { DevInbox } from './dev-inbox';

describe('DevInbox', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [DevInbox],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('lists captured emails with their confirmation links', async () => {
    const fixture = TestBed.createComponent(DevInbox);
    fixture.detectChanges();
    http.expectOne('/api/dev/outbox').flush([
      {
        id: '1',
        to: 'ana@example.com',
        subject: 'Confirm your free reservation for Open Air',
        body: '…',
        link: 'http://localhost:4200/verify?token=abc',
        sent_at: '2026-12-12T10:00:00Z',
      },
    ]);
    await fixture.whenStable();
    const page = fixture.nativeElement as HTMLElement;
    expect(page.textContent).toContain('ana@example.com');
    expect(page.querySelector('a')?.getAttribute('href')).toBe('http://localhost:4200/verify?token=abc');
  });

  it('explains when email capture is off', async () => {
    const fixture = TestBed.createComponent(DevInbox);
    fixture.detectChanges();
    http.expectOne('/api/dev/outbox').flush({ detail: 'Email capture is off.' }, { status: 404, statusText: 'Not Found' });
    await fixture.whenStable();
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('Email capture is off');
  });
});

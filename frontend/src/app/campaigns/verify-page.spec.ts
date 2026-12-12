import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { VerifyPage } from './verify-page';

describe('VerifyPage', () => {
  let fixture: ComponentFixture<VerifyPage>;
  let http: HttpTestingController;

  async function open(token?: string) {
    fixture = TestBed.createComponent(VerifyPage);
    if (token) fixture.componentRef.setInput('token', token);
    await fixture.whenStable();
    return fixture.nativeElement as HTMLElement;
  }

  async function clickConfirm(page: HTMLElement) {
    (page.querySelector('button') as HTMLButtonElement).click();
    await fixture.whenStable();
    return http.expectOne('/api/public/reservations/verify');
  }

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [VerifyPage],
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('waits for the fan to confirm instead of confirming on load', async () => {
    const page = await open('token-123456');
    http.expectNone('/api/public/reservations/verify');
    expect(page.querySelector('button')?.textContent).toContain('Confirm my reservation');
  });

  it('confirms the reservation and links back to the campaign', async () => {
    const page = await open('token-123456');
    const request = await clickConfirm(page);
    expect(request.request.body).toEqual({ token: 'token-123456' });
    request.flush({ slug: 'kX3v9QmZ2bLp', already_confirmed: false, message: 'Your reservation is confirmed!' });
    await fixture.whenStable();
    expect(page.querySelector('h1')?.textContent).toContain('Your reservation is confirmed!');
    expect(page.querySelector('a')?.getAttribute('href')).toBe('/c/kX3v9QmZ2bLp');
  });

  it('explains why a link did not work', async () => {
    const page = await open('token-123456');
    const request = await clickConfirm(page);
    request.flush(
      { detail: 'This confirmation link has expired. Reserve again on the campaign page to get a new one.' },
      { status: 410, statusText: 'Gone' },
    );
    await fixture.whenStable();
    expect(page.querySelector('[role=alert]')?.textContent).toContain('has expired');
  });

  it('explains a link without a token', async () => {
    const page = await open();
    expect(page.textContent).toContain('missing its code');
    expect(page.querySelector('button')).toBeNull();
  });
});

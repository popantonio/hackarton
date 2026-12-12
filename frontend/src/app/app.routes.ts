import { Routes } from '@angular/router';
import { CampaignPage } from './campaigns/campaign-page';
import { VerifyPage } from './campaigns/verify-page';
import { DevInbox } from './dev/dev-inbox';
import { Home } from './home';

export const routes: Routes = [
  { path: '', component: Home, title: 'Hackarton' },
  { path: 'c/:slug', component: CampaignPage, title: 'Reserve your spot · Hackarton' },
  { path: 'verify', component: VerifyPage, title: 'Confirm your reservation · Hackarton' },
  { path: 'dev/inbox', component: DevInbox, title: 'Dev inbox · Hackarton' },
  { path: '**', redirectTo: '' },
];

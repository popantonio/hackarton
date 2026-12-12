import { Routes } from '@angular/router';
import { CampaignPage } from './campaigns/campaign-page';
import { Home } from './home';

export const routes: Routes = [
  { path: '', component: Home, title: 'Hackarton' },
  { path: 'c/:slug', component: CampaignPage, title: 'Reserve your spot · Hackarton' },
  { path: '**', redirectTo: '' },
];

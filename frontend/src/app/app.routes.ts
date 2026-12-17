import { Routes } from '@angular/router';
import { MainComponent } from './features/main/main.component';
import { StartComponent } from './features/start/start.component';
import { ViewWorkComponent } from './features/view-work/view-work.component';
import { AgentsComponent } from './features/configuration/agents/agents.component';
import { TemplateGroupComponent } from './features/configuration/template-group/template-group.component';
import { TemplateItemComponent } from './features/configuration/template-group/template-item.component';
import { TemplateComponent } from './features/configuration/template/template.component';
import { TemplateResourceComponent } from './features/configuration/template/template-resource.component';
import { EffectsComponent } from './features/configuration/effects/effects.component';

export const routes: Routes = [
  { path: '', component: MainComponent },
  { path: 'project/new', component: StartComponent },
  { path: 'project/:id', component: ViewWorkComponent },
  { path: 'configuration/agents', component: AgentsComponent },
  { path: 'configuration/groups', component: TemplateGroupComponent },
  { path: 'configuration/groups/:groupId/items', component: TemplateItemComponent },
  { path: 'configuration/templates', component: TemplateComponent },
  { path: 'configuration/templates/:templateId', component: TemplateResourceComponent },
  { path: 'configuration/effects', component: EffectsComponent },
  { path: '**', redirectTo: '' },
];


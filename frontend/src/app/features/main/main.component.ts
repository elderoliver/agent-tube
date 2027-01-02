import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { RecentProjectsComponent } from '../recent-projects/recent-projects.component';
import { AppHeaderComponent } from '../../core/components/app-header/app-header.component';

@Component({
  selector: 'main-component',
  imports: [
    RouterLink,
    MatButtonModule,
    MatIconModule,
    RecentProjectsComponent,
    AppHeaderComponent,
  ],
  templateUrl: './main.component.html',
  styleUrls: ['./main.component.scss'],
})
export class MainComponent {}

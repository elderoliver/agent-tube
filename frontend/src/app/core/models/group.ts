import { Template } from './template';

export interface TemplateGroup {
  id: number;
  name: string;
  description?: string | null;
  templateCount?: number;
  items?: GroupItem[];
  templates?: Template[];
  createdAt?: string;
  updatedAt?: string;
}

export interface GroupItem {
  id: number;
  groupTemplateId: number;
  templateId: number;
  templateName?: string | null;
  sortOrder: number;
}

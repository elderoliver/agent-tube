/** A resource filled in by the agent for a generated template. */
export interface GeneratedTemplateResource {
  id?: number;
  type: string;
  /** The agent text; stored on `tblTemplateResource.prompt` (null for file resources). */
  action?: string | null;
  /** Video timestamp where the resource starts appearing (`MM:SS`, e.g. `"01:35"`). */
  timeIni?: string | null;
}

/** An effect filled in by the agent for a generated template. */
export interface GeneratedTemplateEffect {
  effectName: string;
  parameters: string[];
}

/** A project-scoped template generated from the agent's JSON answer. */
export interface GeneratedTemplate {
  id: number;
  templateId: number;
  templateName: string;
  resources: GeneratedTemplateResource[];
  effects: GeneratedTemplateEffect[];
}

/** AI answer produced by the saved agent during the pre-editing process. */
export interface PreEditSuggestion {
  agentId?: number | null;
  agentName: string;
  apiVendor: string;
  model: string;
  content: string;
  generatedAt: string;
  transcriptGeneratedAt: string;
  /** Structured result parsed from `content` and persisted as project templates. */
  templates?: GeneratedTemplate[];
}
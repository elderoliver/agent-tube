/** A resource filled in by the agent for a generated template. */
export interface GeneratedTemplateResource {
  id?: number;
  type: string;
  /** The agent text; stored on `tblTemplateResource.prompt` (null for file resources). */
  action?: string | null;
  /** Search prompt stored on `tblTemplateResource.prompt` (null for file resources). */
  prompt?: string | null;
  /**
   * URL or locally-stored path of the resource: the source file for
   * IMAGE/VIDEO/AUDIO and the downloaded SerpAPI result for PROMPT_* types.
   */
  filePath?: string | null;
  /** Video timestamp where the resource starts appearing (`MM:SS`, e.g. `"01:35"`). */
  timeIni?: string | null;
  /** Size and position copied from the library template resource. */
  sizeX?: number | null;
  sizeY?: number | null;
  positionX?: number | null;
  positionY?: number | null;
  /** Explicit ordering of the resource inside the generated template. */
  sortOrder?: number | null;
  /** Resource-level effects copied from the library template resource. */
  effects?: GeneratedTemplateEffect[];
  /** Last update timestamp of the resource (used to cache-bust file previews). */
  updatedAt?: string | null;
  /** Non-fatal warning raised while resolving the resource (e.g. no SerpAPI result). */
  warning?: string | null;
}

/** An effect filled in by the agent for a generated template. */
export interface GeneratedTemplateEffect {
  /** Row id of the applied effect, used to remove it during the review. */
  id?: number;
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
  /** Reasoning effort used for the generation; absent on older suggestions. */
  effort?: string;
  content: string;
  generatedAt: string;
  transcriptGeneratedAt: string;
  /** Structured result parsed from `content` and persisted as project templates. */
  templates?: GeneratedTemplate[];
}
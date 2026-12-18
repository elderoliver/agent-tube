/** AI answer produced by the saved agent during the pre-editing process. */
export interface PreEditSuggestion {
  agentId?: number | null;
  agentName: string;
  apiVendor: string;
  model: string;
  content: string;
  generatedAt: string;
  transcriptGeneratedAt: string;
}
/** One Whisper segment with its start/end time in seconds. */
export interface TranscriptSegment {
  start: number;
  end: number;
  text: string;
}

/** Structured Whisper transcript returned by `GET /projects/{id}/pre-edit/transcript`. */
export interface Transcript {
  video: string;
  sourceFile?: string | null;
  model: string;
  language: string;
  duration: number;
  generatedAt: string;
  segments: TranscriptSegment[];
}

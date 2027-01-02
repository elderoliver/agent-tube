/** Timestamp granularity used for a transcription. */
export type TranscriptionMode = 'word' | 'sentence';

/** One timestamped word (only present when the transcript mode is `word`). */
export interface TranscriptWord {
  start: number;
  end: number;
  text: string;
}

/** One Whisper segment with its start/end time in seconds. */
export interface TranscriptSegment {
  start: number;
  end: number;
  text: string;
  /** Word-level timestamps, present when the transcript was generated in `word` mode. */
  words?: TranscriptWord[];
}

/** Structured Whisper transcript returned by `GET /projects/{id}/pre-edit/transcript`. */
export interface Transcript {
  video: string;
  sourceFile?: string | null;
  model: string;
  language: string;
  mode?: TranscriptionMode;
  duration: number;
  generatedAt: string;
  segments: TranscriptSegment[];
}

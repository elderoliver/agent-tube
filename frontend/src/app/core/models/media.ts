/**
 * Technical properties of a media file and the formatting helpers they need.
 *
 * The values are read on demand by `GET /api/resources/{id}/properties`
 * (`app/services/media_service.py::probe_media`) and rendered by the collapsible
 * Properties panel of the review step, so both sides use the same vocabulary.
 */

export type MediaKind = 'IMAGE' | 'VIDEO' | 'AUDIO';

export interface ResourceProperties {
  kind: MediaKind | string;
  fileName?: string | null;
  /** Container label (`MP4`, `JPEG`, `WAV`, ...). */
  format?: string | null;
  fileSize?: number | null;
  width?: number | null;
  height?: number | null;
  /** Seconds; set for video and audio files. */
  duration?: number | null;
  fps?: number | null;
  videoCodec?: string | null;
  videoProfile?: string | null;
  /** Bitrate of the video stream in kbps. */
  videoBitrateKbps?: number | null;
  /** Bitrate of the whole file (container bitrate) in kbps. */
  bitrateKbps?: number | null;
  /** True when the file carries an audio track. */
  hasAudio?: boolean | null;
  audioCodec?: string | null;
  /** Sample rate in Hz (48000, 44100, ...). */
  audioSampleRate?: number | null;
  audioChannels?: number | null;
  audioBitrateKbps?: number | null;
  /** Set when ffmpeg could not read the file: the other values stay empty. */
  warning?: string | null;
}

/** One label/value pair of the Properties panel. */
export interface PropertyRow {
  label: string;
  value: string;
}

/**
 * Rows shown by the Properties panel of a resource card, in display order.
 *
 * Only the values that apply to the media kind are returned, so an image, a
 * video and an audio file each read as a short list of what matters for it.
 */
export function propertyRows(properties: ResourceProperties): PropertyRow[] {
  const rows: PropertyRow[] = [];
  const add = (label: string, value: string | null | undefined) => {
    if (value) {
      rows.push({ label, value });
    }
  };
  const kind = (properties.kind || '').toUpperCase();
  const image = kind === 'IMAGE';
  const video = kind === 'VIDEO';
  const audio = kind === 'AUDIO';

  if ((image || video) && properties.width && properties.height) {
    add('Dimensions', formatResolution(properties.width, properties.height));
    add('Aspect ratio', formatAspectRatio(properties.width, properties.height));
  }
  if (video || audio) {
    add('Duration', properties.duration ? formatDuration(properties.duration) : null);
  }
  if (video) {
    add('Frame rate', properties.fps ? formatFps(properties.fps) : null);
    add('Video codec', formatCodec(properties.videoCodec, properties.videoProfile));
    add('Video bitrate', formatBitrate(properties.videoBitrateKbps));
    add('File bitrate', formatBitrate(properties.bitrateKbps));
  }
  if (properties.hasAudio || audio) {
    add('Audio codec', formatCodec(properties.audioCodec));
    add('Sample rate', formatSampleRate(properties.audioSampleRate));
    add('Channels', formatChannels(properties.audioChannels));
    add('Audio bitrate', formatBitrate(properties.audioBitrateKbps));
  } else if (video) {
    add('Audio', 'No audio track');
  }
  add('Format', properties.format);
  add('File size', properties.fileSize != null ? formatSize(properties.fileSize) : null);
  add('File name', properties.fileName);
  return rows;
}

const CODEC_LABELS: Record<string, string> = {
  h264: 'H.264',
  hevc: 'H.265 (HEVC)',
  vp8: 'VP8',
  vp9: 'VP9',
  av1: 'AV1',
  mpeg4: 'MPEG-4',
  prores: 'ProRes',
  aac: 'AAC',
  mp3: 'MP3',
  ac3: 'AC-3',
  eac3: 'E-AC-3',
  opus: 'Opus',
  vorbis: 'Vorbis',
  flac: 'FLAC',
  pcm_s16le: 'PCM 16-bit',
  pcm_s24le: 'PCM 24-bit',
  pcm_f32le: 'PCM 32-bit float',
};

/** Formats seconds as `M:SS` (or `H:MM:SS` past one hour). */
export function formatDuration(seconds: number | null | undefined): string {
  const total = Math.max(0, Math.round(seconds || 0));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor(total / 60) % 60;
  const secs = total % 60;
  const pad = (value: number) => value.toString().padStart(2, '0');
  return hours ? `${hours}:${pad(minutes)}:${pad(secs)}` : `${minutes}:${pad(secs)}`;
}

/** Formats a byte count as `B` / `KB` / `MB` / `GB`. */
export function formatSize(bytes: number | null | undefined): string {
  const value = Math.max(0, bytes || 0);
  if (value >= 1024 * 1024 * 1024) {
    return `${(value / (1024 * 1024 * 1024)).toFixed(2)} GB`;
  }
  if (value >= 1024 * 1024) {
    return `${(value / (1024 * 1024)).toFixed(1)} MB`;
  }
  if (value >= 1024) {
    return `${(value / 1024).toFixed(1)} KB`;
  }
  return `${value} B`;
}

/** Formats a pixel size as `1920 x 1080` (`—` when either side is missing). */
export function formatResolution(
  width: number | null | undefined,
  height: number | null | undefined,
): string {
  return width && height ? `${width} x ${height}` : '—';
}

/** Formats a frame rate as `29.97 fps` (`—` when unknown). */
export function formatFps(fps: number | null | undefined): string {
  return fps ? `${Math.round(fps * 100) / 100} fps` : '—';
}

/** Reduces a pixel size to its aspect ratio (`1920x1080` -> `16:9`). */
export function formatAspectRatio(
  width: number | null | undefined,
  height: number | null | undefined,
): string | null {
  if (!width || !height) {
    return null;
  }
  const divisor = greatestCommonDivisor(width, height);
  return `${width / divisor}:${height / divisor}`;
}

/** Formats a sample rate in Hz as `48 kHz` / `44.1 kHz`. */
export function formatSampleRate(hertz: number | null | undefined): string | null {
  if (!hertz) {
    return null;
  }
  return hertz % 1000 === 0 ? `${hertz / 1000} kHz` : `${(hertz / 1000).toFixed(1)} kHz`;
}

/** Formats a bitrate in kbps as `9.87 Mbps` / `288 kbps`. */
export function formatBitrate(kbps: number | null | undefined): string | null {
  if (!kbps) {
    return null;
  }
  return kbps >= 1000 ? `${(kbps / 1000).toFixed(2)} Mbps` : `${Math.round(kbps)} kbps`;
}

/** Names a channel count the way audio tools do (`2` -> `Stereo`). */
export function formatChannels(channels: number | null | undefined): string | null {
  switch (channels) {
    case 1:
      return 'Mono';
    case 2:
      return 'Stereo';
    case 6:
      return '5.1';
    case 8:
      return '7.1';
    default:
      return channels ? `${channels} channels` : null;
  }
}

/** Names a codec with its profile (`h264`, `High` -> `H.264 (High)`). */
export function formatCodec(
  codec: string | null | undefined,
  profile?: string | null,
): string | null {
  if (!codec) {
    return null;
  }
  const label = CODEC_LABELS[codec.toLowerCase()] || codec.toUpperCase();
  return profile ? `${label} (${profile})` : label;
}

function greatestCommonDivisor(a: number, b: number): number {
  let left = Math.abs(a);
  let right = Math.abs(b);
  while (right) {
    const remainder = left % right;
    left = right;
    right = remainder;
  }
  return left || 1;
}

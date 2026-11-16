/**
 * In-memory recognition sessions (never persisted).
 *
 * A session holds the captured image reference between the camera/gallery, preview,
 * analysing and result screens, and the recognition result once it exists. Only an opaque
 * id travels in route parameters. Sessions disappear when the app process ends.
 *
 * Privacy: the temporary image file (camera capture or picker copy in the app cache) is
 * deleted as soon as it is no longer needed — after recognition succeeds, on retake, on
 * cancel and when the flow is left. Files outside the app cache are never touched.
 */
import { File, Paths } from 'expo-file-system';

import type { RecognitionResponse } from '@/api/types';
import type { DataMode } from '@/settings/SettingsProvider';

export type CapturedImage = {
  uri: string;
  mimeType: 'image/jpeg' | 'image/png';
  width?: number;
  height?: number;
  source: 'camera' | 'gallery';
};

export type RecognitionSession = {
  id: string;
  mode: DataMode;
  image: CapturedImage | null;
  result: RecognitionResponse | null;
};

const sessions = new Map<string, RecognitionSession>();
let counter = 0;

function newId(): string {
  counter += 1;
  return `r${Date.now().toString(36)}${counter.toString(36)}${Math.random().toString(36).slice(2, 8)}`;
}

/** Deletes a temporary image if it lives in the app cache; never throws. */
export function deleteTemporaryImage(uri: string | undefined | null): void {
  if (!uri) return;
  try {
    const cacheUri = Paths.cache.uri;
    if (!cacheUri || !uri.startsWith(cacheUri)) return;
    const file = new File(uri);
    if (file.exists) file.delete();
  } catch {
    // Best effort: the OS also clears the cache directory.
  }
}

export function createSession(image: CapturedImage, mode: DataMode): string {
  const id = newId();
  sessions.set(id, { id, mode, image, result: null });
  return id;
}

export function getSession(id: string | null | undefined): RecognitionSession | null {
  return (id && sessions.get(id)) || null;
}

/** Releases the image file but keeps the session (e.g. after the upload finished). */
export function releaseImage(id: string): void {
  const session = sessions.get(id);
  if (!session?.image) return;
  deleteTemporaryImage(session.image.uri);
  sessions.set(id, { ...session, image: null });
}

export function setResult(id: string, result: RecognitionResponse): void {
  const session = sessions.get(id);
  if (session) sessions.set(id, { ...session, result });
}

export function discardSession(id: string | null | undefined): void {
  if (!id) return;
  const session = sessions.get(id);
  if (session?.image) deleteTemporaryImage(session.image.uri);
  sessions.delete(id);
}

/** Test helper. */
export function clearSessions(): void {
  sessions.forEach((session) => deleteTemporaryImage(session.image?.uri));
  sessions.clear();
}

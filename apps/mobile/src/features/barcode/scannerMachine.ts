/**
 * Pure, testable state machine of the barcode screen.
 *
 * The flow part covers lookups (camera, manual entry, demo action); permissions come from
 * expo-camera and are combined with the flow in `deriveScannerStatus()` into one public status:
 *
 *   idle → requesting_permission → permission_denied | scanning
 *   scanning → processing → product_found | product_not_found | invalid_code | network_error
 *   any result → (rescan) → scanning        network_error → (retry) → processing
 *
 * Responses carry the request id they belong to; a response for an older request (rescan,
 * cancellation, navigation) is ignored, so stale results can never be shown.
 */
import type { ProductDetailResponse } from '@/api/types';
import type { LookupOutcome } from '@/features/barcode/lookup';
import type { DataMode } from '@/settings/SettingsProvider';

export type ScanOrigin = 'camera' | 'manual' | 'demo';

export type FlowState =
  | { status: 'ready' }
  | { status: 'processing'; origin: ScanOrigin; gtin: string; mode: DataMode; requestId: number }
  | { status: 'product_found'; origin: ScanOrigin; gtin: string; mode: DataMode; product: ProductDetailResponse }
  | { status: 'product_not_found'; origin: ScanOrigin; gtin: string; mode: DataMode }
  | { status: 'invalid_code'; origin: ScanOrigin; message: string }
  | { status: 'network_error'; origin: ScanOrigin; gtin: string; mode: DataMode; message: string };

export type CameraPhase = 'starting' | 'ready' | 'error';

export type ScannerState = { flow: FlowState; camera: CameraPhase };

export type ScannerEvent =
  /** `retry` marks an explicit user retry of a failed lookup (allowed from network_error). */
  | { type: 'ACCEPT'; origin: ScanOrigin; gtin: string; mode: DataMode; requestId: number; retry?: boolean }
  | { type: 'INVALID'; origin: ScanOrigin; message: string }
  | { type: 'RESULT'; requestId: number; outcome: LookupOutcome }
  | { type: 'RESCAN' }
  | { type: 'CAMERA_READY' }
  | { type: 'CAMERA_ERROR' }
  | { type: 'CAMERA_RESTART' };

export const initialScannerState: ScannerState = { flow: { status: 'ready' }, camera: 'starting' };

export function scannerReducer(state: ScannerState, event: ScannerEvent): ScannerState {
  const { flow } = state;
  switch (event.type) {
    case 'ACCEPT':
      // Camera scans are only accepted while scanning; a running lookup is never replaced by one.
      if (flow.status === 'processing') return state;
      if (event.origin === 'camera' && flow.status !== 'ready' && !(event.retry && flow.status === 'network_error')) {
        return state;
      }
      return {
        ...state,
        flow: { status: 'processing', origin: event.origin, gtin: event.gtin, mode: event.mode, requestId: event.requestId },
      };
    case 'INVALID':
      if (event.origin === 'camera' && flow.status !== 'ready') return state;
      return { ...state, flow: { status: 'invalid_code', origin: event.origin, message: event.message } };
    case 'RESULT': {
      if (flow.status !== 'processing' || flow.requestId !== event.requestId) return state; // stale
      const { origin, gtin, mode } = flow;
      const outcome = event.outcome;
      switch (outcome.kind) {
        case 'found':
          return { ...state, flow: { status: 'product_found', origin, gtin, mode: outcome.mode, product: outcome.product } };
        case 'not_found':
          return { ...state, flow: { status: 'product_not_found', origin, gtin, mode } };
        case 'invalid':
          return { ...state, flow: { status: 'invalid_code', origin, message: outcome.message } };
        case 'network_error':
          return { ...state, flow: { status: 'network_error', origin, gtin, mode, message: outcome.message } };
        case 'cancelled':
          return { ...state, flow: { status: 'ready' } };
      }
      return state;
    }
    case 'RESCAN':
      return flow.status === 'ready' ? state : { ...state, flow: { status: 'ready' } };
    case 'CAMERA_READY':
      return { ...state, camera: 'ready' };
    case 'CAMERA_ERROR':
      return { ...state, camera: 'error' };
    case 'CAMERA_RESTART':
      return { ...state, camera: 'starting' };
  }
}

export type ScannerStatus =
  | 'idle'
  | 'requesting_permission'
  | 'permission_denied'
  | 'camera_unavailable'
  | 'scanning'
  | 'processing'
  | 'product_found'
  | 'product_not_found'
  | 'invalid_code'
  | 'network_error';

export type PermissionSnapshot = { granted: boolean; canAskAgain: boolean; status: string } | null;

/** Combines the camera permission with the flow into the screen's single status. */
export function deriveScannerStatus(
  permission: PermissionSnapshot,
  requesting: boolean,
  state: ScannerState,
): ScannerStatus {
  if (state.flow.status !== 'ready') return state.flow.status;
  if (!permission) return 'idle';
  if (!permission.granted) {
    if (requesting || (permission.status === 'undetermined' && permission.canAskAgain)) return 'requesting_permission';
    return 'permission_denied';
  }
  if (state.camera === 'error') return 'camera_unavailable';
  return 'scanning';
}

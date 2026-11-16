/**
 * Barcode screen controller: camera permission, scan locking, cancellable lookups and the
 * state machine. UI-free so the screen stays declarative.
 *
 * Guarantees:
 * - A scan is locked synchronously (ref) before any state update, so repeated camera callbacks
 *   for the same code never cause duplicate requests.
 * - Leaving the screen or backgrounding the app aborts the running lookup; its late response is
 *   discarded (request id + AbortSignal).
 * - Only the canonical GTIN is kept; raw payloads are never stored or logged.
 */
import { useCameraPermissions } from 'expo-camera';
import type { BarcodeScanningResult } from 'expo-camera';
import { useFocusEffect, useIsFocused } from 'expo-router';
import { useCallback, useContext, useEffect, useReducer, useRef, useSyncExternalStore } from 'react';
import { AppState, Linking } from 'react-native';

import { CatalogContext } from '@/data/catalog';
import { normalizeGtin } from '@/data/gtin';
import { describeScanError, extractGtin } from '@/features/barcode/gs1';
import { lookupProductByGtin } from '@/features/barcode/lookup';
import {
  deriveScannerStatus,
  initialScannerState,
  scannerReducer,
} from '@/features/barcode/scannerMachine';
import type { ScanOrigin } from '@/features/barcode/scannerMachine';
import type { DataMode } from '@/settings/SettingsProvider';

function subscribeAppState(onChange: () => void) {
  const subscription = AppState.addEventListener('change', onChange);
  return () => subscription?.remove();
}

function appIsActive(): boolean {
  const current = AppState.currentState;
  return current !== 'background' && current !== 'inactive';
}

/** True while the app is in the foreground. */
export function useAppActive(): boolean {
  return useSyncExternalStore(subscribeAppState, appIsActive, () => true);
}

export function useBarcodeScanner(dataMode: DataMode) {
  const catalogs = useContext(CatalogContext);
  const [state, dispatch] = useReducer(scannerReducer, initialScannerState);
  const [permission, requestPermission, getPermission] = useCameraPermissions();

  const focused = useIsFocused();
  const appActive = useAppActive();
  const active = focused && appActive;

  const lockRef = useRef(false);
  const controllerRef = useRef<AbortController | null>(null);
  const requestIdRef = useRef(0);
  const askedRef = useRef(false);

  const status = deriveScannerStatus(permission, false, state);

  // Release the scan lock only once the flow is back to scanning.
  useEffect(() => {
    if (state.flow.status === 'ready') lockRef.current = false;
  }, [state.flow.status]);

  // Ask for camera access once, when the screen is shown and the user has not decided yet.
  useEffect(() => {
    if (!active || askedRef.current || !permission) return;
    if (!permission.granted && permission.status === 'undetermined' && permission.canAskAgain) {
      askedRef.current = true;
      void requestPermission();
    }
  }, [active, permission, requestPermission]);

  const abortLookup = useCallback(() => {
    controllerRef.current?.abort();
    controllerRef.current = null;
  }, []);

  // Blur (navigation) → cancel the running lookup and drop its result.
  useFocusEffect(
    useCallback(
      () => () => {
        abortLookup();
        dispatch({ type: 'RESCAN' });
        // The camera is unmounted while blurred; it initialises again on return.
        dispatch({ type: 'CAMERA_RESTART' });
      },
      [abortLookup],
    ),
  );

  // Background → cancel; foreground → re-read the permission (it may have changed in Settings).
  useEffect(() => {
    const subscription = AppState.addEventListener('change', (next) => {
      if (next === 'active') {
        void getPermission();
        return;
      }
      // The camera view is unmounted in the background and must initialise again on return.
      dispatch({ type: 'CAMERA_RESTART' });
      if (controllerRef.current) {
        abortLookup();
        dispatch({ type: 'RESCAN' });
      }
    });
    return () => subscription?.remove();
  }, [abortLookup, getPermission]);

  useEffect(() => abortLookup, [abortLookup]);

  const startLookup = useCallback(
    async (origin: ScanOrigin, gtin: string, mode: DataMode, retry = false) => {
      abortLookup();
      const controller = new AbortController();
      controllerRef.current = controller;
      const requestId = ++requestIdRef.current;
      dispatch({ type: 'ACCEPT', origin, gtin, mode, requestId, retry });
      const outcome = await lookupProductByGtin(catalogs[mode], gtin, controller.signal);
      if (controllerRef.current === controller) controllerRef.current = null;
      dispatch({ type: 'RESULT', requestId, outcome });
    },
    [abortLookup, catalogs],
  );

  /** expo-camera callback. Ignores everything while a scan is being handled. */
  const onBarcodeScanned = useCallback(
    (result: Pick<BarcodeScanningResult, 'type' | 'data'> & { raw?: string }) => {
      if (!active || lockRef.current) return;
      lockRef.current = true;
      const extraction = extractGtin({ type: result.type, data: result.data, raw: result.raw });
      if (!extraction.ok) {
        dispatch({ type: 'INVALID', origin: 'camera', message: describeScanError(extraction.reason) });
        return;
      }
      void startLookup('camera', extraction.gtin, dataMode);
    },
    [active, dataMode, startLookup],
  );

  /** Manual entry: same validation and lookup path. Returns a validation message, if any. */
  const submitManual = useCallback(
    (input: string): string | null => {
      if (state.flow.status === 'processing') return null;
      const result = normalizeGtin(input);
      if (!result.ok) return result.message;
      lockRef.current = true;
      void startLookup('manual', result.value, dataMode);
      return null;
    },
    [dataMode, startLookup, state.flow.status],
  );

  /** Clearly labelled demo action: looks up the fictional demo GTIN in the demo catalogue only. */
  const demoRead = useCallback(
    (gtin: string) => {
      if (state.flow.status === 'processing') return;
      lockRef.current = true;
      void startLookup('demo', gtin, 'demo');
    },
    [startLookup, state.flow.status],
  );

  const rescan = useCallback(() => {
    abortLookup();
    dispatch({ type: 'RESCAN' });
  }, [abortLookup]);

  const retry = useCallback(() => {
    const flow = state.flow;
    if (flow.status === 'network_error') void startLookup(flow.origin, flow.gtin, flow.mode, true);
  }, [startLookup, state.flow]);

  const onCameraReady = useCallback(() => dispatch({ type: 'CAMERA_READY' }), []);
  const onCameraError = useCallback(() => dispatch({ type: 'CAMERA_ERROR' }), []);
  const restartCamera = useCallback(() => dispatch({ type: 'CAMERA_RESTART' }), []);

  const askPermission = useCallback(async () => {
    if (permission && !permission.canAskAgain) {
      await Linking.openSettings();
      return;
    }
    await requestPermission();
  }, [permission, requestPermission]);

  return {
    state,
    status,
    permission,
    /** Camera may run: screen focused, app in foreground and permission granted. */
    cameraAllowed: active && permission?.granted === true,
    onBarcodeScanned,
    submitManual,
    demoRead,
    rescan,
    cancel: rescan,
    retry,
    askPermission,
    onCameraReady,
    onCameraError,
    restartCamera,
  };
}

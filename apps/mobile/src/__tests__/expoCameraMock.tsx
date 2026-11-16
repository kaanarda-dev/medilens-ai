/**
 * Controllable expo-camera mock for Jest (wired in jest.setup.ts). Tests drive permission
 * responses and simulated barcode callbacks. This proves app logic only — never that real
 * hardware decodes codes.
 */
import { useEffect, useState } from 'react';
import { View } from 'react-native';

type Permission = { granted: boolean; canAskAgain: boolean; status: 'granted' | 'denied' | 'undetermined'; expires: 'never' };
type CameraProps = {
  onBarcodeScanned?: (result: { type: string; data: string; raw?: string }) => void;
  onCameraReady?: () => void;
  onMountError?: (event: { message: string }) => void;
  enableTorch?: boolean;
  barcodeScannerSettings?: { barcodeTypes: string[] };
  testID?: string;
};

const listeners = new Set<() => void>();

export const cameraMock = {
  permission: { granted: true, canAskAgain: true, status: 'granted', expires: 'never' } as Permission,
  /** What the system dialog will answer when the app requests permission. */
  nextRequestAnswer: 'granted' as 'granted' | 'denied' | 'blocked',
  requestCount: 0,
  /** When set, the camera reports this mount error instead of becoming ready. */
  mountError: null as string | null,
  mounted: 0,
  props: null as CameraProps | null,

  reset() {
    this.permission = { granted: true, canAskAgain: true, status: 'granted', expires: 'never' };
    this.nextRequestAnswer = 'granted';
    this.requestCount = 0;
    this.mountError = null;
    this.mounted = 0;
    this.props = null;
  },
  setPermission(status: 'granted' | 'denied' | 'undetermined', canAskAgain = true) {
    this.permission = { granted: status === 'granted', canAskAgain, status, expires: 'never' };
    listeners.forEach((listener) => listener());
  },
  /** Simulates the native onBarcodeScanned event (if scanning is currently enabled). */
  scan(result: { type: string; data: string; raw?: string }) {
    this.props?.onBarcodeScanned?.(result);
  },
};

export function useCameraPermissions() {
  const [, force] = useState(0);
  useEffect(() => {
    const listener = () => force((n) => n + 1);
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
    };
  }, []);
  const request = async () => {
    cameraMock.requestCount += 1;
    const answer = cameraMock.nextRequestAnswer;
    cameraMock.setPermission(answer === 'granted' ? 'granted' : 'denied', answer !== 'blocked');
    return cameraMock.permission;
  };
  const get = async () => cameraMock.permission;
  return [cameraMock.permission, request, get] as const;
}

export function CameraView(props: CameraProps) {
  // Latest committed props (runs after unmount cleanups of a previous instance).
  useEffect(() => {
    cameraMock.props = props;
  });
  useEffect(() => {
    cameraMock.mounted += 1;
    if (cameraMock.mountError) props.onMountError?.({ message: cameraMock.mountError });
    else props.onCameraReady?.();
    return () => {
      cameraMock.mounted -= 1;
      cameraMock.props = null;
    };
    // Mount/unmount only, like the native view.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return <View testID={props.testID ?? 'camera-view'} />;
}

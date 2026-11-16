/* Deterministic test environment: no real storage, fonts, image picker or network. */
import mockAsyncStorage from '@react-native-async-storage/async-storage/jest/async-storage-mock';

jest.mock('@react-native-async-storage/async-storage', () => mockAsyncStorage);

jest.mock('@expo-google-fonts/inter', () => ({
  useFonts: () => [true, null],
  Inter_400Regular: 'Inter_400Regular',
  Inter_500Medium: 'Inter_500Medium',
  Inter_600SemiBold: 'Inter_600SemiBold',
  Inter_700Bold: 'Inter_700Bold',
}));

jest.mock('expo-image-picker', () => ({
  launchImageLibraryAsync: jest.fn(async () => ({ canceled: true, assets: null })),
}));

// Camera hardware is simulated; tests drive permissions and scan events via `cameraMock`.
jest.mock('expo-camera', () => require('./src/__tests__/expoCameraMock'));

// File uploads / temporary file deletion are simulated via `fsMock`.
jest.mock('expo-file-system', () => require('./src/__tests__/expoFileSystemMock'));

// Every test must mock network calls explicitly.
beforeEach(() => {
  require('./src/__tests__/expoCameraMock').cameraMock.reset();
  require('./src/__tests__/expoFileSystemMock').fsMock.reset();
  require('./src/features/recognition/session').clearSessions();
  jest.mocked(require('expo-image-picker').launchImageLibraryAsync).mockImplementation(async () => ({
    canceled: true,
    assets: null,
  }));
  globalThis.fetch = jest.fn(() => Promise.reject(new Error('Unexpected network request in test'))) as jest.Mock;
});

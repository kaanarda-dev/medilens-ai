import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';

/**
 * Root navigation layout.
 *
 * A plain stack navigator is the navigation foundation. Screens and visual styling will be
 * added from the Claude Design references in a later milestone.
 */
export default function RootLayout() {
  return (
    <>
      <Stack screenOptions={{ headerShown: false }} />
      <StatusBar style="auto" />
    </>
  );
}

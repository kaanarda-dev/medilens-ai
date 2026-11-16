import { Tabs } from 'expo-router';

import { BottomTabBar } from '@/components/BottomTabBar';

/** Bottom tabs from the design. The camera tab is full screen (tab bar hidden). */
export default function TabsLayout() {
  return (
    <Tabs tabBar={(props) => <BottomTabBar {...props} />} screenOptions={{ headerShown: false }}>
      <Tabs.Screen name="index" options={{ title: 'Ana Sayfa' }} />
      <Tabs.Screen name="scan" options={{ title: 'Tara', tabBarStyle: { display: 'none' } }} />
      <Tabs.Screen name="assistant" options={{ title: 'Asistan' }} />
    </Tabs>
  );
}

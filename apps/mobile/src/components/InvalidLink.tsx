import { router } from 'expo-router';
import { Unlink } from 'lucide-react-native';

import { StateView } from '@/components/StateView';

/** Shown when route / deep-link parameters fail validation. */
export function InvalidLink() {
  return (
    <StateView
      icon={Unlink}
      title="Geçersiz bağlantı"
      description="Bu bağlantının parametreleri geçerli değil."
      primaryAction={{ label: 'Ana Sayfaya Dön', onPress: () => router.replace('/') }}
      testID="invalid-link"
    />
  );
}

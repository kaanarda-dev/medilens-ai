import { StyleSheet, Text, View } from 'react-native';

/** Temporary placeholder home screen (to be replaced by the Claude Design screens). */
export default function HomeScreen() {
  return (
    <View style={styles.container}>
      <Text style={styles.title} accessibilityRole="header">
        MediLens AI
      </Text>
      <Text style={styles.subtitle}>Uygulama geliştirme aşamasındadır.</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 24,
  },
  title: {
    fontSize: 28,
    fontWeight: '600',
    marginBottom: 8,
  },
  subtitle: {
    fontSize: 16,
    textAlign: 'center',
  },
});

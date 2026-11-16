import { CircleX, Search } from 'lucide-react-native';
import { useState } from 'react';
import { Pressable, StyleSheet, TextInput, View } from 'react-native';

import { useTheme } from '@/theme/ThemeProvider';
import { MAX_FONT_SCALE, hit, radius, space, type } from '@/theme/tokens';

type SearchInputProps = {
  value: string;
  onChangeText: (text: string) => void;
  onClear?: () => void;
  placeholder?: string;
  autoFocus?: boolean;
  onSubmit?: () => void;
};

/**
 * Search bar (design: h56, r16, teal-700 border + 3 px ring on focus, 44 px clear button,
 * returnKeyType "search"). Debouncing is done by the caller.
 */
export function SearchInput({
  value,
  onChangeText,
  onClear,
  placeholder = 'İlaç adı veya etken madde ara...',
  autoFocus,
  onSubmit,
}: SearchInputProps) {
  const { colors } = useTheme();
  const [focused, setFocused] = useState(false);
  return (
    <View
      style={[
        styles.wrapper,
        {
          backgroundColor: colors.bg.surface,
          borderColor: focused ? colors.accent.fill : colors.border.strong,
          borderWidth: focused ? 1.5 : 1,
          shadowColor: colors.accent.fill,
          shadowOpacity: focused ? 0.25 : 0,
          shadowRadius: focused ? 3 : 0,
          shadowOffset: { width: 0, height: 0 },
        },
      ]}
    >
      <Search size={22} color={colors.text.secondary} strokeWidth={2.2} />
      <TextInput
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor={colors.text.muted}
        autoFocus={autoFocus}
        autoCorrect={false}
        autoCapitalize="none"
        returnKeyType="search"
        onSubmitEditing={onSubmit}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        accessibilityLabel="İlaç adı veya etken madde ara"
        maxFontSizeMultiplier={MAX_FONT_SCALE}
        maxLength={100}
        style={[type.body, styles.input, { color: colors.text.primary }]}
        testID="search-input"
      />
      {value ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Aramayı temizle"
          onPress={onClear ?? (() => onChangeText(''))}
          style={styles.clear}
          hitSlop={4}
        >
          <CircleX size={22} color={colors.text.secondary} />
        </Pressable>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: {
    minHeight: hit.primary,
    borderRadius: radius.lg - 2,
    flexDirection: 'row',
    alignItems: 'center',
    paddingLeft: space.lg,
    gap: space.md,
  },
  input: { flex: 1, paddingVertical: space.md },
  clear: { width: hit.min, height: hit.min, alignItems: 'center', justifyContent: 'center' },
});

import { Text } from 'react-native';
import type { TextProps, TextStyle } from 'react-native';

import { turkishUpperCase } from '@/lib/turkish';
import { useTheme } from '@/theme/ThemeProvider';
import { MAX_FONT_SCALE, type } from '@/theme/tokens';
import type { TypeVariant } from '@/theme/tokens';

export type AppTextProps = TextProps & {
  variant?: TypeVariant;
  color?: string;
  weight?: TextStyle['fontFamily'];
  align?: TextStyle['textAlign'];
};

/** Themed text using the design type scale; scales with the system font size (max ×1.6). */
export function AppText({ variant = 'body', color, weight, align, style, children, ...rest }: AppTextProps) {
  const { colors } = useTheme();
  const isHeading = variant === 'display' || variant === 'h1' || variant === 'h2';
  // Overlines are upper-case in the design; Turkish rules keep "İ" (e.g. "ERİŞİLEBİLİRLİK").
  const content = variant === 'overline' && typeof children === 'string' ? turkishUpperCase(children) : children;
  return (
    <Text
      allowFontScaling
      maxFontSizeMultiplier={MAX_FONT_SCALE}
      style={[
        type[variant],
        { color: color ?? (isHeading ? colors.text.heading : colors.text.primary) },
        weight ? { fontFamily: weight } : null,
        align ? { textAlign: align } : null,
        style,
      ]}
      {...rest}
    >
      {content}
    </Text>
  );
}

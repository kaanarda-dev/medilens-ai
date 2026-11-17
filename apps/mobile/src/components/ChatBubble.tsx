import { CircleAlert } from 'lucide-react-native';
import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/AppText';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, radius, space } from '@/theme/tokens';

export type ChatBubbleKind = 'answer' | 'unavailable' | 'refusal' | 'error';

type ChatBubbleProps = {
  role: 'user' | 'assistant';
  text: string;
  kind?: ChatBubbleKind;
  isDemo?: boolean;
  /** Mode label for real answers, e.g. "Belge alıntısı" (shown like the demo tag). */
  tag?: string;
  children?: ReactNode;
};

/**
 * Chat bubble (design: max ~85 % width, r18 with a 6 px "tail" corner; sources below the
 * bubble). Demo answers carry a visible "DEMO YANIT" tag.
 */
export function ChatBubble({ role, text, kind = 'answer', isDemo = false, tag, children }: ChatBubbleProps) {
  const { colors, scheme } = useTheme();
  const isUser = role === 'user';

  if (isUser) {
    return (
      <View
        style={[styles.bubble, styles.user, { backgroundColor: scheme === 'dark' ? colors.hero.chip : colors.hero.bg }]}
        accessible
        accessibilityLabel={`Siz: ${text}`}
      >
        <AppText variant="body" color={colors.hero.text}>
          {text}
        </AppText>
      </View>
    );
  }

  const warningLike = kind === 'unavailable' || kind === 'error';
  const tone = kind === 'error' ? colors.status.error : colors.status.warning;
  const title =
    kind === 'unavailable'
      ? 'Güvenilir bilgi bulunamadı'
      : kind === 'error'
        ? 'Asistan şu an yanıt veremiyor'
        : undefined;

  return (
    <View style={styles.assistantGroup}>
      <View
        style={[
          styles.bubble,
          styles.assistant,
          warningLike
            ? { backgroundColor: tone.bg, borderColor: tone.border }
            : { backgroundColor: colors.bg.surface, borderColor: colors.border.default },
        ]}
        accessible
        accessibilityLabel={`${isDemo ? 'Demo yanıt' : (tag ?? 'Asistan')}: ${title ? `${title}. ` : ''}${text}`}
        accessibilityLiveRegion="polite"
      >
        {title ? (
          <View style={styles.titleRow}>
            {kind === 'error' ? <CircleAlert size={16} color={tone.fg} /> : null}
            <AppText variant="bodySm" weight={fontFamily.bold} color={tone.fg}>
              {title}
            </AppText>
          </View>
        ) : null}
        <AppText variant="body">{text}</AppText>
        {isDemo || tag ? (
          <View style={[styles.demoTag, { backgroundColor: colors.bg.subtle }]}>
            <AppText variant="overline" color={colors.text.secondary}>
              {isDemo ? 'Demo yanıt' : tag}
            </AppText>
          </View>
        ) : null}
      </View>
      {children}
    </View>
  );
}

const styles = StyleSheet.create({
  bubble: { maxWidth: '85%', borderRadius: radius.lg, padding: space.lg, gap: space.sm },
  user: { alignSelf: 'flex-end', borderBottomRightRadius: 6 },
  assistant: { alignSelf: 'flex-start', borderWidth: 1, borderTopLeftRadius: 6 },
  assistantGroup: { gap: space.sm },
  titleRow: { flexDirection: 'row', alignItems: 'center', gap: space.xs + 2 },
  demoTag: {
    alignSelf: 'flex-start',
    borderRadius: radius.sm - 2,
    paddingHorizontal: space.sm + 2,
    paddingVertical: space.xs + 2,
  },
});

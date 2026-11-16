import { router, useLocalSearchParams } from 'expo-router';
import { ChevronLeft, Link2, SendHorizontal, Sparkles, X } from 'lucide-react-native';
import { useEffect, useRef, useState } from 'react';
import type { ComponentRef } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, TextInput, View } from 'react-native';

import { AppButton } from '@/components/AppButton';
import { goBackOr } from '@/components/AppHeader';
import { AppText } from '@/components/AppText';
import { ChatBubble } from '@/components/ChatBubble';
import type { ChatBubbleKind } from '@/components/ChatBubble';
import { DemoBadge, DemoBox } from '@/components/DemoBadge';
import { Screen } from '@/components/Screen';
import { SourceReference } from '@/components/SourceReference';
import { useCatalog } from '@/data/catalog';
import { SUGGESTED_QUESTIONS, demoReply, resolveCitations } from '@/features/assistant/demoAssistant';
import type { SectionRef } from '@/features/assistant/demoAssistant';
import { DOCUMENT_TYPE_SHORT } from '@/features/documents/sections';
import { useResource } from '@/hooks/useResource';
import { parseUuid } from '@/lib/params';
import { useRouteSource } from '@/lib/useRouteSource';
import { useSettings } from '@/settings/SettingsProvider';
import { useTheme } from '@/theme/ThemeProvider';
import { MAX_FONT_SCALE, fontFamily, hit, palette, radius, space, type } from '@/theme/tokens';

const REPLY_DELAY_MS = 700;

type Message = {
  id: number;
  role: 'user' | 'assistant';
  text: string;
  kind?: ChatBubbleKind;
  citations?: SectionRef[];
  retryOf?: string;
};

const GREETING =
  'Merhaba! Bu asistan şu an demo modunda çalışır: sorularınızı resmi belgelerdeki ilgili bölümlere yönlendirir. ' +
  'Teşhis koymam ve kişisel doz önermem.';
const ERROR_TEXT = 'Sorunuz kaydedildi. Biraz sonra tekrar deneyin; ilaç bilgilerine detay ekranından ulaşabilirsiniz.';

/** 08 · AI Asistan — deterministic demo replies until the RAG backend exists. */
export default function AssistantScreen() {
  const { colors } = useTheme();
  const { settings } = useSettings();
  const params = useLocalSearchParams<{ productId?: string; source?: string }>();
  const productId = parseUuid(params.productId);
  const source = useRouteSource(params.source);
  const catalog = useCatalog(source ?? settings.dataMode);

  const context = useResource(async () => {
    if (!productId || !source) return null;
    const product = await catalog.getProduct(productId);
    const current = product.documents.filter((document) => document.status === 'current');
    const refs = await Promise.all(
      current.map((document) =>
        catalog
          .getDocumentSections(document.id)
          .then((response) =>
            response.items.map<SectionRef>((item) => ({
              documentId: document.id,
              documentType: document.document_type,
              sectionKey: item.section_key,
              heading: item.heading,
            })),
          )
          .catch(() => [] as SectionRef[]),
      ),
    );
    return { product, refs: refs.flat() };
  }, [catalog, productId, source]);

  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [pending, setPending] = useState(false);
  const [failNext, setFailNext] = useState(false);
  const nextId = useRef(1);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const scroll = useRef<ComponentRef<typeof ScrollView>>(null);

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
  }, []);

  const contextData = context.status === 'success' ? context.data : null;

  const ask = (question: string, { echo = true }: { echo?: boolean } = {}) => {
    const text = question.trim();
    if (!text || pending) return;
    if (echo) setMessages((list) => [...list, { id: nextId.current++, role: 'user', text }]);
    setInput('');
    setPending(true);
    const shouldFail = failNext;
    setFailNext(false);
    timer.current = setTimeout(() => {
      const reply: Message = shouldFail
        ? { id: nextId.current++, role: 'assistant', text: ERROR_TEXT, kind: 'error', retryOf: text }
        : (() => {
            const result = demoReply(text);
            return {
              id: nextId.current++,
              role: 'assistant',
              text: result.text,
              kind: result.kind,
              citations: resolveCitations(result, contextData?.refs ?? []),
            } satisfies Message;
          })();
      setMessages((list) => [...list, reply]);
      setPending(false);
    }, REPLY_DELAY_MS);
  };

  const clearContext = () => router.setParams({ productId: undefined, source: undefined });

  return (
    <Screen scroll={false} padded={false} edges={['top']} keyboardAvoiding>
      <View style={[styles.header, { borderBottomColor: colors.border.default, backgroundColor: colors.bg.surface }]}>
        <View style={styles.titleRow}>
          <Pressable accessibilityRole="button" accessibilityLabel="Geri" onPress={() => goBackOr('/')} style={styles.back} testID="assistant-back">
            <ChevronLeft size={26} color={colors.text.heading} />
          </Pressable>
          <View style={[styles.avatar, { backgroundColor: colors.hero.bg }]}>
            <Sparkles size={24} color={palette.teal500} />
          </View>
          <View style={styles.flex}>
            <AppText variant="h2" accessibilityRole="header">
              MediLens AI Asistan
            </AppText>
            <AppText variant="bodySm" color={colors.text.secondary}>
              Kaynak destekli ilaç bilgileri
            </AppText>
          </View>
        </View>
        {productId && source ? (
          <View style={[styles.context, { backgroundColor: colors.accent.soft }]} testID="assistant-context">
            <Link2 size={20} color={colors.accent.text} />
            <AppText variant="bodySm" color={colors.accent.text} style={styles.flex} numberOfLines={2}>
              <AppText variant="bodySm" weight={fontFamily.bold} color={colors.accent.text}>
                Bağlam:{' '}
              </AppText>
              {contextData
                ? `${contextData.product.brand_name} ${contextData.product.strength} · ${contextData.product.active_ingredients.map((i) => i.name).join(', ')}`
                : context.status === 'error'
                  ? 'yüklenemedi'
                  : 'yükleniyor...'}
            </AppText>
            {context.status === 'error' ? (
              <AppButton label="Tekrar Dene" variant="text" size="sm" onPress={context.reload} />
            ) : null}
            <Pressable accessibilityRole="button" accessibilityLabel="Bağlamı kaldır" onPress={clearContext} hitSlop={8} style={styles.closeContext}>
              <X size={22} color={colors.accent.text} />
            </Pressable>
          </View>
        ) : null}
      </View>

      <ScrollView
        ref={scroll}
        style={{ backgroundColor: colors.bg.base }}
        contentContainerStyle={styles.messages}
        onContentSizeChange={() => scroll.current?.scrollToEnd({ animated: false })}
        keyboardShouldPersistTaps="handled"
      >
        <View style={styles.demoNotice}>
          <DemoBadge label="Demo asistan" />
          <AppText variant="caption" color={colors.text.secondary} align="center">
            RAG altyapısı henüz yok; yanıtlar sabit metinlerdir. Verilen bilgiler doktor veya eczacı önerisinin yerine geçmez.
          </AppText>
        </View>
        <ChatBubble role="assistant" text={GREETING} />
        {messages.map((message) =>
          message.role === 'user' ? (
            <ChatBubble key={message.id} role="user" text={message.text} />
          ) : (
            <ChatBubble key={message.id} role="assistant" text={message.text} kind={message.kind} isDemo={message.kind !== 'error'}>
              {message.citations && message.citations.length > 0 ? (
                <View style={styles.citations}>
                  <AppText variant="bodySm" weight={fontFamily.semibold} color={colors.text.secondary}>
                    Kaynaklar
                  </AppText>
                  <View style={styles.citationRow}>
                    {message.citations.map((citation, index) => (
                      <SourceReference
                        key={`${citation.documentId}-${citation.sectionKey}`}
                        compact
                        index={index + 1}
                        title={`${DOCUMENT_TYPE_SHORT[citation.documentType]} · Bölüm ${citation.sectionKey}`}
                        onPress={() =>
                          router.push({
                            pathname: '/document/[id]',
                            params: { id: citation.documentId, source: source ?? settings.dataMode, section: citation.sectionKey },
                          })
                        }
                        accessibilityHint="İlgili belge bölümünü açar"
                      />
                    ))}
                  </View>
                </View>
              ) : null}
              {message.retryOf ? (
                <AppButton label="Tekrar Dene" size="md" onPress={() => ask(message.retryOf ?? '', { echo: false })} style={styles.retry} />
              ) : null}
            </ChatBubble>
          ),
        )}
        {pending ? (
          <View style={[styles.typing, { backgroundColor: colors.bg.surface, borderColor: colors.border.default }]} accessibilityLabel="Asistan yazıyor" testID="assistant-typing">
            <ActivityIndicator color={colors.accent.graphic} />
            <AppText variant="bodySm" color={colors.text.secondary}>
              Yanıt hazırlanıyor...
            </AppText>
          </View>
        ) : null}

        {!pending ? (
          <View style={styles.suggestions}>
            <AppText variant="bodySm" weight={fontFamily.semibold} color={colors.text.secondary}>
              Önerilen sorular
            </AppText>
            {SUGGESTED_QUESTIONS.map((question) => (
              <Pressable
                key={question}
                accessibilityRole="button"
                accessibilityLabel={question}
                onPress={() => ask(question)}
                style={({ pressed }) => [styles.suggestion, { borderColor: colors.accent.graphic, opacity: pressed ? 0.8 : 1 }]}
              >
                <AppText variant="body" weight={fontFamily.semibold} color={colors.accent.text}>
                  {question}
                </AppText>
              </Pressable>
            ))}
            <DemoBox title="Demo durumları">
              <AppButton
                label={failNext ? 'Sonraki yanıt hata verecek' : 'Yanıt hatası göster'}
                variant="secondary"
                size="sm"
                style={styles.flex}
                onPress={() => setFailNext((value) => !value)}
                testID="assistant-demo-error"
              />
            </DemoBox>
          </View>
        ) : null}
      </ScrollView>

      <View style={[styles.inputRow, { backgroundColor: colors.bg.surface, borderTopColor: colors.border.default }]}>
        <TextInput
          value={input}
          onChangeText={setInput}
          placeholder="İlaç hakkında bir soru yazın..."
          placeholderTextColor={colors.text.muted}
          accessibilityLabel="Soru yazın"
          maxFontSizeMultiplier={MAX_FONT_SCALE}
          maxLength={500}
          multiline
          onSubmitEditing={() => ask(input)}
          style={[type.body, styles.input, { borderColor: colors.border.strong, color: colors.text.primary, backgroundColor: colors.bg.base }]}
          testID="assistant-input"
        />
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Gönder"
          accessibilityState={{ disabled: !input.trim() || pending }}
          disabled={!input.trim() || pending}
          onPress={() => ask(input)}
          style={[styles.send, { backgroundColor: !input.trim() || pending ? colors.bg.subtle : colors.accent.fill }]}
          testID="assistant-send"
        >
          <SendHorizontal size={24} color={!input.trim() || pending ? colors.text.muted : colors.text.onAccent} />
        </Pressable>
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { paddingHorizontal: space.lg, paddingTop: space.md, paddingBottom: space.md, gap: space.md, borderBottomWidth: 1 },
  titleRow: { flexDirection: 'row', alignItems: 'center', gap: space.md },
  back: { width: hit.min, height: hit.min, alignItems: 'center', justifyContent: 'center' },
  avatar: { width: 48, height: 48, borderRadius: radius.md, alignItems: 'center', justifyContent: 'center' },
  context: { flexDirection: 'row', alignItems: 'center', gap: space.sm, borderRadius: radius.lg, paddingHorizontal: space.lg, paddingVertical: space.sm, minHeight: 52 },
  closeContext: { width: hit.min, height: hit.min, alignItems: 'center', justifyContent: 'center' },
  messages: { padding: space.lg, gap: space.lg, paddingBottom: space.x3 },
  demoNotice: { alignItems: 'center', gap: space.sm },
  citations: { gap: space.sm },
  citationRow: { flexDirection: 'row', flexWrap: 'wrap', gap: space.sm },
  retry: { alignSelf: 'flex-start' },
  typing: { flexDirection: 'row', alignItems: 'center', gap: space.sm, alignSelf: 'flex-start', borderWidth: 1, borderRadius: radius.lg, padding: space.md },
  suggestions: { gap: space.sm },
  suggestion: { borderWidth: 1, borderRadius: radius.md, paddingHorizontal: space.lg, paddingVertical: space.sm + 2, alignSelf: 'flex-start', minHeight: 44, justifyContent: 'center' },
  inputRow: { flexDirection: 'row', alignItems: 'flex-end', gap: space.md, padding: space.md, borderTopWidth: 1 },
  input: { flex: 1, borderWidth: 1, borderRadius: radius.lg, paddingHorizontal: space.lg, paddingVertical: space.md, maxHeight: 120, minHeight: hit.button },
  send: { width: hit.button, height: hit.button, borderRadius: radius.lg, alignItems: 'center', justifyContent: 'center' },
  flex: { flex: 1 },
});

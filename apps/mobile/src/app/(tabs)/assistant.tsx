import { router, useLocalSearchParams } from 'expo-router';
import { ChevronLeft, Link2, Search, SendHorizontal, Sparkles, Square, X } from 'lucide-react-native';
import { useEffect, useRef, useState } from 'react';
import type { ComponentRef } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, TextInput, View } from 'react-native';

import { medilensApi } from '@/api/medilensApi';
import type { AssistantAnswer, AssistantCitation } from '@/api/types';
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
import { ApiError } from '@/lib/http';
import { formatDate, parseUuid } from '@/lib/params';
import { useRouteSource } from '@/lib/useRouteSource';
import { useSettings } from '@/settings/SettingsProvider';
import type { DataMode } from '@/settings/SettingsProvider';
import { useTheme } from '@/theme/ThemeProvider';
import { MAX_FONT_SCALE, fontFamily, hit, palette, radius, space, type } from '@/theme/tokens';

const REPLY_DELAY_MS = 700;
const MAX_QUESTION = 500;

type Message = {
  id: number;
  role: 'user' | 'assistant';
  text: string;
  kind?: ChatBubbleKind;
  /** Demo mode: section references resolved from the loaded context. */
  citations?: SectionRef[];
  /** API mode: the backend answer (excerpts, statements, structured citations). */
  answer?: AssistantAnswer;
  retryOf?: string;
};

const DEMO_GREETING =
  'Merhaba! Bu asistan şu an demo modunda çalışır: sorularınızı resmi belgelerdeki ilgili bölümlere yönlendirir. ' +
  'Teşhis koymam ve kişisel doz önermem.';
const API_GREETING =
  'Merhaba! Sorularınızı seçili ilacın doğrulanmış resmî KÜB ve Kullanma Talimatı belgelerinden, ilgili bölümleri ' +
  'alıntılayarak yanıtlarım. Teşhis koymam ve kişisel doz önermem.';
const DEMO_ERROR_TEXT = 'Sorunuz kaydedildi. Biraz sonra tekrar deneyin; ilaç bilgilerine detay ekranından ulaşabilirsiniz.';

function errorText(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'network_error') return 'Sunucuya ulaşılamadı. Bağlantınızı kontrol edip tekrar deneyin.';
    if (error.code === 'timeout' || error.code === 'assistant_timeout') return 'Yanıt zamanında hazırlanamadı. Tekrar deneyin.';
    if (error.status === 404) return 'Seçili ilaç bulunamadı. Lütfen ilacı yeniden seçin.';
    if (error.status === 422) return 'Soru geçersiz. 3–500 karakter arasında bir soru yazın.';
  }
  return 'Yanıt alınamadı. Biraz sonra tekrar deneyin.';
}

function answerKind(answer: AssistantAnswer): ChatBubbleKind {
  if (answer.status === 'answered') return 'answer';
  if (answer.status === 'refused') return 'refusal';
  return 'unavailable';
}

function modeTag(answer: AssistantAnswer): string | undefined {
  if (answer.status !== 'answered') return undefined;
  return answer.mode === 'llm' ? 'Kaynaklı otomatik özet' : 'Belge alıntısı · yapay zekâ üretimi değil';
}

function citationTitle(citation: AssistantCitation): string {
  return `${DOCUMENT_TYPE_SHORT[citation.document_type]} · Bölüm ${citation.section_key}`;
}

function citationMeta(citation: AssistantCitation): string {
  const parts = [citation.section_heading];
  if (citation.document_version) parts.push(`Sürüm ${citation.document_version}`);
  const published = formatDate(citation.publication_date);
  if (published) parts.push(`Yayım ${published}`);
  if (citation.page_number) parts.push(`s. ${citation.page_number}`);
  return parts.join(' · ');
}

function openSection(documentId: string, sectionKey: string, source: DataMode) {
  router.push({ pathname: '/document/[id]', params: { id: documentId, source, section: sectionKey } });
}

/** Answer body for API mode: verbatim excerpts / statements, notices and source cards. */
function ApiAnswerBody({ answer }: { answer: AssistantAnswer }) {
  const { colors } = useTheme();
  const index = new Map(answer.citations.map((citation, position) => [citation.id, position + 1]));
  return (
    <View style={styles.answerBody} testID="assistant-answer">
      {answer.excerpts.map((excerpt) => (
        <View key={excerpt.citation_id} style={[styles.excerpt, { borderLeftColor: colors.accent.graphic }]}>
          <AppText variant="body">{excerpt.text}</AppText>
          <AppText variant="caption" color={colors.text.secondary}>
            Kaynak {index.get(excerpt.citation_id)}
          </AppText>
        </View>
      ))}
      {answer.statements.map((statement) => (
        <AppText key={statement.text} variant="body">
          {statement.text}{' '}
          <AppText variant="caption" color={colors.text.secondary}>
            [{statement.citation_ids.map((id) => index.get(id)).join(', ')}]
          </AppText>
        </AppText>
      ))}
      {answer.notices.map((notice) => (
        <AppText key={notice} variant="caption" color={colors.status.warning.fg}>
          {notice}
        </AppText>
      ))}
      {answer.citations.length > 0 ? (
        <View style={styles.citations}>
          <AppText variant="bodySm" weight={fontFamily.semibold} color={colors.text.secondary}>
            {answer.status === 'answered' ? 'Kaynaklar' : 'İlgili resmî bölümler'}
          </AppText>
          {answer.citations.map((citation, position) => (
            <SourceReference
              key={citation.id}
              index={position + 1}
              title={citationTitle(citation)}
              meta={citationMeta(citation)}
              onPress={() => openSection(citation.document_id, citation.section_key, 'api')}
              accessibilityHint="İlgili belge bölümünü açar"
              testID={`assistant-source-${position + 1}`}
            />
          ))}
        </View>
      ) : null}
      <AppText variant="caption" color={colors.text.secondary}>
        {answer.disclaimer}
      </AppText>
    </View>
  );
}

/** 08 · AI Asistan — API mode: source-grounded backend; demo mode: deterministic demo replies. */
export default function AssistantScreen() {
  const { settings } = useSettings();
  const params = useLocalSearchParams<{ productId?: string; source?: string }>();
  const productId = parseUuid(params.productId);
  const source = useRouteSource(params.source);
  const mode: DataMode = source ?? settings.dataMode;
  // A new product starts a new conversation (state reset), and cancels any pending request.
  return <Conversation key={`${mode}:${productId ?? 'none'}`} mode={mode} productId={productId} hasSource={source !== null} />;
}

function Conversation({ mode, productId, hasSource }: { mode: DataMode; productId: string | null; hasSource: boolean }) {
  const { colors } = useTheme();
  const catalog = useCatalog(mode);
  const isDemo = mode === 'demo';

  const context = useResource(async () => {
    if (!productId || !hasSource) return null;
    const product = await catalog.getProduct(productId);
    if (mode !== 'demo') return { product, refs: [] as SectionRef[] };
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
  }, [catalog, productId, hasSource, mode]);

  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [pending, setPending] = useState(false);
  const [failNext, setFailNext] = useState(false);
  const nextId = useRef(1);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const controller = useRef<AbortController | null>(null);
  const scroll = useRef<ComponentRef<typeof ScrollView>>(null);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
      controller.current?.abort(); // leaving the screen cancels a running request
    },
    [],
  );

  const contextData = context.status === 'success' ? context.data : null;
  const canAskApi = !isDemo && productId !== null && hasSource;

  const push = (message: Omit<Message, 'id'>) => setMessages((list) => [...list, { ...message, id: nextId.current++ }]);

  const askDemo = (text: string) => {
    const shouldFail = failNext;
    setFailNext(false);
    timer.current = setTimeout(() => {
      if (shouldFail) {
        push({ role: 'assistant', text: DEMO_ERROR_TEXT, kind: 'error', retryOf: text });
      } else {
        const result = demoReply(text);
        push({ role: 'assistant', text: result.text, kind: result.kind, citations: resolveCitations(result, contextData?.refs ?? []) });
      }
      setPending(false);
    }, REPLY_DELAY_MS);
  };

  const askApi = async (text: string) => {
    if (!productId) return;
    const request = new AbortController();
    controller.current = request;
    try {
      const answer = await medilensApi.askAssistant(productId, text, { signal: request.signal });
      if (request.signal.aborted) return;
      push({ role: 'assistant', text: answer.message, kind: answerKind(answer), answer });
    } catch (error) {
      if (request.signal.aborted || (error instanceof ApiError && error.code === 'aborted')) return;
      // Never fall back to demo answers: show the failure with a retry.
      push({ role: 'assistant', text: errorText(error), kind: 'error', retryOf: text });
    } finally {
      if (controller.current === request) {
        controller.current = null;
        setPending(false);
      }
    }
  };

  const ask = (question: string, { echo = true }: { echo?: boolean } = {}) => {
    const text = question.trim().slice(0, MAX_QUESTION);
    if (!text || pending) return;
    if (!isDemo && !canAskApi) return;
    if (echo) push({ role: 'user', text });
    setInput('');
    setPending(true);
    if (isDemo) askDemo(text);
    else void askApi(text);
  };

  const cancel = () => {
    controller.current?.abort();
    controller.current = null;
    setPending(false);
    push({ role: 'assistant', text: 'İstek iptal edildi.', kind: 'unavailable' });
  };

  const clearContext = () => router.setParams({ productId: undefined, source: undefined });
  const sendDisabled = !input.trim() || pending || (!isDemo && !canAskApi);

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
        {productId && hasSource ? (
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
            {context.status === 'error' ? <AppButton label="Tekrar Dene" variant="text" size="sm" onPress={context.reload} /> : null}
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
          {isDemo ? (
            <>
              <DemoBadge label="Demo asistan" />
              <AppText variant="caption" color={colors.text.secondary} align="center">
                RAG altyapısı henüz yok; yanıtlar sabit metinlerdir. Verilen bilgiler doktor veya eczacı önerisinin yerine geçmez.
              </AppText>
            </>
          ) : (
            <AppText variant="caption" color={colors.text.secondary} align="center" testID="assistant-api-notice">
              Yanıtlar yalnızca seçili ilacın doğrulanmış resmî belgelerinden alınır; doktor veya eczacı önerisinin yerine geçmez.
            </AppText>
          )}
        </View>
        <ChatBubble role="assistant" text={isDemo ? DEMO_GREETING : API_GREETING} />
        {!isDemo && !canAskApi ? (
          <View style={styles.selectProduct} testID="assistant-select-product">
            <AppText variant="body" color={colors.text.secondary}>
              Soru sorabilmek için önce bir ilaç seçin. Yanıtlar o ilacın resmî belgelerinden alınır.
            </AppText>
            <AppButton label="İlaç ara" icon={Search} variant="secondary" size="md" onPress={() => router.push('/search')} />
          </View>
        ) : null}
        {messages.map((message) =>
          message.role === 'user' ? (
            <ChatBubble key={message.id} role="user" text={message.text} />
          ) : (
            <ChatBubble
              key={message.id}
              role="assistant"
              text={message.text}
              kind={message.kind}
              isDemo={isDemo && message.kind !== 'error'}
              tag={message.answer ? modeTag(message.answer) : undefined}
            >
              {message.answer ? <ApiAnswerBody answer={message.answer} /> : null}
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
                        onPress={() => openSection(citation.documentId, citation.sectionKey, mode)}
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
              {isDemo ? 'Yanıt hazırlanıyor...' : 'Resmî belgeler aranıyor...'}
            </AppText>
            {!isDemo ? (
              <Pressable accessibilityRole="button" accessibilityLabel="İsteği durdur" onPress={cancel} hitSlop={8} style={styles.stop} testID="assistant-cancel">
                <Square size={16} color={colors.text.secondary} />
              </Pressable>
            ) : null}
          </View>
        ) : null}

        {!pending && (isDemo || canAskApi) ? (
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
            {isDemo ? (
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
            ) : null}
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
          maxLength={MAX_QUESTION}
          multiline
          onSubmitEditing={() => ask(input)}
          style={[type.body, styles.input, { borderColor: colors.border.strong, color: colors.text.primary, backgroundColor: colors.bg.base }]}
          testID="assistant-input"
        />
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Gönder"
          accessibilityState={{ disabled: sendDisabled }}
          disabled={sendDisabled}
          onPress={() => ask(input)}
          style={[styles.send, { backgroundColor: sendDisabled ? colors.bg.subtle : colors.accent.fill }]}
          testID="assistant-send"
        >
          <SendHorizontal size={24} color={sendDisabled ? colors.text.muted : colors.text.onAccent} />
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
  selectProduct: { gap: space.md, alignItems: 'flex-start' },
  answerBody: { gap: space.md },
  excerpt: { borderLeftWidth: 3, paddingLeft: space.md, gap: space.xs },
  citations: { gap: space.sm },
  citationRow: { flexDirection: 'row', flexWrap: 'wrap', gap: space.sm },
  retry: { alignSelf: 'flex-start' },
  typing: { flexDirection: 'row', alignItems: 'center', gap: space.sm, alignSelf: 'flex-start', borderWidth: 1, borderRadius: radius.lg, padding: space.md },
  stop: { width: hit.min, height: hit.min, alignItems: 'center', justifyContent: 'center' },
  suggestions: { gap: space.sm },
  suggestion: { borderWidth: 1, borderRadius: radius.md, paddingHorizontal: space.lg, paddingVertical: space.sm + 2, alignSelf: 'flex-start', minHeight: 44, justifyContent: 'center' },
  inputRow: { flexDirection: 'row', alignItems: 'flex-end', gap: space.md, padding: space.md, borderTopWidth: 1 },
  input: { flex: 1, borderWidth: 1, borderRadius: radius.lg, paddingHorizontal: space.lg, paddingVertical: space.md, maxHeight: 120, minHeight: hit.button },
  send: { width: hit.button, height: hit.button, borderRadius: radius.lg, alignItems: 'center', justifyContent: 'center' },
  flex: { flex: 1 },
});

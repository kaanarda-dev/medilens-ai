import type { LucideIcon } from 'lucide-react-native';
import { CircleAlert, CircleCheck, Info, ScanBarcode } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppButton } from '@/components/AppButton';
import { AppText } from '@/components/AppText';
import { ConfirmDialog } from '@/components/ConfirmDialog';
import { WarningCard } from '@/components/WarningCard';
import type { FlowState } from '@/features/barcode/scannerMachine';
import { NOT_FOUND_TITLE } from '@/features/barcode/lookup';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, space } from '@/theme/tokens';

export const AUTHENTICITY_NOTE =
  'Barkod okuma, ürünün orijinal olduğunu doğrulamaz ve İlaç Takip Sistemi (İTS) sorgusu değildir.';

type ResultFlow = Exclude<FlowState, { status: 'ready' } | { status: 'processing' }>;

type ScanResultSheetProps = {
  flow: ResultFlow | null;
  onOpenProduct: () => void;
  onRescan: () => void;
  onRetry: () => void;
  onManual: () => void;
  onSearch: () => void;
};

function decodedLabel(origin: ResultFlow['origin']): string {
  if (origin === 'manual') return 'GTIN elle girildi';
  if (origin === 'demo') return 'Demo kodu okundu (kurgusal)';
  return 'Kod çözüldü';
}

/** One line of the "what was actually checked" list: decoded · found · not verified. */
function CheckLine({ icon: Icon, color, text, testID }: { icon: LucideIcon; color: string; text: string; testID?: string }) {
  return (
    <View style={styles.checkLine} testID={testID}>
      <Icon size={18} color={color} />
      <AppText variant="bodySm" style={styles.flex}>
        {text}
      </AppText>
    </View>
  );
}

/**
 * Bottom sheet for scan results. It always separates the three things users may confuse:
 * the code was decoded · the product exists in the (MediLens or demo) catalogue · authenticity
 * was NOT verified (no İTS connection).
 */
export function ScanResultSheet({ flow, onOpenProduct, onRescan, onRetry, onManual, onSearch }: ScanResultSheetProps) {
  const { colors } = useTheme();
  const ok = colors.status.success.fg;
  const muted = colors.text.secondary;

  if (!flow) {
    return <ConfirmDialog visible={false} variant="sheet" title="" primaryLabel="" onPrimary={onRescan} onDismiss={onRescan} />;
  }

  const notVerified = <CheckLine icon={Info} color={muted} text="Orijinallik doğrulaması yapılmadı" testID="check-authenticity" />;

  switch (flow.status) {
    case 'product_found': {
      const { product, mode, gtin } = flow;
      return (
        <ConfirmDialog
          visible
          variant="sheet"
          title={mode === 'demo' ? 'Barkod okundu (demo)' : 'Ürün bulundu'}
          primaryLabel="Ürün bilgisini aç"
          secondaryLabel="Tekrar tara"
          onPrimary={onOpenProduct}
          onDismiss={onRescan}
        >
          <View style={styles.body} testID="scan-result-found">
            <View style={styles.checkLine}>
              <ScanBarcode size={20} color={colors.accent.text} />
              <AppText variant="body" weight={fontFamily.semibold} style={styles.flex}>
                {product.brand_name} {product.strength} · {product.pharmaceutical_form}
              </AppText>
            </View>
            <AppText variant="caption" color={muted}>
              GTIN {gtin} {mode === 'demo' ? '· kurgusal demo kaydı' : '· MediLens veri tabanı kaydı'}
            </AppText>
            <CheckLine icon={CircleCheck} color={ok} text={decodedLabel(flow.origin)} />
            <CheckLine
              icon={CircleCheck}
              color={ok}
              text={mode === 'demo' ? 'Ürün demo kataloğunda bulundu' : 'Ürün MediLens veri tabanında bulundu'}
            />
            {notVerified}
            <WarningCard tone="info" inline title="Not:">
              {AUTHENTICITY_NOTE}
            </WarningCard>
          </View>
        </ConfirmDialog>
      );
    }
    case 'product_not_found':
      return (
        <ConfirmDialog
          visible
          variant="sheet"
          title={NOT_FOUND_TITLE}
          primaryLabel="Tekrar tara"
          secondaryLabel="Barkodu elle gir"
          onPrimary={onRescan}
          onSecondary={onManual}
          onDismiss={onRescan}
        >
          <View style={styles.body} testID="scan-result-not-found">
            <CheckLine icon={CircleCheck} color={ok} text={`${decodedLabel(flow.origin)} · GTIN ${flow.gtin}`} />
            <CheckLine
              icon={Info}
              color={muted}
              text={flow.mode === 'demo' ? 'Demo kataloğunda kayıt yok' : 'MediLens veri tabanında kayıt yok'}
            />
            <AppText variant="bodySm" color={muted}>
              Bu, ürünün sahte, güvensiz veya geçersiz olduğu anlamına gelmez; yalnızca kaydın henüz veri
              tabanımızda bulunmadığını gösterir.
            </AppText>
            <AppButton label="İlaç adıyla ara" variant="text" size="sm" onPress={onSearch} testID="scan-result-search" />
          </View>
        </ConfirmDialog>
      );
    case 'invalid_code':
      return (
        <ConfirmDialog
          visible
          variant="sheet"
          title="Kod yorumlanamadı"
          primaryLabel="Tekrar tara"
          secondaryLabel="Barkodu elle gir"
          onPrimary={onRescan}
          onSecondary={onManual}
          onDismiss={onRescan}
        >
          <View style={styles.body} testID="scan-result-invalid">
            <CheckLine icon={CircleAlert} color={colors.status.error.fg} text={flow.message} />
            <AppText variant="caption" color={muted}>
              Desteklenen kodlar: GS1 Karekod (DataMatrix) ve EAN-13.
            </AppText>
          </View>
        </ConfirmDialog>
      );
    case 'network_error':
      return (
        <ConfirmDialog
          visible
          variant="sheet"
          title="Ürün sorgulanamadı"
          primaryLabel="Tekrar dene"
          secondaryLabel="Vazgeç"
          onPrimary={onRetry}
          onDismiss={onRescan}
        >
          <View style={styles.body} testID="scan-result-network">
            <CheckLine icon={CircleCheck} color={ok} text={`${decodedLabel(flow.origin)} · GTIN ${flow.gtin}`} />
            <CheckLine icon={CircleAlert} color={colors.status.error.fg} text={flow.message} />
            <AppText variant="caption" color={muted}>
              Demo verisine geçilmez; sonuç yalnızca sunucudan alınır.
            </AppText>
          </View>
        </ConfirmDialog>
      );
  }
}

const styles = StyleSheet.create({
  body: { gap: space.sm },
  checkLine: { flexDirection: 'row', gap: space.sm, alignItems: 'center' },
  flex: { flex: 1 },
});

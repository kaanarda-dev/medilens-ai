/**
 * Vector illustrations reproduced from the design (package box with teal band and text bars,
 * GS1 DataMatrix pattern, "not recognised" dashed frame). Drawn with Views / SVG — no images.
 */
import { X } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';
import Svg, { Rect } from 'react-native-svg';

import { useTheme } from '@/theme/ThemeProvider';
import { palette, radius } from '@/theme/tokens';

/** Medication box: teal top band, navy title bar, grey text bars, optional barcode. */
export function PackageIllustration({
  width = 160,
  tilt = 0,
  barcode = false,
  lines = 2,
}: {
  width?: number;
  tilt?: number;
  barcode?: boolean;
  lines?: 1 | 2 | 3;
}) {
  const height = width * 0.72;
  return (
    <View
      accessible={false}
      importantForAccessibility="no-hide-descendants"
      style={[
        styles.box,
        { width, height, borderRadius: width * 0.08, transform: [{ rotate: `${tilt}deg` }] },
      ]}
    >
      <View style={[styles.band, { height: height * 0.24 }]} />
      <View style={{ padding: width * 0.09, gap: width * 0.05 }}>
        <View style={[styles.bar, { width: '72%', height: width * 0.06, backgroundColor: palette.navy }]} />
        {lines >= 2 ? <View style={[styles.bar, { width: '42%', height: width * 0.045, backgroundColor: palette.barMid }]} /> : null}
        {lines >= 3 ? <View style={[styles.bar, { width: '30%', height: width * 0.045, backgroundColor: palette.barLight }]} /> : null}
        {barcode ? (
          <View style={styles.barcode}>
            {[2, 1, 3, 1, 2, 1, 1, 3, 1, 2, 1, 2].map((w, index) => (
              <View key={index} style={{ width: w, height: width * 0.11, backgroundColor: palette.navy, marginRight: 2 }} />
            ))}
          </View>
        ) : null}
      </View>
    </View>
  );
}

/** Deterministic DataMatrix-like pattern (decorative, not a real code). */
export function DataMatrixIllustration({ size = 150 }: { size?: number }) {
  const cells = 14;
  const cell = size / cells;
  const squares: { x: number; y: number }[] = [];
  for (let y = 0; y < cells; y += 1) {
    for (let x = 0; x < cells; x += 1) {
      const border = x === 0 || y === cells - 1 || (y === 0 && x % 2 === 0) || (x === cells - 1 && y % 2 === 1);
      const inner = ((x * 7 + y * 11 + x * y) % 5) < 2;
      if (border || (x > 0 && y < cells - 1 && x < cells - 1 && y > 0 && inner)) squares.push({ x, y });
    }
  }
  return (
    <View importantForAccessibility="no-hide-descendants" accessibilityElementsHidden>
      <Svg width={size} height={size}>
        {squares.map(({ x, y }) => (
          <Rect key={`${x}-${y}`} x={x * cell} y={y * cell} width={cell} height={cell} fill={palette.navy} />
        ))}
      </Svg>
    </View>
  );
}

/** Red dashed frame with an × badge (05c · İlaç tanınamadı). */
export function NotRecognizedIllustration() {
  const { colors } = useTheme();
  return (
    <View
      accessible={false}
      importantForAccessibility="no-hide-descendants"
      style={[styles.notFound, { backgroundColor: colors.status.error.bg }]}
    >
      <View style={[styles.dashed, { borderColor: colors.status.error.fg }]} />
      <View style={[styles.xBadge, { backgroundColor: colors.bg.surface, borderColor: colors.status.error.border }]}>
        <X size={22} color={colors.status.error.fg} strokeWidth={2.4} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { backgroundColor: palette.paper, overflow: 'hidden', borderWidth: 1, borderColor: palette.paperBorder },
  band: { backgroundColor: palette.teal500 },
  bar: { borderRadius: radius.full },
  barcode: { flexDirection: 'row', marginTop: 4 },
  notFound: { width: 132, height: 132, borderRadius: 32, alignItems: 'center', justifyContent: 'center' },
  dashed: { width: 74, height: 56, borderWidth: 2, borderStyle: 'dashed', borderRadius: 8 },
  xBadge: {
    position: 'absolute',
    right: 22,
    bottom: 22,
    width: 38,
    height: 38,
    borderRadius: 19,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
});

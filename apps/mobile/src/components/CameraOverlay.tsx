import type { ReactNode } from 'react';
import { useEffect, useState } from 'react';
import { Animated, Easing, StyleSheet, View } from 'react-native';

import { useTheme } from '@/theme/ThemeProvider';
import { motion, palette } from '@/theme/tokens';

type CameraOverlayProps = {
  /** package: 300×220 r26 white corners · barcode: 240×240 r28 teal corners. */
  mode: 'package' | 'barcode';
  children?: ReactNode;
  animating?: boolean;
};

const FRAMES = {
  package: { width: 300, height: 220, radius: 26 },
  barcode: { width: 240, height: 240, radius: 28 },
} as const;

/**
 * Scan frame with corner brackets and a sweeping scan line (2.8 s loop). With reduced
 * motion the line stays static in the middle.
 */
export function CameraOverlay({ mode, children, animating = true }: CameraOverlayProps) {
  const { reduceMotion } = useTheme();
  const frame = FRAMES[mode];
  const cornerColor = mode === 'package' ? palette.white : palette.teal500;
  const [progress] = useState(() => new Animated.Value(0.5));

  useEffect(() => {
    if (reduceMotion || !animating) {
      progress.setValue(0.5);
      return;
    }
    progress.setValue(0);
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(progress, { toValue: 1, duration: motion.scanLoop / 2, easing: Easing.inOut(Easing.ease), useNativeDriver: true }),
        Animated.timing(progress, { toValue: 0, duration: motion.scanLoop / 2, easing: Easing.inOut(Easing.ease), useNativeDriver: true }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [reduceMotion, animating, progress]);

  const corner = (position: object, rotate: string) => (
    <View
      style={[
        styles.corner,
        position,
        { borderColor: cornerColor, borderTopLeftRadius: frame.radius, transform: [{ rotate }] },
      ]}
    />
  );

  return (
    <View
      style={[styles.frame, { width: frame.width, height: frame.height }]}
      accessible
      accessibilityLabel={mode === 'package' ? 'Tarama çerçevesi' : 'Karekod tarama çerçevesi'}
      testID={`camera-overlay-${mode}`}
    >
      <View style={StyleSheet.absoluteFill}>{children}</View>
      {corner({ top: 0, left: 0 }, '0deg')}
      {corner({ top: 0, right: 0 }, '90deg')}
      {corner({ bottom: 0, right: 0 }, '180deg')}
      {corner({ bottom: 0, left: 0 }, '270deg')}
      <Animated.View
        style={[
          styles.line,
          {
            transform: [
              {
                translateY: progress.interpolate({
                  inputRange: [0, 1],
                  outputRange: [frame.height * 0.12, frame.height * 0.88],
                }),
              },
            ],
          },
        ]}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  frame: { alignItems: 'center', justifyContent: 'center' },
  corner: {
    position: 'absolute',
    width: 52,
    height: 52,
    borderTopWidth: 5,
    borderLeftWidth: 5,
  },
  line: {
    position: 'absolute',
    top: 0,
    left: 24,
    right: 24,
    height: 3,
    borderRadius: 2,
    backgroundColor: palette.teal500,
  },
});

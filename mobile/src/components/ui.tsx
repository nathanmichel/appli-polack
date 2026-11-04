// Composants d'interface partagés par les écrans (reprennent les maquettes validées).

import type { UseQueryResult } from '@tanstack/react-query';
import { Link, type Href } from 'expo-router';
import type { ReactNode } from 'react';
import {
  ActivityIndicator,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
  type StyleProp,
  type TextProps,
  type TextStyle,
  type ViewStyle,
} from 'react-native';

import { ApiError } from '@/api/client';
import type { Decompte, VoteGroupe } from '@/api/types';
import { initials, isAdopted, positionLabel, resultLabel, voteShares } from '@/lib/format';
import { colors, fonts, MIN_TOUCH, radius } from '@/theme';

// --- Texte -------------------------------------------------------------------

type Variant = 'title' | 'heading' | 'subheading' | 'body' | 'bodyStrong' | 'small' | 'smallStrong';

const variants: Record<Variant, TextStyle> = {
  title: { fontFamily: fonts.extrabold, fontSize: 26, lineHeight: 31, color: colors.ink, letterSpacing: -0.3 },
  heading: { fontFamily: fonts.bold, fontSize: 18, lineHeight: 24, color: colors.ink },
  subheading: { fontFamily: fonts.bold, fontSize: 14, lineHeight: 19, color: colors.text },
  body: { fontFamily: fonts.regular, fontSize: 15, lineHeight: 21, color: colors.text },
  bodyStrong: { fontFamily: fonts.semibold, fontSize: 16, lineHeight: 22, color: colors.ink },
  small: { fontFamily: fonts.regular, fontSize: 13, lineHeight: 18, color: colors.muted },
  smallStrong: { fontFamily: fonts.bold, fontSize: 13, lineHeight: 18, color: colors.text },
};

export function T({ variant = 'body', style, ...props }: TextProps & { variant?: Variant }) {
  return <Text {...props} style={[variants[variant], style]} />;
}

// --- Mise en page ------------------------------------------------------------

export function Card({ children, style }: { children: ReactNode; style?: StyleProp<ViewStyle> }) {
  return <View style={[styles.card, style]}>{children}</View>;
}

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card style={styles.section}>
      <T variant="heading" accessibilityRole="header">
        {title}
      </T>
      {children}
    </Card>
  );
}

export function Screen({ children, onRefresh, refreshing = false }: { children: ReactNode; onRefresh?: () => void; refreshing?: boolean }) {
  return (
    <ScrollView
      style={styles.screen}
      contentContainerStyle={styles.screenContent}
      refreshControl={onRefresh ? <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.accent} /> : undefined}
    >
      {children}
    </ScrollView>
  );
}

/** Affiche le chargement, l'erreur (avec « Réessayer ») ou le contenu d'une requête. */
export function QueryState<D>({ query, children }: { query: UseQueryResult<D>; children: (data: D) => ReactNode }) {
  if (query.isPending) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator color={colors.accent} />
      </View>
    );
  }
  if (query.isError) {
    const message = query.error instanceof ApiError ? query.error.message : 'Une erreur est survenue.';
    return (
      <View style={styles.centered}>
        <T style={styles.centerText}>{message}</T>
        <Pressable accessibilityRole="button" onPress={() => query.refetch()} style={styles.button}>
          <T variant="bodyStrong" style={{ color: colors.accent }}>
            Réessayer
          </T>
        </Pressable>
      </View>
    );
  }
  return <>{children(query.data)}</>;
}

// --- Liens ---------------------------------------------------------------------

export function LinkRow({ href, title, subtitle, last = false }: { href: Href; title: string; subtitle?: string; last?: boolean }) {
  return (
    <Link href={href} asChild>
      <Pressable accessibilityRole="link" style={StyleSheet.flatten([styles.linkRow, !last && styles.divider])}>
        <T variant="bodyStrong">{title}</T>
        {subtitle ? <T variant="small">{subtitle}</T> : null}
      </Pressable>
    </Link>
  );
}

export function MoreLink({ href, label }: { href: Href; label: string }) {
  return (
    <Link href={href} asChild>
      <Pressable accessibilityRole="link" style={styles.moreLink}>
        <T variant="bodyStrong" style={{ color: colors.accent }}>
          {label} ›
        </T>
      </Pressable>
    </Link>
  );
}

// --- Votes ---------------------------------------------------------------------

export function VoteBar({ counts, height = 10 }: { counts: Pick<Decompte, 'pour' | 'contre' | 'abstention'>; height?: number }) {
  const shares = voteShares(counts);
  return (
    <View
      accessible
      accessibilityLabel={`${counts.pour ?? 0} pour, ${counts.contre ?? 0} contre, ${counts.abstention ?? 0} abstentions`}
      style={[styles.bar, { height, borderRadius: height / 2 }]}
    >
      <View style={{ width: `${shares.pour}%`, backgroundColor: colors.pourBar }} />
      <View style={{ width: `${shares.contre}%`, backgroundColor: colors.contreBar }} />
      <View style={{ width: `${shares.abstention}%`, backgroundColor: colors.abstention }} />
    </View>
  );
}

export function VoteCounts({ counts }: { counts: Decompte }) {
  return (
    <View style={styles.counts}>
      <T variant="small" style={{ color: colors.text }}>
        <T variant="smallStrong" style={{ color: colors.pourText }}>
          {counts.pour ?? 0}
        </T>{' '}
        pour
      </T>
      <T variant="small" style={{ color: colors.text }}>
        <T variant="smallStrong" style={{ color: colors.contreText }}>
          {counts.contre ?? 0}
        </T>{' '}
        contre
      </T>
      {counts.abstention ? (
        <T variant="small" style={{ color: colors.text }}>
          <T variant="smallStrong">{counts.abstention}</T> abstention{counts.abstention > 1 ? 's' : ''}
        </T>
      ) : null}
    </View>
  );
}

export function ResultText({ resultat, size = 13 }: { resultat: string | null; size?: number }) {
  return (
    <T style={{ fontFamily: fonts.bold, fontSize: size, color: isAdopted(resultat) ? colors.pourText : colors.contreText }}>
      {resultLabel(resultat)}
    </T>
  );
}

export function GroupDot({ color, size = 10 }: { color: string | null; size?: number }) {
  return <View style={{ width: size, height: size, borderRadius: size / 2, backgroundColor: color ?? colors.abstention }} />;
}

export function GroupVoteRow({ group }: { group: VoteGroupe }) {
  return (
    <View style={styles.groupRow}>
      <View style={styles.groupName}>
        <GroupDot color={group.couleur} />
        <T variant="smallStrong" style={{ color: colors.ink }} numberOfLines={1}>
          {group.sigle ?? 'Sans groupe'}
        </T>
      </View>
      <View style={{ flex: 1 }}>
        <VoteBar counts={group} height={8} />
      </View>
      <T variant="small" style={styles.groupCounts}>
        {group.pour} · {group.contre} · {group.abstention}
      </T>
    </View>
  );
}

export function VoteLegend() {
  return (
    <View style={styles.counts}>
      {[
        ['Pour', colors.pourBar],
        ['Contre', colors.contreBar],
        ['Abstention', colors.abstention],
      ].map(([label, color]) => (
        <View key={label} style={styles.legendItem}>
          <View style={{ width: 10, height: 10, borderRadius: 2, backgroundColor: color }} />
          <T variant="small" style={{ fontSize: 12, color: colors.text }}>
            {label}
          </T>
        </View>
      ))}
    </View>
  );
}

export function PositionBadge({ position }: { position: string }) {
  const tone =
    position === 'pour'
      ? { color: colors.pourText, backgroundColor: colors.pourSoft }
      : position === 'contre'
        ? { color: colors.contreText, backgroundColor: colors.contreSoft }
        : { color: colors.text, backgroundColor: colors.ground };
  return (
    <View style={[styles.badge, { backgroundColor: tone.backgroundColor }]}>
      <T variant="smallStrong" style={{ color: tone.color }}>
        {positionLabel(position)}
      </T>
    </View>
  );
}

export function Pill({ label, color, background }: { label: string; color: string; background: string }) {
  return (
    <View style={[styles.pill, { backgroundColor: background }]}>
      <T variant="smallStrong" style={{ color }}>
        {label}
      </T>
    </View>
  );
}

export function Avatar({ name, size = 72 }: { name: string; size?: number }) {
  return (
    <View
      accessible
      accessibilityLabel={`Initiales de ${name}`}
      style={[styles.avatar, { width: size, height: size, borderRadius: size / 2 }]}
    >
      <T style={{ fontFamily: fonts.extrabold, fontSize: size / 3, color: colors.accent }}>{initials(name)}</T>
    </View>
  );
}

export function Stat({ value, label }: { value: string; label: string }) {
  return (
    <View style={styles.stat}>
      <T style={{ fontFamily: fonts.bold, fontSize: 22, color: colors.ink }}>{value}</T>
      <T variant="small" style={{ color: colors.text }}>
        {label}
      </T>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.ground },
  screenContent: { padding: 16, gap: 14, paddingBottom: 32 },
  card: { backgroundColor: colors.surface, borderColor: colors.border, borderWidth: 1, borderRadius: radius.card },
  section: { padding: 16, gap: 10 },
  centered: { padding: 32, alignItems: 'center', gap: 12 },
  centerText: { textAlign: 'center' },
  button: { minHeight: MIN_TOUCH, justifyContent: 'center', paddingHorizontal: 16 },
  linkRow: { paddingVertical: 12, paddingHorizontal: 16, gap: 3, minHeight: MIN_TOUCH, justifyContent: 'center' },
  divider: { borderBottomWidth: 1, borderBottomColor: colors.border },
  moreLink: { minHeight: MIN_TOUCH, justifyContent: 'center' },
  bar: { flexDirection: 'row', overflow: 'hidden', backgroundColor: colors.border },
  counts: { flexDirection: 'row', flexWrap: 'wrap', gap: 14 },
  legendItem: { flexDirection: 'row', alignItems: 'center', gap: 5 },
  groupRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  groupName: { width: 78, flexDirection: 'row', alignItems: 'center', gap: 6 },
  groupCounts: { width: 74, textAlign: 'right' },
  badge: { borderRadius: 8, paddingVertical: 4, minWidth: 74, alignItems: 'center' },
  pill: { alignSelf: 'flex-start', borderRadius: radius.pill, paddingVertical: 4, paddingHorizontal: 10 },
  avatar: { backgroundColor: '#E9EBF7', alignItems: 'center', justifyContent: 'center' },
  stat: { flex: 1, backgroundColor: colors.ground, borderRadius: 12, padding: 12, gap: 2 },
});

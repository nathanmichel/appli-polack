// Liste des lois (dossiers législatifs), toutes ou seulement les promulguées.

import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { useDossiers } from '@/api/hooks';
import type { DossierResume } from '@/api/types';
import { Card, LinkRow, QueryState, Screen, T } from '@/components/ui';
import { longDate } from '@/lib/format';
import { colors, MIN_TOUCH, radius } from '@/theme';

function subtitle(law: DossierResume): string {
  if (law.date_promulgation) return `Promulguée le ${longDate(law.date_promulgation)}`;
  return law.date_derniere_etape ? `En cours · dernière étape le ${longDate(law.date_derniere_etape)}` : 'En cours';
}

export default function LawsScreen() {
  const [promulgatedOnly, setPromulgatedOnly] = useState(false);
  const laws = useDossiers(promulgatedOnly);
  const items = laws.data?.pages.flatMap((page) => page.elements) ?? [];

  return (
    <Screen onRefresh={() => laws.refetch()} refreshing={laws.isRefetching}>
      <View style={styles.toggle} accessibilityRole="tablist">
        {[
          ['Toutes', false],
          ['Promulguées', true],
        ].map(([label, value]) => {
          const selected = promulgatedOnly === value;
          return (
            <Pressable
              key={String(label)}
              accessibilityRole="tab"
              accessibilityState={{ selected }}
              onPress={() => setPromulgatedOnly(value as boolean)}
              style={[styles.toggleItem, selected && styles.toggleSelected]}
            >
              <T variant="smallStrong" style={{ color: selected ? colors.surface : colors.text }}>
                {label as string}
              </T>
            </Pressable>
          );
        })}
      </View>
      <QueryState query={laws}>
        {() => (
          <>
            <Card>
              {items.map((law, index) => (
                <LinkRow key={law.id} href={`/loi/${law.id}`} title={law.titre} subtitle={subtitle(law)} last={index === items.length - 1} />
              ))}
            </Card>
            {laws.hasNextPage ? (
              <Pressable accessibilityRole="button" onPress={() => laws.fetchNextPage()} style={styles.more}>
                <T variant="bodyStrong" style={{ color: colors.accent }}>
                  {laws.isFetchingNextPage ? 'Chargement…' : 'Afficher plus'}
                </T>
              </Pressable>
            ) : null}
          </>
        )}
      </QueryState>
    </Screen>
  );
}

const styles = StyleSheet.create({
  toggle: { flexDirection: 'row', backgroundColor: colors.surface, borderRadius: radius.pill, padding: 4, borderWidth: 1, borderColor: colors.border },
  toggleItem: { flex: 1, minHeight: 36, alignItems: 'center', justifyContent: 'center', borderRadius: radius.pill },
  toggleSelected: { backgroundColor: colors.accent },
  more: { minHeight: MIN_TOUCH, alignItems: 'center', justifyContent: 'center' },
});

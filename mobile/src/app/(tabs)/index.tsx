// Accueil : derniers grands votes et dernières lois promulguées.

import { StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { useAccueil, useSante } from '@/api/hooks';
import { VoteCard } from '@/components/VoteCard';
import { Card, LinkRow, QueryState, Screen, T } from '@/components/ui';
import { longDate } from '@/lib/format';
import { colors, fonts } from '@/theme';

export default function HomeScreen() {
  const home = useAccueil();
  const health = useSante();

  return (
    <SafeAreaView edges={['top']} style={styles.safe}>
      <View style={styles.header}>
        <T style={styles.brand}>Polack</T>
        <T variant="body" style={{ color: colors.muted }}>
          L'Assemblée nationale, expliquée simplement
        </T>
        {health.data?.dernier_scrutin ? (
          <T variant="small">Données à jour du {longDate(health.data.dernier_scrutin)}</T>
        ) : null}
      </View>
      <Screen onRefresh={() => home.refetch()} refreshing={home.isRefetching}>
        <QueryState query={home}>
          {(data) => (
            <>
              <T variant="heading" accessibilityRole="header" style={styles.sectionTitle}>
                Derniers grands votes
              </T>
              {data.derniers_votes_importants.map((vote) => (
                <VoteCard key={vote.id} vote={vote} />
              ))}
              <T variant="heading" accessibilityRole="header" style={styles.sectionTitle}>
                Lois promulguées
              </T>
              <Card>
                {data.lois_promulguees.map((law, index) => (
                  <LinkRow
                    key={law.id}
                    href={`/loi/${law.id}`}
                    title={law.titre}
                    subtitle={`Promulguée le ${longDate(law.date_promulgation)}`}
                    last={index === data.lois_promulguees.length - 1}
                  />
                ))}
              </Card>
            </>
          )}
        </QueryState>
      </Screen>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.surface },
  header: {
    paddingHorizontal: 20,
    paddingTop: 12,
    paddingBottom: 14,
    gap: 4,
    backgroundColor: colors.surface,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  // Hauteur de ligne explicite : sans elle, iOS rogne le haut des lettres de ce gros titre.
  brand: { fontFamily: fonts.extrabold, fontSize: 30, lineHeight: 38, paddingTop: 2, color: colors.ink },
  sectionTitle: { marginHorizontal: 4, marginTop: 4 },
});

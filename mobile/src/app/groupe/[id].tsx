// Fiche groupe : composition et position du groupe sur les derniers grands votes.

import { Link, useLocalSearchParams } from 'expo-router';
import { Pressable, StyleSheet, View } from 'react-native';

import { useGroupe } from '@/api/hooks';
import { Card, GroupDot, LinkRow, PositionBadge, QueryState, Screen, Section, T } from '@/components/ui';
import { count, shortDate, voteHeadline } from '@/lib/format';
import { colors, MIN_TOUCH } from '@/theme';

export default function GroupScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const group = useGroupe(id);

  return (
    <Screen onRefresh={() => group.refetch()} refreshing={group.isRefetching}>
      <QueryState query={group}>
        {(data) => (
          <>
            <View style={styles.header}>
              <GroupDot color={data.couleur} size={18} />
              <View style={{ flex: 1, gap: 2 }}>
                <T variant="title" accessibilityRole="header">
                  {data.nom}
                </T>
                <T variant="body">
                  {data.sigle} · {count(data.nombre_deputes, 'député')}
                </T>
              </View>
            </View>

            <Section title="Sa position sur les derniers grands votes">
              {data.positions_recentes.map(({ scrutin, position_majoritaire }) => (
                <Link key={scrutin.id} href={`/scrutin/${scrutin.id}`} asChild>
                  <Pressable accessibilityRole="link" style={styles.vote}>
                    <PositionBadge position={position_majoritaire} />
                    <View style={{ flex: 1, gap: 2 }}>
                      <T variant="bodyStrong">{voteHeadline(scrutin)}</T>
                      <T variant="small">{shortDate(scrutin.date)}</T>
                    </View>
                  </Pressable>
                </Link>
              ))}
              <T variant="small">Position de la majorité des membres du groupe ayant voté.</T>
            </Section>

            <T variant="heading" accessibilityRole="header" style={{ marginHorizontal: 4 }}>
              Ses membres
            </T>
            <Card>
              {data.deputes.map((member, index) => (
                <LinkRow key={member.id} href={`/depute/${member.id}`} title={member.nom_complet} last={index === data.deputes.length - 1} />
              ))}
            </Card>
          </>
        )}
      </QueryState>
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 4 },
  vote: { flexDirection: 'row', alignItems: 'flex-start', gap: 12, minHeight: MIN_TOUCH, paddingVertical: 4 },
});

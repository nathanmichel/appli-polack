// Députés : les groupes politiques actuels, puis la composition de chacun.

import { Link } from 'expo-router';
import { Pressable, StyleSheet, View } from 'react-native';

import { useGroupes } from '@/api/hooks';
import { Card, GroupDot, MoreLink, QueryState, Screen, T } from '@/components/ui';
import { count } from '@/lib/format';
import { colors, MIN_TOUCH } from '@/theme';

export default function MembersScreen() {
  const groups = useGroupes();

  return (
    <Screen onRefresh={() => groups.refetch()} refreshing={groups.isRefetching}>
      <T variant="body">Les députés siègent dans des groupes politiques. Choisissez un groupe pour voir ses membres et ses votes.</T>
      <MoreLink href="/recherche" label="Rechercher un député par son nom" />
      <QueryState query={groups}>
        {(data) => (
          <Card>
            {data.map((group, index) => (
              <Link key={group.id} href={`/groupe/${group.id}`} asChild>
                <Pressable accessibilityRole="link" style={StyleSheet.flatten([styles.row, index < data.length - 1 && styles.divider])}>
                  <GroupDot color={group.couleur} size={14} />
                  <View style={{ flex: 1, gap: 2 }}>
                    <T variant="bodyStrong">{group.nom}</T>
                    <T variant="small">
                      {group.sigle} · {count(group.nombre_deputes, 'député')}
                    </T>
                  </View>
                </Pressable>
              </Link>
            ))}
          </Card>
        )}
      </QueryState>
    </Screen>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12, paddingHorizontal: 16, minHeight: MIN_TOUCH },
  divider: { borderBottomWidth: 1, borderBottomColor: colors.border },
});

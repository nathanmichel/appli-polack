// Fiche d'un vote : résultat expliqué, vote de chaque groupe, vote de chaque député.

import { Link, useLocalSearchParams } from 'expo-router';
import { useMemo, useState } from 'react';
import { Linking, Pressable, StyleSheet, TextInput, View } from 'react-native';

import { useScrutin } from '@/api/hooks';
import { Card, GroupVoteRow, PositionBadge, QueryState, ResultText, Screen, Section, T, VoteBar, VoteLegend } from '@/components/ui';
import { longDate, natureLabel, voteHeadline } from '@/lib/format';
import { colors, fonts, MIN_TOUCH, radius } from '@/theme';

const MAX_NAMES_WITHOUT_SEARCH = 40;

export default function VoteScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const vote = useScrutin(id);
  const [filter, setFilter] = useState('');

  const members = useMemo(() => {
    const all = (vote.data?.groupes ?? []).flatMap((group) => group.deputes.map((member) => ({ ...member, sigle: group.sigle })));
    const needle = filter.trim().toLocaleLowerCase('fr');
    return needle ? all.filter((member) => member.nom_complet.toLocaleLowerCase('fr').includes(needle)) : all;
  }, [vote.data, filter]);

  return (
    <Screen onRefresh={() => vote.refetch()} refreshing={vote.isRefetching}>
      <QueryState query={vote}>
        {(data) => (
          <>
            <View style={styles.header}>
              <T variant="small">{natureLabel(data.nature)}</T>
              <T variant="title" accessibilityRole="header">
                {voteHeadline(data)}
              </T>
              <T variant="small">
                {longDate(data.date)} · {data.type_vote ?? 'Scrutin'} n° {data.numero}
              </T>
              {data.dossier ? (
                <Link href={`/loi/${data.dossier.id}`} style={{ color: colors.accent }}>
                  <T variant="smallStrong" style={{ color: colors.accent }}>
                    Voir la fiche de la loi ›
                  </T>
                </Link>
              ) : null}
            </View>

            <Card style={styles.result}>
              <ResultText resultat={data.resultat} size={28} />
              <VoteBar counts={data.decompte} height={14} />
              <View style={styles.totals}>
                {[
                  [data.decompte.pour, 'pour', colors.pourText],
                  [data.decompte.contre, 'contre', colors.contreText],
                  [data.decompte.abstention, 'abstentions', colors.ink],
                ].map(([value, label, color]) => (
                  <View key={label as string} style={styles.total}>
                    <T style={{ fontFamily: fonts.bold, fontSize: 22, color: color as string }}>{value ?? 0}</T>
                    <T variant="small" style={{ color: colors.text }}>
                      {label as string}
                    </T>
                  </View>
                ))}
              </View>
              {data.majorite_requise && data.exprimes ? (
                <View style={styles.explainer}>
                  <T variant="small" style={{ color: colors.text }}>
                    Il fallait au moins <T variant="smallStrong">{data.majorite_requise} voix pour</T> : la moitié des {data.exprimes} votes exprimés, plus une. Les abstentions ne comptent pas.
                  </T>
                </View>
              ) : null}
            </Card>

            <Section title="Le vote des groupes">
              <VoteLegend />
              {data.groupes.map((group) => (
                <GroupVoteRow key={group.sigle ?? group.nom} group={group} />
              ))}
            </Section>

            <Section title="Le vote de chaque député">
              <T variant="smallStrong" nativeID="filtre-depute">
                Trouver un député
              </T>
              <TextInput
                accessibilityLabelledBy="filtre-depute"
                value={filter}
                onChangeText={setFilter}
                placeholder="Nom du député"
                placeholderTextColor={colors.muted}
                autoCorrect={false}
                style={styles.input}
              />
              {(filter ? members : members.slice(0, MAX_NAMES_WITHOUT_SEARCH)).map((member) => (
                <Link key={member.id} href={`/depute/${member.id}`} asChild>
                  <Pressable accessibilityRole="link" style={styles.member}>
                    <View style={{ flex: 1 }}>
                      <T variant="body" style={{ color: colors.ink }}>
                        {member.nom_complet}
                      </T>
                      <T variant="small">
                        {member.sigle ?? 'Sans groupe'}
                        {member.par_delegation ? ' · par délégation' : ''}
                      </T>
                    </View>
                    <PositionBadge position={member.position} />
                  </Pressable>
                </Link>
              ))}
              {!filter && members.length > MAX_NAMES_WITHOUT_SEARCH ? (
                <T variant="small">Tapez un nom pour retrouver un député parmi les {members.length} votes.</T>
              ) : null}
            </Section>

            <Pressable accessibilityRole="link" onPress={() => Linking.openURL(data.lien_source)} style={styles.source}>
              <T variant="small">Source : assemblee-nationale.fr ›</T>
            </Pressable>
          </>
        )}
      </QueryState>
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { gap: 8, paddingHorizontal: 4 },
  result: { padding: 16, gap: 10 },
  totals: { flexDirection: 'row' },
  total: { flex: 1, alignItems: 'center' },
  explainer: { backgroundColor: colors.ground, borderRadius: 10, padding: 12 },
  input: {
    minHeight: MIN_TOUCH,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.card - 4,
    paddingHorizontal: 12,
    fontFamily: fonts.regular,
    fontSize: 16,
    color: colors.ink,
    backgroundColor: colors.surface,
  },
  member: { flexDirection: 'row', alignItems: 'center', gap: 10, minHeight: MIN_TOUCH, paddingVertical: 6 },
  source: { minHeight: MIN_TOUCH, alignItems: 'center', justifyContent: 'center' },
});

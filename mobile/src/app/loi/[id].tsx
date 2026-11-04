// Fiche loi : statut, auteurs, vote final et vote des groupes, parcours, explications de vote.

import { Link, useLocalSearchParams } from 'expo-router';
import { Linking, Pressable, StyleSheet, View } from 'react-native';

import { useDossier } from '@/api/hooks';
import { VoteCard } from '@/components/VoteCard';
import { Card, GroupDot, GroupVoteRow, MoreLink, Pill, QueryState, ResultText, Screen, Section, T, VoteBar, VoteCounts, VoteLegend } from '@/components/ui';
import { count, longDate, monthYear, stepLabel } from '@/lib/format';
import { colors, MIN_TOUCH } from '@/theme';

const GROUPS_SHOWN = 6;

export default function LawScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const law = useDossier(id);

  return (
    <Screen onRefresh={() => law.refetch()} refreshing={law.isRefetching}>
      <QueryState query={law}>
        {(data) => {
          const [finalVote, ...otherVotes] = data.scrutins_importants;
          return (
            <>
              <View style={styles.header}>
                {data.date_promulgation ? (
                  <Pill label={`Loi promulguée le ${longDate(data.date_promulgation)}`} color={colors.promulgueText} background={colors.promulgueSoft} />
                ) : (
                  <Pill label="En cours d'examen" color={colors.text} background={colors.surface} />
                )}
                <T variant="title" accessibilityRole="header">
                  {data.titre}
                </T>
                {data.procedure ? <T variant="body">{data.procedure}</T> : null}
                {data.auteurs.length ? (
                  <T variant="small">
                    Déposée par{' '}
                    {data.auteurs.map((author, index) => (
                      <T key={author.id} variant="small">
                        {index > 0 ? ', ' : ''}
                        <Link href={`/depute/${author.id}`} style={{ color: colors.accent }}>
                          {author.nom_complet}
                        </Link>
                        {author.groupe?.sigle ? ` (${author.groupe.sigle})` : ''}
                      </T>
                    ))}
                  </T>
                ) : null}
              </View>

              {finalVote ? (
                <Section title="Le dernier vote sur l'ensemble">
                  <T variant="small">{longDate(finalVote.date)}</T>
                  <T variant="body">
                    <ResultText resultat={finalVote.resultat} size={15} /> par {finalVote.decompte.pour ?? 0} voix contre {finalVote.decompte.contre ?? 0}
                  </T>
                  <VoteBar counts={finalVote.decompte} height={12} />
                  <VoteCounts counts={finalVote.decompte} />
                  <T variant="subheading" style={{ marginTop: 6 }}>
                    Comment chaque groupe a voté
                  </T>
                  {finalVote.groupes.slice(0, GROUPS_SHOWN).map((group) => (
                    <GroupVoteRow key={group.sigle ?? group.nom} group={group} />
                  ))}
                  <VoteLegend />
                  <MoreLink href={`/scrutin/${finalVote.id}`} label={`Voir le vote des ${finalVote.groupes.length} groupes et de chaque député`} />
                </Section>
              ) : null}

              {data.parcours.length ? (
                <Section title="Le parcours du texte">
                  {data.parcours.map((step, index) => {
                    const last = index === data.parcours.length - 1;
                    return (
                      <View key={`${step.code}-${index}`} style={styles.step}>
                        <GroupDot color={last && data.date_promulgation ? colors.promulgueText : colors.accent} />
                        <T variant={last ? 'bodyStrong' : 'body'} style={{ flex: 1, color: colors.ink }}>
                          {stepLabel(step)}
                        </T>
                        <T variant="small">{step.code === 'PROM' ? longDate(step.date) : monthYear(step.date)}</T>
                      </View>
                    );
                  })}
                  <T variant="small">{count(data.nombre_scrutins, 'vote a eu lieu', 'votes ont eu lieu')} sur ce texte.</T>
                </Section>
              ) : null}

              {data.explications_de_vote.length ? (
                <Section title="Ce que les groupes en ont dit">
                  {data.explications_de_vote.map((explanation) => (
                    <View key={explanation.depute.id} style={styles.quote}>
                      <T variant="body" style={{ color: colors.ink }}>
                        « {explanation.extrait} »
                      </T>
                      <View style={styles.quoteAuthor}>
                        <GroupDot color={explanation.depute.groupe?.couleur ?? null} />
                        <Link href={`/depute/${explanation.depute.id}`} style={{ color: colors.accent }}>
                          <T variant="small" style={{ color: colors.accent }}>
                            {explanation.depute.nom_complet}
                          </T>
                        </Link>
                        <T variant="small">· {explanation.depute.groupe?.sigle ?? 'Sans groupe'}</T>
                      </View>
                    </View>
                  ))}
                </Section>
              ) : null}

              {otherVotes.length ? (
                <>
                  <T variant="heading" accessibilityRole="header" style={{ marginHorizontal: 4 }}>
                    Autres votes importants
                  </T>
                  {otherVotes.map((vote) => (
                    <VoteCard key={vote.id} vote={vote} />
                  ))}
                </>
              ) : null}

              {data.lien_source ? (
                <Card style={{ padding: 4 }}>
                  <Pressable accessibilityRole="link" onPress={() => Linking.openURL(data.lien_source as string)} style={styles.source}>
                    <T variant="small">Source : assemblee-nationale.fr ›</T>
                  </Pressable>
                </Card>
              ) : null}
            </>
          );
        }}
      </QueryState>
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { gap: 10, paddingHorizontal: 4 },
  step: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  quote: { gap: 6, paddingVertical: 4 },
  quoteAuthor: { flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' },
  source: { minHeight: MIN_TOUCH, alignItems: 'center', justifyContent: 'center' },
});

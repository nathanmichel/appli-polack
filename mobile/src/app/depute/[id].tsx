// Fiche député : identité, groupe, participation, derniers votes, prises de parole, textes.

import { Link, useLocalSearchParams } from 'expo-router';
import { Linking, Pressable, StyleSheet, View } from 'react-native';

import { useDepute, useDeputeInterventions, useDeputeTextes, useDeputeVotes } from '@/api/hooks';
import { Avatar, Card, GroupDot, PositionBadge, QueryState, Screen, Section, Stat, T } from '@/components/ui';
import { constituencyLabel, count, monthYear, percent, resultLabel, shortDate, voteHeadline } from '@/lib/format';
import { colors, MIN_TOUCH, radius } from '@/theme';

export default function MemberScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const member = useDepute(id);
  const votes = useDeputeVotes(id);
  const speeches = useDeputeInterventions(id);
  const texts = useDeputeTextes(id);

  const voteItems = votes.data?.pages.flatMap((page) => page.elements) ?? [];
  const speechItems = speeches.data?.pages.flatMap((page) => page.elements) ?? [];

  return (
    <Screen onRefresh={() => member.refetch()} refreshing={member.isRefetching}>
      <QueryState query={member}>
        {(data) => (
          <>
            <View style={styles.identity}>
              <Avatar name={data.nom_complet} />
              <View style={{ flex: 1, gap: 4 }}>
                <T variant="title" accessibilityRole="header">
                  {data.nom_complet}
                </T>
                <T variant="body">{data.en_fonction ? 'Député' : 'Ancien député'} · {constituencyLabel(data.circonscription)}</T>
              </View>
            </View>
            {data.groupe ? (
              <Link href={`/groupe/${data.groupe.id}`} asChild>
                <Pressable accessibilityRole="link" style={styles.groupChip}>
                  <GroupDot color={data.groupe.couleur} size={12} />
                  <T variant="smallStrong" style={{ color: colors.ink }}>
                    {data.groupe.nom}
                  </T>
                </Pressable>
              </Link>
            ) : null}
            {!data.en_fonction && data.motif_fin_mandat ? (
              <T variant="small">Fin de mandat : {data.motif_fin_mandat.toLocaleLowerCase('fr')}</T>
            ) : null}
            <View style={styles.stats}>
              <Stat value={percent(data.participation)} label="des scrutins publics de son mandat auxquels il a voté" />
              <Stat value={String(data.nombre_interventions)} label={`prises de parole en séance depuis ${monthYear(data.debut_mandat)}`} />
            </View>
          </>
        )}
      </QueryState>

      <Section title="Ses derniers grands votes">
        {voteItems.length === 0 && !votes.isPending ? <T variant="small">Aucun vote sur l'ensemble d'un texte ou sur une motion.</T> : null}
        {voteItems.map((vote) => (
          <Link key={vote.scrutin.id} href={`/scrutin/${vote.scrutin.id}`} asChild>
            <Pressable accessibilityRole="link" style={styles.voteRow}>
              <PositionBadge position={vote.position} />
              <View style={{ flex: 1, gap: 2 }}>
                <T variant="bodyStrong">{voteHeadline(vote.scrutin)}</T>
                <T variant="small">
                  {shortDate(vote.scrutin.date)} · {resultLabel(vote.scrutin.resultat).toLocaleLowerCase('fr')}
                </T>
              </View>
            </Pressable>
          </Link>
        ))}
        {votes.hasNextPage ? <LoadMore loading={votes.isFetchingNextPage} onPress={() => votes.fetchNextPage()} /> : null}
      </Section>

      <Section title="Ses prises de parole">
        {speechItems.length === 0 && !speeches.isPending ? <T variant="small">Aucune prise de parole en séance.</T> : null}
        {speechItems.map((speech) => (
          <View key={speech.id} style={styles.speech}>
            <T variant="small">
              {shortDate(speech.date)}
              {speech.sujet ? ` · ${speech.sujet}` : ''}
            </T>
            <T variant="body" style={{ color: colors.ink }}>
              « {speech.extrait} »
            </T>
          </View>
        ))}
        {speeches.hasNextPage ? <LoadMore loading={speeches.isFetchingNextPage} onPress={() => speeches.fetchNextPage()} /> : null}
      </Section>

      <Section title="Textes déposés et cosignés">
        {texts.data?.elements.length === 0 ? <T variant="small">Aucun texte.</T> : null}
        {texts.data?.elements.map((text) => (
          <View key={`${text.id}-${text.role}`} style={{ gap: 2 }}>
            {text.dossier ? (
              <Link href={`/loi/${text.dossier.id}`} style={{ color: colors.accent }}>
                <T variant="bodyStrong" style={{ color: colors.accent }}>
                  {text.titre ?? text.dossier.titre}
                </T>
              </Link>
            ) : (
              <T variant="bodyStrong">{text.titre}</T>
            )}
            <T variant="small">
              {text.role === 'auteur' ? 'Auteur' : text.role === 'cosignataire' ? 'Cosignataire' : text.role} · {shortDate(text.date_depot)}
            </T>
          </View>
        ))}
        {texts.data && texts.data.total > texts.data.elements.length ? (
          <T variant="small">et {count(texts.data.total - texts.data.elements.length, 'autre texte')}</T>
        ) : null}
      </Section>

      {member.data ? (
        <Card style={{ padding: 4 }}>
          <Pressable accessibilityRole="link" onPress={() => Linking.openURL(member.data.lien_source)} style={styles.source}>
            <T variant="small">Source : assemblee-nationale.fr ›</T>
          </Pressable>
        </Card>
      ) : null}
    </Screen>
  );
}

function LoadMore({ loading, onPress }: { loading: boolean; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={styles.source}>
      <T variant="bodyStrong" style={{ color: colors.accent }}>
        {loading ? 'Chargement…' : 'Afficher plus'}
      </T>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  identity: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingHorizontal: 4 },
  groupChip: {
    alignSelf: 'flex-start',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
    borderRadius: radius.pill,
    paddingVertical: 8,
    paddingHorizontal: 12,
    minHeight: MIN_TOUCH,
  },
  stats: { flexDirection: 'row', gap: 10 },
  voteRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 12, minHeight: MIN_TOUCH, paddingVertical: 4 },
  speech: { gap: 4, paddingVertical: 4 },
  source: { minHeight: MIN_TOUCH, alignItems: 'center', justifyContent: 'center' },
});

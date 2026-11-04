// Carte d'un vote (accueil, fiches) : nature, résultat, titre, barre, décompte, position des groupes.

import { Link } from 'expo-router';
import { Pressable, StyleSheet, View } from 'react-native';

import type { ScrutinAvecGroupes, ScrutinResume } from '@/api/types';
import { groupPositionsSummary, natureLabel, shortDate, voteHeadline } from '@/lib/format';
import { colors, radius } from '@/theme';

import { ResultText, T, VoteBar, VoteCounts } from './ui';

export function VoteCard({ vote }: { vote: ScrutinResume | ScrutinAvecGroupes }) {
  const summary = 'groupes' in vote ? groupPositionsSummary(vote.groupes) : '';
  return (
    <Link href={`/scrutin/${vote.id}`} asChild>
      <Pressable accessibilityRole="link" style={styles.card}>
        <View style={styles.header}>
          <T variant="small" style={{ flex: 1 }}>
            {shortDate(vote.date)} · {natureLabel(vote.nature)}
          </T>
          <ResultText resultat={vote.resultat} />
        </View>
        <T variant="bodyStrong">{voteHeadline(vote)}</T>
        <VoteBar counts={vote.decompte} />
        <VoteCounts counts={vote.decompte} />
        {summary ? <T variant="small">{summary}</T> : null}
      </Pressable>
    </Link>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.card,
    padding: 16,
    gap: 10,
  },
  header: { flexDirection: 'row', alignItems: 'center', gap: 8 },
});

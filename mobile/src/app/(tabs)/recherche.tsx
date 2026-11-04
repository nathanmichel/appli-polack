// Recherche : députés, lois et groupes (à partir de deux lettres).

import { useEffect, useState, type ReactNode } from 'react';
import { StyleSheet, TextInput, View } from 'react-native';

import { useRecherche } from '@/api/hooks';
import { Card, LinkRow, QueryState, Screen, T } from '@/components/ui';
import { colors, fonts, MIN_TOUCH, radius } from '@/theme';

const DEBOUNCE_MS = 300;

function useDebounced(value: string): string {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [value]);
  return debounced;
}

export default function SearchScreen() {
  const [text, setText] = useState('');
  const query = useDebounced(text.trim());
  const results = useRecherche(query);

  return (
    <Screen>
      <View style={{ gap: 6 }}>
        <T variant="smallStrong" nativeID="recherche-label">
          Un député, une loi, un groupe
        </T>
        <TextInput
          accessibilityLabelledBy="recherche-label"
          value={text}
          onChangeText={setText}
          placeholder="Ex. : Fugit, fin de vie, écologiste"
          placeholderTextColor={colors.muted}
          autoCorrect={false}
          returnKeyType="search"
          style={styles.input}
        />
      </View>
      {query.length < 2 ? (
        <T variant="small">Tapez au moins deux lettres.</T>
      ) : (
        <QueryState query={results}>
          {(data) =>
            data.deputes.length + data.dossiers.length + data.groupes.length === 0 ? (
              <T variant="body">Aucun résultat pour « {query} ».</T>
            ) : (
              <>
                {data.deputes.length ? (
                  <ResultSection title="Députés">
                    {data.deputes.map((member, index) => (
                      <LinkRow
                        key={member.id}
                        href={`/depute/${member.id}`}
                        title={member.nom_complet}
                        subtitle={member.groupe?.nom}
                        last={index === data.deputes.length - 1}
                      />
                    ))}
                  </ResultSection>
                ) : null}
                {data.dossiers.length ? (
                  <ResultSection title="Lois">
                    {data.dossiers.map((law, index) => (
                      <LinkRow
                        key={law.id}
                        href={`/loi/${law.id}`}
                        title={law.titre}
                        subtitle={law.statut === 'promulguée' ? 'Promulguée' : 'En cours'}
                        last={index === data.dossiers.length - 1}
                      />
                    ))}
                  </ResultSection>
                ) : null}
                {data.groupes.length ? (
                  <ResultSection title="Groupes">
                    {data.groupes.map((group, index) => (
                      <LinkRow key={group.id} href={`/groupe/${group.id}`} title={group.nom} subtitle={group.sigle ?? undefined} last={index === data.groupes.length - 1} />
                    ))}
                  </ResultSection>
                ) : null}
              </>
            )
          }
        </QueryState>
      )}
    </Screen>
  );
}

function ResultSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <View style={{ gap: 8 }}>
      <T variant="heading" accessibilityRole="header" style={{ marginHorizontal: 4 }}>
        {title}
      </T>
      <Card>{children}</Card>
    </View>
  );
}

const styles = StyleSheet.create({
  input: {
    minHeight: MIN_TOUCH,
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.card - 4,
    paddingHorizontal: 12,
    fontFamily: fonts.regular,
    fontSize: 16,
    color: colors.ink,
  },
});

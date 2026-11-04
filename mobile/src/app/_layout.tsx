// Disposition racine : polices, cache des requêtes et navigation en pile (onglets + fiches).

import {
  PublicSans_400Regular,
  PublicSans_500Medium,
  PublicSans_600SemiBold,
  PublicSans_700Bold,
  PublicSans_800ExtraBold,
  useFonts,
} from '@expo-google-fonts/public-sans';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { useState } from 'react';

import { colors, fonts } from '@/theme';

const FIVE_MINUTES = 5 * 60 * 1000; // les données changent deux fois par jour

export default function RootLayout() {
  const [queryClient] = useState(
    () => new QueryClient({ defaultOptions: { queries: { staleTime: FIVE_MINUTES, retry: 1 } } }),
  );
  const [fontsLoaded] = useFonts({
    PublicSans_400Regular,
    PublicSans_500Medium,
    PublicSans_600SemiBold,
    PublicSans_700Bold,
    PublicSans_800ExtraBold,
  });
  if (!fontsLoaded) return null;

  return (
    <QueryClientProvider client={queryClient}>
      <StatusBar style="dark" />
      <Stack
        screenOptions={{
          headerStyle: { backgroundColor: colors.surface },
          headerTintColor: colors.accent,
          headerTitleStyle: { fontFamily: fonts.semibold, color: colors.ink },
          headerShadowVisible: false,
          headerBackTitle: 'Retour',
          contentStyle: { backgroundColor: colors.ground },
        }}
      >
        <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
        <Stack.Screen name="loi/[id]" options={{ title: 'Loi' }} />
        <Stack.Screen name="scrutin/[id]" options={{ title: 'Vote' }} />
        <Stack.Screen name="depute/[id]" options={{ title: 'Député' }} />
        <Stack.Screen name="groupe/[id]" options={{ title: 'Groupe' }} />
      </Stack>
    </QueryClientProvider>
  );
}

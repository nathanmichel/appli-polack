// Barre d'onglets : Accueil, Lois, Députés, Rechercher.

import Ionicons from '@expo/vector-icons/Ionicons';
import { Tabs } from 'expo-router';
import type { ComponentProps } from 'react';
import type { ColorValue } from 'react-native';

import { colors, fonts } from '@/theme';

type IconName = ComponentProps<typeof Ionicons>['name'];

const icon =
  (name: IconName) =>
  ({ color, size }: { color: ColorValue | null; size: number }) => (
    <Ionicons name={name} size={size} color={typeof color === 'string' ? color : colors.muted} />
  );

export default function TabsLayout() {
  return (
    <Tabs
      screenOptions={{
        tabBarActiveTintColor: colors.accent,
        tabBarInactiveTintColor: colors.muted,
        tabBarStyle: { backgroundColor: colors.surface, borderTopColor: colors.border },
        tabBarLabelStyle: { fontFamily: fonts.semibold, fontSize: 12 },
        headerStyle: { backgroundColor: colors.surface },
        headerTitleStyle: { fontFamily: fonts.bold, color: colors.ink },
        headerShadowVisible: false,
      }}
    >
      <Tabs.Screen name="index" options={{ title: 'Accueil', headerShown: false, tabBarIcon: icon('home-outline') }} />
      <Tabs.Screen name="lois" options={{ title: 'Lois', tabBarIcon: icon('document-text-outline') }} />
      <Tabs.Screen name="deputes" options={{ title: 'Députés', tabBarIcon: icon('people-outline') }} />
      <Tabs.Screen name="recherche" options={{ title: 'Rechercher', tabBarIcon: icon('search-outline') }} />
    </Tabs>
  );
}

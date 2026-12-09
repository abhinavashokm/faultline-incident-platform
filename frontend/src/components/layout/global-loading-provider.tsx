"use client";

import React, { Suspense } from "react";
import { useAuth } from "@/features/auth/auth-context";
import { GlobalLoadingScreen } from "@/components/layout/global-loading-screen";
import { NavigationProgress } from "@/components/layout/navigation-progress";

export function GlobalLoadingProvider({
  children,
}: {
  children: React.ReactNode;
}) {
  const { isReady } = useAuth();

  return (
    <>
      <Suspense fallback={null}>
        <NavigationProgress />
      </Suspense>
      {!isReady && <GlobalLoadingScreen />}
      {children}
    </>
  );
}


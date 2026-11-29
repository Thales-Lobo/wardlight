import { Navigate, type RouteObject } from "react-router";

import { CostsPage } from "../features/costs/CostsPage";
import { GamePage } from "../features/game/GamePage";
import { PostGamePage } from "../features/postgame/PostGamePage";
import { ProgressPage } from "../features/progress/ProgressPage";
import { SettingsPage } from "../features/settings/SettingsPage";
import { SystemPage } from "../features/system/SystemPage";
import { Layout } from "./layout/Layout";

export const routes: RouteObject[] = [
  {
    element: <Layout />,
    children: [
      { index: true, element: <Navigate to="/game" replace /> },
      { path: "game", element: <GamePage /> },
      { path: "post-game", element: <PostGamePage /> },
      { path: "progress", element: <ProgressPage /> },
      { path: "costs", element: <CostsPage /> },
      { path: "settings", element: <SettingsPage /> },
      { path: "system", element: <SystemPage /> },
      { path: "*", element: <Navigate to="/game" replace /> },
    ],
  },
];

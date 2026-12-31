import { inventory, type Goal } from "./advisor";
import type { AdvisorData } from "@/types";

self.onmessage = ({
  data,
}: MessageEvent<{
  snapshot: AdvisorData;
  goal: Goal;
  locks: number[];
  depth: number;
  event: number[];
}>) => {
  const { snapshot, goal, locks, depth, event } = data;
  self.postMessage(inventory(snapshot).suggestions(goal, locks, depth, event));
};

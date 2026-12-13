"use client";

// The lessons queue's reads and actions (WT-67). An approve or a retire answers with the queue as
// it then stands, which replaces the cached one: nothing is recomputed in the browser.

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "@/lib/api/client";
import type { LessonAction } from "./lessons";

export const lessonsKey = ["fund", "lessons"] as const;

export function useLessons(enabled = true) {
  return useQuery({ queryKey: lessonsKey, queryFn: () => unwrap(api.GET("/api/fund/lessons")), enabled });
}

export function useLessonAction() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, action, reason }: { id: string; action: LessonAction; reason?: string }) => {
      const init = { params: { path: { lesson_id: id } }, body: { reason: reason ?? null } };
      return unwrap(action === "approve" ? api.POST("/api/fund/lessons/{lesson_id}/approve", init) : api.POST("/api/fund/lessons/{lesson_id}/retire", init));
    },
    onSuccess: (res) => client.setQueryData(lessonsKey, res),
  });
}

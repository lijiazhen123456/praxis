import type { ChatCategory } from "@/lib/chatCategory";
import { useState } from "react";
import { useLocation } from "umi";
import GroupChat from "@/components/GroupChat";
import SystemChat from "@/components/SystemChat";
import { Button } from "@/components/ui/button";
import { useSpace } from "@/services/v0";

export default function Assistant() {
  const location = useLocation();
  const state = location.state as { category?: ChatCategory; questionDraft?: string; planId?: string } | null;
  const draft = state?.questionDraft;
  const { workspaceId } = useSpace();
  const [group, setGroup] = useState(false);

  return (
    <main className="mission-workspace system-chat-page">
      <header className="loop-header">
        <div className="loop-header-copy"><h1>智能问答</h1></div>
        <div className="loop-header-actions"><Button variant="outline" aria-pressed={group} onClick={() => setGroup(!group)}>
          AI 群聊
        </Button></div>
      </header>
      <section hidden={group}>
        <SystemChat key={location.key} standalone initialCategory={state?.category} initialPlanId={state?.planId} initialDraft={typeof draft === "string" ? draft : ""} />
      </section>
      {group && <GroupChat key={workspaceId} />}
    </main>
  );
}

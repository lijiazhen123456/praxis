import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "umi";
import { BookOpen, Check, RefreshCw } from "lucide-react";
import { useSpace } from "@/services/v0";
import { Panel } from "@/components/MissionKit";
import { Button } from "@/components/ui/button";
import { describeError } from "@/services/workbench";
type Item = {
  plan_id: string;
  title: string;
  kind: "career" | "exam";
  expected_version: number;
  stage: number;
  question: number;
  stage_title: string;
  prompt: string;
  reference: string;
  answer: string;
  due: string;
};
type EnglishItem = { kind: "travel"; title: string; stage_title: string; prompt: string; topic: string };
export default function ReviewQueue() {
  const { api, base, workspaceId } = useSpace();
  const cache = useQueryClient();
  const [index, setIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [revealed, setRevealed] = useState(false);
  const [error, setError] = useState("");
  const queue = useQuery({
    queryKey: ["learning-review-queue", workspaceId],
    queryFn: async () =>
      (await api.get<(Item | EnglishItem)[]>(`${base}/learning-plans/review-queue`)).data,
  });
  const item = queue.data?.[index % (queue.data?.length || 1)];
  const planItem = item?.kind === "travel" ? undefined : item;
  const key = planItem ? `${planItem.plan_id}-${planItem.stage}-${planItem.question}` : "";
  const save = useMutation({
    mutationFn: async (outcome: string) =>
      api.post(`${base}/learning-plans/${planItem!.plan_id}/review`, {
        expected_version: planItem!.expected_version,
        stage: planItem!.stage,
        question: planItem!.question,
        outcome,
        answer: answers[key] ?? planItem!.answer,
      }),
    onSuccess: () => {
      cache.invalidateQueries({
        queryKey: ["learning-review-queue", workspaceId],
      });
      cache.invalidateQueries({ queryKey: ["learning-plans", workspaceId] });
      setRevealed(false);
      setIndex(0);
      setError("");
    },
    onError: (e) => {
      setError(describeError(e));
      queue.refetch();
    },
  });
  return (
    <Panel
      title="今日复习队列"
      eyebrow="YOUR PLANS → ACTIVE RECALL"
      action={
        <span className="mission-pill">{queue.data?.length || 0} 项待复习</span>
      }
    >
      {queue.isPending && <p role="status">正在读取个人计划练习……</p>}
      {queue.isError && (
        <p className="mission-error" role="alert">
          复习队列暂不可用
          <Button variant="ghost" onClick={() => queue.refetch()}>
            重试
          </Button>
        </p>
      )}
      {!queue.isPending && !queue.isError && !item && (
        <div className="mission-empty">
          <Check size={28} />
          <h3>当前没有到期练习</h3>
          <p>确认一份带练习问题的岗位或考试计划后，问题会出现在这里。</p>
        </div>
      )}
      {item?.kind === "travel" && <div className="mission-note">
        <span className="mission-pill">{item.title} · {item.stage_title}</span>
        <h3 className="mission-question-title mt-5">{item.prompt}</h3>
        <p>该主题来自上一次相关自测。再做一组题来复核，答对后会更新待复习状态。</p>
        <Link className="text-primary" to={`/travel?quiz=1&topic=${encodeURIComponent(item.topic)}`}>去英语自测</Link>
      </div>}
      {planItem && (
        <div className="mission-two-col">
          <div>
            <span className="mission-pill">
              {planItem.title} · {planItem.stage_title}
            </span>
            <h3 className="mission-question-title mt-5">{planItem.prompt}</h3>
            <label className="mission-draft">
              本次回忆与回答
              <textarea
                rows={5}
                maxLength={10000}
                value={answers[key] ?? planItem.answer}
                onChange={(e) =>
                  setAnswers({ ...answers, [key]: e.target.value })
                }
              />
            </label>
            <Button
              className="mt-4"
              variant="outline"
              onClick={() => setRevealed(!revealed)}
            >
              <BookOpen />
              {revealed ? "收起参考" : "回忆后查看参考"}
            </Button>
          </div>
          <div>
            {revealed ? (
              <>
                <p className="mission-source-text">{planItem.reference}</p>
                <p className="mission-muted my-4">
                  按本次真实回忆情况选择。自评会保存到服务器并安排下次复习，不是模型自动评分。
                </p>
                <div className="mission-action-row">
                  <Button
                    disabled={save.isPending}
                    variant="outline"
                    onClick={() => save.mutate("again")}
                  >
                    <RefreshCw />
                    需要再练
                  </Button>
                  <Button
                    disabled={save.isPending}
                    onClick={() => save.mutate("good")}
                  >
                    基本想起
                  </Button>
                  <Button
                    disabled={save.isPending}
                    variant="secondary"
                    onClick={() => save.mutate("easy")}
                  >
                    能解释并应用
                  </Button>
                </div>
              </>
            ) : (
              <div className="mission-note">
                先独立作答，再看参考。再次复习按简单间隔规则安排：需再练约1天、基本想起至少3天、能应用至少7天；后续随表现延长。
              </div>
            )}
          </div>
        </div>
      )}
      {(queue.data?.length ?? 0) > 1 && <div className="mission-action-row mt-4">
        <Button variant="outline" disabled={index === 0 || save.isPending} onClick={() => {
          setRevealed(false); setError(""); setIndex(index - 1);
        }}>上一项复习</Button>
        <Button variant="outline" disabled={index >= (queue.data?.length ?? 1) - 1 || save.isPending} onClick={() => {
          setRevealed(false); setError(""); setIndex(index + 1);
        }}>下一项复习</Button>
      </div>}
      {error && (
        <p role="alert" className="mission-error mt-4">
          {error}
        </p>
      )}
    </Panel>
  );
}

import { PRODUCT_TITLE } from "@/lib/brand";
﻿import { useState } from "react";
import { Modal } from "antd";
import { BookmarkPlus } from "lucide-react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { useLearningPlans } from "@/services/learning";
import { describeError } from "@/services/workbench";

type Answer = { question: string; answer: string; planId?: string };

export default function ArchiveAnswer(props: Answer) {
  const [open, setOpen] = useState(false);
  return <>
    <Button variant="ghost" size="sm" onClick={() => setOpen(true)}><BookmarkPlus />归纳到知识库</Button>
    {open && <ArchiveDialog {...props} close={() => setOpen(false)} />}
  </>;
}

function ArchiveDialog({ question, answer, planId, close }: Answer & { close: () => void }) {
  const plans = useLearningPlans();
  const cache = useQueryClient();
  const [title, setTitle] = useState(question.trim().replace(/\s+/g, " ").slice(0, 78) || "智能问答笔记");
  const [body, setBody] = useState(`## 提问

${question}

## 回答

${answer}`);
  const [destination, setDestination] = useState("");
  const available = plans.plans.filter(plan => plan.status !== "archived");
  const selected = available.find(plan => plan.id === destination);
  const save = useMutation({
    mutationFn: async () => {
      const name = title.trim();
      const filename = (name.replace(/[^\p{L}\p{N} _-]/gu, "_").trim() || "智能问答笔记") + ".md";
      const markdown = `来源：${PRODUCT_TITLE} 智能问答

${body.trim()}
`;
      const data = new FormData();
      data.set("file", new File([markdown], filename, { type: "text/markdown" }));
      if (destination) {
        const latest = (await plans.refetch()).data;
        const plan = latest?.find(item => item.id === destination && item.status !== "archived");
        if (!plan) throw new Error("计划已不可用，请重新选择。");
        data.set("expected_version", String(plan.version));
        data.set("publish_to_library", "true");
        await plans.save("post", `/${plan.id}/sources`, data);
      } else {
        data.set("title", name);
        await plans.api.post(`${plans.base}/documents`, data);
      }
      await Promise.all([
        cache.invalidateQueries({ queryKey: ["documents"] }),
        cache.invalidateQueries({ queryKey: ["jobs"] }),
      ]);
    },
  });

  return <Modal open title="归纳到知识库" onCancel={close}
    closable={!save.isPending} maskClosable={!save.isPending} keyboard={!save.isPending}
    footer={save.isSuccess ? <Button onClick={close}>完成</Button> : <>
      <Button variant="outline" disabled={save.isPending} onClick={close}>取消</Button>
      <Button disabled={!title.trim() || !body.trim() || (!!destination && !selected) || save.isPending}
        onClick={() => save.mutate()}>{save.isPending ? "正在保存…" : "保存笔记"}</Button>
    </>}>
    {save.isSuccess ? <p role="status">{selected ? `已保存到知识库与「${selected.title}」。` : "已保存到知识库。"}</p> :
      <div className="archive-answer-form">
        <label>保存范围<select value={destination} disabled={save.isPending} onChange={event => setDestination(event.target.value)}>
          <option value="">仅保存到知识库</option>
          {available.map(plan => <option value={plan.id} key={plan.id}>
            同时归入{plan.id === planId ? "当前计划 · " : ""}{plan.title}
          </option>)}
        </select></label>
        {plans.isError && <p role="alert">暂时无法读取计划，仍可保存到知识库。</p>}
        <label>标题<input value={title} maxLength={78} disabled={save.isPending} onChange={event => setTitle(event.target.value)} /></label>
        <label>笔记正文（Markdown）<textarea rows={9} value={body} disabled={save.isPending} onChange={event => setBody(event.target.value)} /></label>
        {save.error && <p className="mission-error" role="alert">{describeError(save.error)}</p>}
      </div>}
  </Modal>;
}

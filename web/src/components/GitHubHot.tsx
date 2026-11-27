import { useState } from "react";
import { ArchiveDateFilter, inArchiveRange, readArchive, useArchivePage, writeArchive, type ArchiveRange } from "@/components/ArchiveControls";
import { RefreshCw } from "lucide-react";
import { Button, List, Tag } from "antd";
import { useQuery } from "@tanstack/react-query";
import { useSpace } from "@/services/v0";

type Repository = {
  name: string;
  url: string;
  description: string | null;
  stars: number;
  forks: number;
  language: string | null;
  topics: string[];
  license: string | null;
  pushed_at: string | null;
  collected_at?: string;
};

export default function GitHubHot({
  onAnalyze,
}: {
  onAnalyze: (prompt: string, key: string) => void;
}) {
  const { api, userId, workspaceId } = useSpace();
  const archiveKey = `praxis.github.archive.${userId ?? "local"}.${workspaceId}`;
  const [range, setRange] = useState<ArchiveRange>("all");
  const [search, setSearch] = useState("");
  const hot = useQuery({
    queryKey: ["github-hot", archiveKey],
    enabled: false,
    initialData: () => readArchive<{ status: string; items: Repository[] } | undefined>(archiveKey, undefined),
    queryFn: async () => {
      const { data } = await api.get<{ status: string; items: Repository[] }>("/github-hot", {
        timeout: 10000, params: { refresh: true },
      });
      const archived = readArchive<{ items: Repository[] }>(archiveKey, { items: [] }).items;
      const captured = new Date().toISOString();
      const current = data.items.map(repo => ({
        ...repo,
        collected_at: data.status === "ready" ? captured : archived.find(item => item.url === repo.url)?.collected_at,
      }));
      const merged = { ...data, items: [...current, ...archived.filter(repo => !current.some(item => item.url === repo.url))].slice(0, 500) };
      if (data.status !== "unavailable") writeArchive(archiveKey, merged);
      return merged;
    },
    staleTime: 30 * 60 * 1000,
    retry: false,
  });
  const visible = (hot.data?.items ?? []).filter(repo =>
    inArchiveRange(repo.collected_at, range)
    && `${repo.name} ${repo.description ?? ""} ${repo.language ?? ""}`.toLowerCase().includes(search.trim().toLowerCase()),
  );
  const page = useArchivePage(visible, JSON.stringify([range, search]), 5);
  return (
    <section className="praxis-panel" aria-labelledby="github-hot-title">
      <h2 id="github-hot-title">GitHub 近期热门项目</h2>
      <p className="praxis-muted">
        每次更新保存榜单前五，可按入榜时间回看已收录项目。
      </p>
      <Button icon={<RefreshCw size={14} />} loading={hot.isFetching} onClick={() => void hot.refetch()}>更新 GitHub 热门项目</Button>
      {hot.dataUpdatedAt > 0 && <small> 获取于 {new Date(hot.dataUpdatedAt).toLocaleString("zh-CN")}</small>}
      {hot.isFetching && <p role="status">正在加载项目</p>}
      {(hot.isError || hot.data?.status === "unavailable") && (
        <p>
          GitHub 暂不可用。
          <Button type="link" onClick={() => hot.refetch()}>
            重试
          </Button>
        </p>
      )}
      {hot.data?.status === "stale" && <p>显示上次获取的榜单。</p>}
      {!!hot.data?.items.length && <div className="dk-study-filters">
        <ArchiveDateFilter value={range} onChange={setRange} label="最近入榜时间" />
        <label>搜索仓库<input type="search" value={search} onChange={event => setSearch(event.target.value)} /></label>
      </div>}
      {!!hot.data?.items.length && (
        <List
          rowKey="name"
          locale={{ emptyText: "暂无符合条件的项目" }}
          dataSource={page.entries}
          renderItem={(repo) => (
            <List.Item>
              <article className="praxis-repo">
                <a href={repo.url} target="_blank" rel="noopener noreferrer">
                  {repo.name}
                </a>
                <p>{repo.description || "仓库尚未填写简介。"}</p>
                <p className="praxis-muted">
                  亮点 · {repo.stars.toLocaleString()} Star ·{" "}
                  {repo.forks.toLocaleString()} Fork
                  {repo.language && ` · ${repo.language}`}
                  {repo.license &&
                    repo.license !== "NOASSERTION" &&
                    ` · ${repo.license}`}
                  {repo.pushed_at &&
                    ` · 最近推送 ${new Date(repo.pushed_at).toLocaleDateString("zh-CN")}`}
                </p>
                {!!repo.topics.length && (
                  <div>
                    {repo.topics.map((topic) => (
                      <Tag key={topic}>{topic}</Tag>
                    ))}
                  </div>
                )}
                <div>
                  <Button
                    onClick={() =>
                      onAnalyze(
                        `请按以下结构分析 GitHub 项目：1.先用通俗语言说明这是什么项目、解决什么问题、面向谁；2.实现了哪些功能与亮点；3.使用规模与活跃度，分别报告 Star、Fork 等公开指标，Star 不等于用户数，真实用户量没有来源就写未知；4.技术语言、框架与架构，元数据未提供的框架写待查证；5.适合在哪些业务与金融科技场景应用，接入代价、许可与局限；6.与当前学习目标关联的实践任务和验收。每项区分事实、推断和待核实，附输入中的来源链接；只有元数据，不声称读过 README、源码或使用统计。\n${JSON.stringify({ ...repo, collected_at: undefined })}`,
                        `github:${repo.url}`,
                      )
                    }
                  >
                    用 AI 分析
                  </Button>
                </div>
              </article>
            </List.Item>
          )}
        />
      )}
      {page.controls}
    </section>
  );
}

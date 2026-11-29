import { PRODUCT_NAME, PRODUCT_NAME_ZH } from "@/lib/brand";
﻿import { useState, type ReactNode } from "react";
import { Link, useLocation } from "umi";
import {
  ArrowUpRight,
  Blocks,
  BookOpen,
  ChevronDown,
  ChevronRight,
  BriefcaseBusiness,
  Bot,
  LayoutDashboard,
  Library,
  Menu,
  NotebookPen,
  Search,
  Settings,
  Waypoints,
  X,
} from "lucide-react";
import { builtInModules } from "@/lib/moduleCatalog";
import { activeGeneratedModules, useGeneratedModules } from "@/services/generatedModules";
import { tracks, useGrowth } from "@/contexts/growth";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import BrandMark from "@/components/BrandMark";

const workbench = [
  { path: "/", label: "今日", accessible: "成长实践台", icon: LayoutDashboard },
];
const modules = Object.values(builtInModules);
const review = [
  { path: "/practice", label: "练习与复习", icon: BookOpen },
  { path: "/evidence", label: "笔记与提问", icon: NotebookPen },
];
const assistant = [
  { path: "/assistant", label: "智能问答", icon: Bot },
  { path: "/knowledge", label: "知识库", icon: Library },
  { path: "/recruitment", label: "招聘岗位与面试", icon: BriefcaseBusiness },
];
type Destination = { path: string; label: string; accessible?: string; icon?: typeof Waypoints };
const baseGroups: { label: string; items: Destination[] }[] = [
  { label: "工作台", items: workbench },
  { label: "学习闭环", items: modules },
  { label: "系统扩展", items: [{ path: "/module-builder", label: "构建知识模块", icon: Blocks }] },
  { label: "练习与笔记", items: review },
  { label: "助手与资源", items: assistant },
  { label: "账户", items: [{ path: "/settings", label: "个人设置", icon: Settings }] },
];
const aliases: Record<string, string> = {
  "/": "计划总览 学习进度 今日待办 每日总结 发现与学习",
  "/career": "岗位 面试 能力 知识点 闭环",
  "/exam": "考试 备考 考点 真题 模拟 闭环",
  "/womens-health": "健康生活 女性健康 小红书 写作 身体 心理 情绪 自我成长",
  "/travel": "英语 单词 记忆卡 听力 口语 闭环",
  "/recruitment": "招聘 求职 岗位职责 应聘要求 面试",
  "/settings": "模型 Token 账户 配置",
  "/evidence": "笔记 提问 记录",
  "/knowledge": "文档 资料 检索 引用",
  "/module-builder": "模块构建器 构建学习模块 Agent ReAct 发布 版本 升级 回滚",
  "/practice": "复习 错题 记忆 自测",
  "/assistant": "AI 提问 问答 教练",
};

export default function GrowthFrame({
  children,
  displayName,
  workspaceName,
  workspacePicker,
  actions,
}: {
  children: ReactNode;
  displayName: string;
  workspaceName: string;
  workspacePicker: ReactNode;
  actions: ReactNode;
}) {
  const { track, setTrack } = useGrowth();
  const location = useLocation();
  const catalog = useGeneratedModules();
  const generated = activeGeneratedModules(catalog.data);
  const groups = baseGroups.map(group => group.label === "系统扩展" ? {
    ...group, items: [...group.items, ...generated.map(({ spec, path }) => ({ path, label: spec.title, icon: Blocks }))],
  } : group);
  const searchable = groups.flatMap(group => group.items.map(item => ({ ...item, group: group.label })));
  const active =
    location.pathname === "/setup" ? "/settings" : location.pathname;
  const [menuOpen, setMenuOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [query, setQuery] = useState("");
  const destination = searchable.find(item => item.path === active);
  const terms = query.trim().toLowerCase().split(/\s+/);
  const results = searchable.filter(({ path, label, group }) =>
    terms.every(term => `${label} ${group} ${path} ${aliases[path] || ""}`.toLowerCase().includes(term)),
  );
  const links = (items: Destination[]) => items.map(({ path, label, icon: Icon, accessible }) => (
    <Link key={path} to={path} aria-label={accessible}
      onClick={() => setMenuOpen(false)}
      aria-current={active === path ? "page" : undefined}
      className="praxis-nav-link flex min-h-9 items-center gap-3 rounded-lg px-3 text-sm hover:bg-secondary focus-visible:outline-2 focus-visible:outline-primary">
      {Icon && <Icon size={17} strokeWidth={1.7} aria-hidden="true" />}
      {label}
    </Link>
  ));

  return (
    <div className="growth-surface min-h-screen bg-background text-foreground">
      <div className="flex min-h-screen flex-col lg:flex-row">
        <aside className="flex w-full shrink-0 flex-col border-b border-border bg-card lg:sticky lg:top-0 lg:h-dvh lg:w-60 lg:border-r lg:border-b-0">
          <div className="flex items-center justify-between px-5 py-6 lg:py-8">
            <Link
              to="/"
              className="flex items-center gap-2.5 text-xl font-semibold tracking-tight"
            >
              <span className="flex size-8 items-center justify-center rounded-xl bg-primary/10">
                <BrandMark size={22} />
              </span>
              {PRODUCT_NAME_ZH}
              <span className="ml-1 text-xs font-normal text-muted-foreground">{PRODUCT_NAME}</span>
            </Link>
            <Button
              variant="ghost"
              size="icon"
              className="lg:hidden"
              aria-label={menuOpen ? "收起菜单" : "展开菜单"}
              aria-expanded={menuOpen}
              aria-controls="praxis-navigation"
              onClick={() => setMenuOpen(!menuOpen)}
            >
              {menuOpen ? <X /> : <Menu />}
            </Button>
          </div>
          <nav
            id="praxis-navigation"
            aria-label="主导航"
            className={`${menuOpen ? "block" : "hidden"} flex-1 space-y-3 px-3 pb-5 lg:block lg:overflow-y-auto`}
          >
            {groups.map(group => (
              <div key={group.label} className="space-y-1">
                <p className="px-3 pb-1 text-xs font-semibold text-muted-foreground">{group.label}</p>
                {links(group.items)}
              </div>
            ))}
          </nav>
        </aside>
        <div className="min-w-0 flex-1">
          <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-card/80 px-5 py-3 lg:px-9">
            <div className="flex min-w-0 items-center gap-2 text-sm" aria-label={`${workspaceName} 导航`}>
              <Link to="/" className="shrink-0 text-muted-foreground hover:text-foreground">
                工作台
              </Link>
              <ChevronRight size={13} className="shrink-0 text-muted-foreground" />
              {destination?.group !== "工作台" && <>
                <span className="shrink-0 text-muted-foreground">{destination?.group || "学习"}</span>
                <ChevronRight size={13} className="shrink-0 text-muted-foreground" />
              </>}
              <span className="truncate font-medium">{destination?.label || "页面"}</span>
            </div>
            <div className="flex items-center gap-2">
              {["/growth", "/workshop", "/practice"].includes(active) && (
                <label className="hidden items-center gap-2 text-xs sm:flex">
                  <span className="text-muted-foreground">参考方向</span>
                  <select
                    aria-label="参考培养方向"
                    value={track.id}
                    onChange={(event) => setTrack(event.target.value)}
                    className="!border-0 !bg-transparent !px-1 text-xs font-medium"
                  >
                    {tracks.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <Button
                variant="ghost"
                size="icon"
                aria-label="搜索页面"
                onClick={() => setSearchOpen(true)}
              >
                <Search />
              </Button>
              {workspacePicker}
              <details className="relative">
                <summary className="flex cursor-pointer list-none items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm">
                  <span className="hidden max-w-28 truncate text-muted-foreground sm:inline">{displayName}</span>
                  <span>账户</span>
                  <ChevronDown size={13} />
                </summary>
                <div className="absolute right-0 z-30 mt-2 grid min-w-44 gap-2 rounded-xl border border-border bg-card p-3 shadow-lg">
                  {actions}
                </div>
              </details>
            </div>
          </header>
          <main className="px-4 py-6 sm:px-7 lg:px-10 lg:py-8">
            <div className="growth-body">
              {children}
            </div>
          </main>
        </div>
      </div>
      <Sheet open={searchOpen} onOpenChange={setSearchOpen} title="快速前往">
        <label className="grid gap-2 text-sm">
          搜索页面
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            autoFocus
            placeholder="例如：笔记、模型、计划"
          />
        </label>
        <div className="mt-5 grid gap-1">
          {results.map(({ path, label, group }) => (
              <Link
                key={path}
                to={path}
                onClick={() => { setSearchOpen(false); setMenuOpen(false); }}
                className="flex items-center justify-between rounded-lg px-3 py-3 hover:bg-secondary"
              >
                <span><strong className="block text-sm">{label}</strong><small className="text-muted-foreground">{group}</small></span>
                <ArrowUpRight size={14} />
              </Link>
            ))}
          {results.length === 0 && (
            <p className="text-muted-foreground">没有匹配页面。</p>
          )}
        </div>
      </Sheet>
    </div>
  );
}

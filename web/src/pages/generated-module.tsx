import { Link, useParams } from "umi";
import { Button } from "@/components/ui/button";
import { Runtime } from "@/pages/module-builder";
import { activeGeneratedModules, useGeneratedModules } from "@/services/generatedModules";
import { describeError } from "@/services/workbench";

export default function GeneratedModulePage() {
  const { moduleId } = useParams<{ moduleId: string }>();
  const catalog = useGeneratedModules();
  const entry = activeGeneratedModules(catalog.data).find(item => item.module.id === moduleId);
  return <main className="mission-stack">
    <header className="loop-header">
      <div className="loop-header-copy"><h1>{entry?.spec.title ?? "扩展模块"}</h1></div>
      <div className="loop-header-actions"><Button asChild variant="outline">
        <Link to="/module-builder">管理模块</Link>
      </Button></div>
    </header>
    {catalog.isPending && <p role="status">正在读取模块…</p>}
    {catalog.isError && <p role="alert">{describeError(catalog.error)}</p>}
    {catalog.isSuccess && !entry && <p>这个模块尚未启用、已停用或已移除。</p>}
    {entry && <Runtime key={entry.module.id + entry.module.release} module={entry.module} spec={entry.spec} />}
  </main>;
}

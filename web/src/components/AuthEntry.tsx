import { PRODUCT_NAME, PRODUCT_NAME_ZH } from "@/lib/brand";
import { useState, type FormEvent } from "react";
import {
  ArrowRight,
  Blocks,
  ChevronLeft,
} from "lucide-react";
import { builtInModules } from "@/lib/moduleCatalog";
import { Button } from "@/components/ui/button";
import BrandMark from "@/components/BrandMark";

type Mode = "login" | "register";
export default function AuthEntry({
  mode,
  onMode,
  loading,
  error,
  onAccount,
}: {
  mode: Mode;
  onMode: (mode: Mode) => void;
  loading: boolean;
  error: string | null;
  onAccount: (values: {
    email: string;
    password: string;
    display_name?: string;
  }) => Promise<void>;
}) {
  const [validation, setValidation] = useState("");
  const registering = mode === "register";
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const password = String(data.get("password") ?? "");
    if (registering && password.length < 12) {
      setValidation("请输入至少 12 个字符的密码");
      return;
    }
    setValidation("");
    void onAccount({
      email: String(data.get("email")).trim(),
      password,
      ...(registering
        ? { display_name: String(data.get("display_name")).trim() }
        : {}),
    });
  }
  return (
    <main className="growth-surface auth-entry">
      <section className="auth-intro">
        <div className="auth-brand">
          <BrandMark size={40} motion glow />
          <span>{PRODUCT_NAME_ZH}</span>
          <em className="auth-brand-note">{PRODUCT_NAME}</em>
        </div>
        <div className="auth-intro-body">
          <p className="auth-eyebrow">个人成长实践系统</p>
          <h1>一天一迹，<br className="auth-desktop-break" /><span className="auth-headline-accent">日积月累</span></h1>
          <p>备考、岗位成长、语言学习和健康生活放在同一套结构里：设定阶段、按节律练习、按阶段复盘。每天留下一个点，久了就是一条上升的线。</p>
          <ul className="auth-features">
            {Object.values(builtInModules).map(({ path, label, icon: Icon }) =>
              <li key={path}><Icon size={19} aria-hidden="true" />{label}</li>)}
            <li><Blocks size={19} aria-hidden="true" />自定义扩展</li>
          </ul>
          <p className="auth-loop">目标 · 计划 · 练习 · 复盘</p>
        </div>
      </section>
      <section className="auth-access">
        <div className="auth-form">
          <p className="auth-card-eyebrow">
            {registering ? "新账号" : "欢迎回来"}
          </p>
          <h2 className="text-3xl font-semibold tracking-tight">
            {registering ? "创建账号" : `登录 ${PRODUCT_NAME_ZH}`}
          </h2>
          <p className="mt-3 text-sm leading-7 text-muted-foreground">
            {registering
              ? "使用邮箱创建个人成长空间。"
              : "登录后继续你的学习计划。"}
          </p>
          <form key={mode} onSubmit={submit} className="mt-8 space-y-5">
            <fieldset
              disabled={loading}
              className="m-0 min-w-0 space-y-5 border-0 p-0"
            >
              <>
                {registering && (
                    <label className="grid gap-2 text-sm">
                      昵称
                      <input
                        name="display_name"
                        autoComplete="nickname"
                        required
                        maxLength={80}
                      />
                    </label>
                  )}
                  <label className="grid gap-2 text-sm">
                    邮箱
                    <input
                      type="email"
                      name="email"
                      autoComplete="username"
                      required
                    />
                  </label>
                  <label className="grid gap-2 text-sm">
                    密码
                    <input
                      name="password"
                      type="password"
                      required
                      maxLength={128}
                      autoComplete={
                        registering ? "new-password" : "current-password"
                      }
                    />
                  </label>
                  {registering && (
                    <p className="text-xs text-muted-foreground">
                      密码至少 12 个字符
                    </p>
                  )}
              </>
            </fieldset>
            {(error || validation) && (
              <p
                role="alert"
                className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800"
              >
                {error || validation}
              </p>
            )}
            <Button
              type="submit"
              className="w-full"
              disabled={loading}
            >
              {loading
                ? "处理中…"
                : registering
                  ? "注册"
                  : "登录"}
              <ArrowRight />
            </Button>
          </form>
          <div className="mt-6 text-center text-sm">
            {mode === "login" ? (
              <>
                <span className="text-muted-foreground">还没有账号？</span>
                <Button
                  variant="ghost"
                  size="sm"
                  disabled={loading}
                  onClick={() => onMode("register")}
                >
                  创建账号
                </Button>
              </>
            ) : (
              <Button
                variant="ghost"
                disabled={loading}
                onClick={() => onMode("login")}
              >
                <ChevronLeft />
                返回登录
              </Button>
            )}
          </div>
          <p className="auth-note">数据保存在你自己的空间，随时可导出。</p>
        </div>
      </section>
    </main>
  );
}

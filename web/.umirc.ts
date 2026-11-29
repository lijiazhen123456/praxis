import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { defineConfig } from "umi";
import { PRODUCT_TITLE } from "./src/lib/brand";

const privateVocabulary = resolve(__dirname, "src/data/dk-words.local.json");
const sampleVocabulary = resolve(__dirname, "src/data/dk-words.json");

export default defineConfig({
  npmClient: "pnpm",
  title: PRODUCT_TITLE,
  alias: { "praxis-dk-words": existsSync(privateVocabulary) ? privateVocabulary : sampleVocabulary },
  extraPostCSSPlugins: [require("@tailwindcss/postcss")()],
  // 隔离异步chunk内的esbuild辅助函数，防止压缩后命名冲突。
  esbuildMinifyIIFE: true,
  favicons: ["/logo.svg"],
  links: [{ rel: "icon", href: "/logo.svg", type: "image/svg+xml" }],

  // src/layouts/index.tsx 是 umi 的约定式全局布局，会自动包在下面所有页面外层；
  // 这里不要再把它写成 component，否则同一个布局会被挂载两次（表现为重复登录、双层 Header）。
  routes: [
    { path: "/recruitment", component: "@/pages/recruitment" },
    { path: "/assistant", component: "@/pages/assistant" },
    { path: "/modules/:moduleId", component: "@/pages/generated-module" },
    { path: "/module-builder", component: "@/pages/module-builder" },
    { path: "/missions", redirect: "/" },
    { path: "/career", component: "@/pages/career" },
    { path: "/exam", component: "@/pages/exam" },
    { path: "/womens-health", component: "@/pages/womens-health" },
    { path: "/travel", component: "@/pages/travel" },
    { path: "/growth", redirect: "/career" },
    { path: "/workshop", redirect: "/career" },
    { path: "/practice", component: "@/pages/practice" },
    { path: "/plans", redirect: "/" },
    { path: "/business-ai", redirect: "/assistant" },
    { path: "/evidence", component: "@/pages/evidence" },
    { path: "/skills", redirect: "/career" },
    { path: "/knowledge", component: "@/pages/knowledge" },
    { path: "/reviews", redirect: "/practice" },
    { path: "/evaluations", redirect: "/knowledge" },
    { path: "/operations", redirect: "/settings" },
    { path: "/projects", redirect: "/career" },
    { path: "/goals", redirect: "/" },
    { path: "/tasks", redirect: "/" },
    {
      path: "/ai-breakdown",
      redirect: "/assistant",
    },
    {
      path: "/",
      component: "@/pages/index",
    },
    {
      path: "/setup",
      component: "@/pages/setup",
    },
    {
      path: "/settings",
      component: "@/pages/settings",
    },
  ],

  proxy: {
    "/api": {
      target: "http://127.0.0.1:8090",
      changeOrigin: true,
      pathRewrite: {
        "^/api": "",
      },
    },
  },
});

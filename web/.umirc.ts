import { defineConfig } from 'umi';

export default defineConfig({
  npmClient: 'pnpm',
  // 隔离异步chunk内的esbuild辅助函数，防止压缩后命名冲突。
  esbuildMinifyIIFE: true,

  // src/layouts/index.tsx 是 umi 的约定式全局布局，会自动包在下面所有页面外层；
  // 这里不要再把它写成 component，否则同一个布局会被挂载两次（表现为重复登录、双层 Header）。
  routes: [
    { path: '/plans', component: '@/pages/plans' },
    { path: '/evidence', component: '@/pages/evidence' },
    { path: '/skills', component: '@/pages/skills' },
    { path: '/knowledge', component: '@/pages/knowledge' },
    { path: '/reviews', component: '@/pages/reviews' },
    { path: '/evaluations', component: '@/pages/evaluations' },
    { path: '/operations', component: '@/pages/operations' },
    { path: '/projects', component: '@/pages/projects' },
    { path: '/goals', component: '@/pages/goals' },
    { path: '/tasks', component: '@/pages/tasks' },
    {
      path: '/ai-breakdown',
      component: '@/pages/ai-breakdown',
    },
    {
      path: '/',
      component: '@/pages/index',
    },
    {
       path: '/setup',
       component: '@/pages/setup',
    },
    {
      path: '/settings',
      component: '@/pages/settings',
    },
  ],

  proxy: {
    '/api': {
      target: 'http://127.0.0.1:8090',
      changeOrigin: true,
      pathRewrite: {
        '^/api': '',
      },
    },
  },
});

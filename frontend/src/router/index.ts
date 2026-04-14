import { createRouter, createWebHistory } from "vue-router";
import AdminLayout from "@/layouts/AdminLayout.vue";
import { useAuthStore } from "@/stores/auth";

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: "/login",
      name: "login",
      component: () => import("@/views/LoginView.vue"),
      meta: { public: true },
    },
    {
      path: "/",
      component: AdminLayout,
      redirect: "/dashboard",
      meta: { requiresAuth: true },
      children: [
        { path: "dashboard", name: "dashboard", component: () => import("@/views/DashboardView.vue"), meta: { title: "概览" } },
        {
          path: "knowledge-bases",
          name: "knowledge-bases",
          component: () => import("@/views/KnowledgeBasesView.vue"),
          meta: { title: "知识库" },
        },
        {
          path: "model-config",
          name: "model-config",
          component: () => import("@/views/ModelConfigView.vue"),
          meta: { title: "模型配置" },
        },
        {
          path: "system-prompts",
          name: "system-prompts",
          component: () => import("@/views/SystemPromptsView.vue"),
          meta: { title: "系统提示词" },
        },
        { path: "library", name: "library", component: () => import("@/views/LibraryView.vue"), meta: { title: "文档库" } },
        { path: "retrieval", name: "retrieval", component: () => import("@/views/RetrievalView.vue"), meta: { title: "检索测试" } },
        {
          path: "knowledge-query",
          name: "knowledge-query",
          component: () => import("@/views/KnowledgeChatView.vue"),
          meta: { title: "知识查询", bleed: true },
        },
        {
          path: "user-feedback",
          name: "user-feedback",
          component: () => import("@/views/UserFeedbackView.vue"),
          meta: { title: "用户反馈", adminOnly: true },
        },
        {
          path: "users",
          name: "users",
          component: () => import("@/views/UsersView.vue"),
          meta: { title: "用户管理", adminOnly: true },
        },
      ],
    },
  ],
});

router.beforeEach(async (to, _from, next) => {
  const auth = useAuthStore();

  if (to.meta.public) {
    if (auth.token) {
      try {
        await auth.fetchMe();
      } catch {
        auth.logout();
      }
      if (auth.user) {
        next({ path: "/dashboard" });
        return;
      }
    }
    next();
    return;
  }

  if (!auth.token) {
    next({ path: "/login", query: { redirect: to.fullPath } });
    return;
  }

  if (!auth.user) {
    try {
      await auth.fetchMe();
    } catch {
      auth.logout();
      next({ path: "/login", query: { redirect: to.fullPath } });
      return;
    }
  }

  if (to.meta.adminOnly && !auth.isAdmin) {
    next({ path: "/dashboard" });
    return;
  }

  next();
});

export default router;

<template>
  <el-container class="layout-root">
    <el-aside width="220px" class="aside">
      <div class="brand">RAG 管理平台</div>
      <el-menu
        :router="true"
        :default-active="activeMenuPath"
        background-color="#1d1e1f"
        text-color="#cfd3dc"
        active-text-color="#409eff"
      >
        <el-menu-item index="/dashboard">
          <el-icon><Odometer /></el-icon>
          <span>概览</span>
        </el-menu-item>
        <el-menu-item index="/knowledge-bases">
          <el-icon><FolderOpened /></el-icon>
          <span>知识库</span>
        </el-menu-item>
        <el-menu-item index="/model-config">
          <el-icon><Cpu /></el-icon>
          <span>模型配置</span>
        </el-menu-item>
        <el-menu-item index="/system-prompts">
          <el-icon><EditPen /></el-icon>
          <span>系统提示词</span>
        </el-menu-item>
        <el-menu-item index="/library">
          <el-icon><Upload /></el-icon>
          <span>文档库</span>
        </el-menu-item>
        <el-menu-item index="/retrieval">
          <el-icon><Search /></el-icon>
          <span>检索测试</span>
        </el-menu-item>
        <el-menu-item index="/knowledge-query">
          <el-icon><ChatLineRound /></el-icon>
          <span>知识查询</span>
        </el-menu-item>
        <el-menu-item v-if="auth.isAdmin" index="/user-feedback">
          <el-icon><ChatDotRound /></el-icon>
          <span>用户反馈</span>
        </el-menu-item>
        <el-menu-item v-if="auth.isAdmin" index="/users">
          <el-icon><User /></el-icon>
          <span>用户管理</span>
        </el-menu-item>
      </el-menu>
    </el-aside>
    <el-container>
      <el-header class="header">
        <span class="title">{{ pageTitle }}</span>
        <div class="header-right">
          <span v-if="auth.user" class="user-name">{{ auth.user.username }}</span>
          <el-tag v-if="auth.user" size="small" type="info">{{ roleLabel }}</el-tag>
          <el-button link type="primary" @click="logout">退出</el-button>
        </div>
      </el-header>
      <el-main class="main" :class="{ 'main--bleed': route.meta.bleed }">
        <router-view v-slot="{ Component }">
          <transition name="fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  Odometer,
  FolderOpened,
  Upload,
  Search,
  User,
  ChatLineRound,
  ChatDotRound,
  Cpu,
  EditPen,
} from "@element-plus/icons-vue";
import { useAuthStore } from "@/stores/auth";

const route = useRoute();
const router = useRouter();
const auth = useAuthStore();

const pageTitle = computed(() => (route.meta.title as string) || "");
const activeMenuPath = computed(() => {
  const p = route.path;
  if (p.startsWith("/library")) return "/library";
  if (p.startsWith("/users")) return "/users";
  if (p.startsWith("/knowledge-query")) return "/knowledge-query";
  if (p.startsWith("/model-config")) return "/model-config";
  if (p.startsWith("/system-prompts")) return "/system-prompts";
  if (p.startsWith("/user-feedback")) return "/user-feedback";
  return p;
});
const roleLabel = computed(() => (auth.user?.role === "admin" ? "管理员" : "用户"));

function logout() {
  auth.logout();
  router.push({ path: "/login" });
}
</script>

<style scoped>
.layout-root {
  height: 100vh;
}
.aside {
  background: #1d1e1f;
  border-right: 1px solid #2b2b2c;
}
.brand {
  height: 56px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-weight: 600;
  font-size: 15px;
  border-bottom: 1px solid #2b2b2c;
}
.header {
  height: 56px !important;
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-bottom: 1px solid var(--el-border-color);
  background: var(--el-bg-color);
}
.header-right {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}
.user-name {
  font-size: 13px;
  color: var(--el-text-color-regular);
}
.title {
  font-size: 16px;
  font-weight: 600;
}
.main {
  background: var(--el-fill-color-blank);
  padding: 20px;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.main--bleed {
  padding: 0;
  overflow: hidden;
}
.main--bleed > * {
  flex: 1;
  min-height: 0;
}
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.15s ease;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>

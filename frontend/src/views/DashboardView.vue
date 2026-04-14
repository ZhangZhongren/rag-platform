<template>
  <el-card shadow="never">
    <template #header>服务状态</template>
    <el-skeleton v-if="loading" :rows="3" animated />
    <div v-else-if="health" class="grid">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="状态">{{ health.status }}</el-descriptions-item>
        <el-descriptions-item label="应用">{{ health.app }}</el-descriptions-item>
        <el-descriptions-item label="环境">{{ health.env }}</el-descriptions-item>
      </el-descriptions>
      <el-alert
        title="开发提示"
        type="info"
        :closable="false"
        show-icon
        style="margin-top: 16px"
        description="默认 APP_ENV=dev 时入库任务在 API 进程内同步执行，无需 Redis/Celery Worker。生产环境请设 APP_ENV=production 并启动 Redis + Worker；解析完成后在「文档库」编辑并手动同步向量。"
      />
    </div>
  </el-card>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import * as api from "@/api";

const loading = ref(true);
const health = ref<{ status: string; app: string; env: string } | null>(null);

onMounted(async () => {
  try {
    health.value = await api.getHealth();
  } finally {
    loading.value = false;
  }
});
</script>

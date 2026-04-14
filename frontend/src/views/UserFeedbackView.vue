<template>
  <el-card shadow="never">
    <template #header>用户反馈（回答不准确）</template>
    <el-table v-loading="loading" :data="rows" stripe max-height="640">
      <el-table-column prop="created_at" label="时间" width="180" />
      <el-table-column prop="kb_name" label="知识库" width="140" show-overflow-tooltip />
      <el-table-column prop="user_id" label="用户 ID" min-width="120" show-overflow-tooltip />
      <el-table-column prop="question" label="用户问题" min-width="200" show-overflow-tooltip />
      <el-table-column prop="answer" label="AI 回答" min-width="220" show-overflow-tooltip />
      <el-table-column prop="comment" label="补充说明" width="140" show-overflow-tooltip />
      <el-table-column label="检索片段" width="100">
        <template #default="{ row }">
          <el-button link type="primary" @click="showSources(row)">查看</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="srcVisible" title="关联检索片段" width="720px">
      <el-scrollbar max-height="480px">
        <pre class="src-pre">{{ sourcesText }}</pre>
      </el-scrollbar>
    </el-dialog>
  </el-card>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import * as api from "@/api";
import type { ChatFeedbackRow } from "@/api";

const rows = ref<ChatFeedbackRow[]>([]);
const loading = ref(false);
const srcVisible = ref(false);
const sourcesText = ref("");

async function load() {
  loading.value = true;
  try {
    rows.value = await api.listChatFeedback();
  } finally {
    loading.value = false;
  }
}

function showSources(row: ChatFeedbackRow) {
  sourcesText.value = JSON.stringify(row.sources ?? [], null, 2);
  srcVisible.value = true;
}

onMounted(() => load());
</script>

<style scoped>
.src-pre {
  font-size: 12px;
  white-space: pre-wrap;
  word-break: break-all;
  margin: 0;
}
</style>

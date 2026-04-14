<template>
  <el-card shadow="never">
    <template #header>向量检索</template>
    <el-form inline class="mb">
      <el-form-item label="知识库">
        <el-select v-model="kbId" filterable placeholder="知识库" style="width: 220px" @change="onKbChange">
          <el-option v-for="k in kbs" :key="k.id" :label="k.name" :value="k.id" />
        </el-select>
      </el-form-item>
      <el-form-item label="top_k">
        <el-input-number v-model="topK" :min="1" :max="50" />
      </el-form-item>
      <el-form-item label="邻块扩展">
        <el-input-number v-model="expandNeighborChunks" :min="0" :max="20" />
        <span class="hint">标题与正文常被切成不同块；大于 0 时会把同文档前后相邻块拼进「文本」列。</span>
      </el-form-item>
    </el-form>
    <el-form>
      <el-form-item label="查询">
        <el-input v-model="query" type="textarea" :rows="3" placeholder="输入自然语言问题" style="max-width: 720px" />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" :loading="loading" :disabled="!kbId || !query.trim()" @click="run"> 检索 </el-button>
      </el-form-item>
    </el-form>

    <el-divider />
    <div v-if="result">
      <p v-if="result.result?.rewritten_query" class="muted">改写查询：{{ result.result.rewritten_query }}</p>
      <p v-if="result.result?.rewritten_queries?.length" class="muted">
        多路子查询：{{ result.result.rewritten_queries.join(" · ") }}
      </p>
      <el-table :data="result.result?.candidates ?? []" stripe>
        <el-table-column prop="score" label="分数" width="100" />
        <el-table-column prop="chunk_id" label="chunk_id" min-width="200" show-overflow-tooltip />
        <el-table-column prop="document_id" label="document_id" min-width="200" show-overflow-tooltip />
        <el-table-column prop="text" label="文本" min-width="280" show-overflow-tooltip />
      </el-table>
      <el-collapse class="mt">
        <el-collapse-item title="完整 JSON" name="1">
          <pre class="raw">{{ jsonText }}</pre>
        </el-collapse-item>
      </el-collapse>
    </div>
  </el-card>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import * as api from "@/api";
import { useScopeStore } from "@/stores/scope";

const scope = useScopeStore();
const kbs = ref<api.KnowledgeBase[]>([]);
const kbId = ref(scope.kbId || "");
const query = ref("");
const topK = ref(5);
const expandNeighborChunks = ref(2);
const loading = ref(false);
const result = ref<{
  result?: {
    query: string;
    rewritten_query?: string | null;
    rewritten_queries?: string[] | null;
    candidates: unknown[];
  };
} | null>(null);

const jsonText = computed(() => (result.value ? JSON.stringify(result.value, null, 2) : ""));

async function loadKbs() {
  try {
    kbs.value = await api.listKnowledgeBases();
  } catch {
    kbs.value = [];
  }
}

function onKbChange() {
  scope.kbId = kbId.value;
}

async function run() {
  if (!kbId.value) return;
  scope.kbId = kbId.value;
  loading.value = true;
  try {
    result.value = (await api.retrievalSearch({
      kb_id: kbId.value,
      query: query.value.trim(),
      top_k: topK.value,
      expand_neighbor_chunks: expandNeighborChunks.value,
      filters: {},
    })) as {
      result?: {
        query: string;
        rewritten_query?: string | null;
        rewritten_queries?: string[] | null;
        candidates: unknown[];
      };
    };
  } finally {
    loading.value = false;
  }
}

onMounted(async () => {
  await loadKbs();
  kbId.value = scope.kbId || "";
});
</script>

<style scoped>
.mb {
  margin-bottom: 8px;
}
.mt {
  margin-top: 16px;
}
.muted {
  color: var(--el-text-color-secondary);
  font-size: 13px;
}
.hint {
  margin-left: 8px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  max-width: 420px;
  vertical-align: middle;
  display: inline-block;
}
.raw {
  font-size: 12px;
  max-height: 360px;
  overflow: auto;
}
</style>

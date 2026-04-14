<template>
  <el-card shadow="never">
    <template #header>
      <div class="toolbar">
        <span>系统提示词</span>
        <el-button type="primary" @click="openCreate">新建预设</el-button>
      </div>
    </template>
    <p class="hint">
      为「知识查询」配置多套系统提示词，可指定<strong>默认</strong>；未指定默认时使用列表第一项。分为两类：<strong>有检索片段</strong>时的主提示，与<strong>无检索片段且允许通用回答</strong>时的提示（后者可留空则用内置默认）。
    </p>

    <el-table v-loading="loading" :data="rows" stripe row-key="id">
      <el-table-column label="顺序" width="72" align="center">
        <template #default="{ row, $index }">
          <el-button :disabled="$index === 0" link type="primary" @click="moveRow($index, -1)">↑</el-button>
          <el-button :disabled="$index === rows.length - 1" link type="primary" @click="moveRow($index, 1)">↓</el-button>
        </template>
      </el-table-column>
      <el-table-column label="默认" width="108" align="center">
        <template #default="{ row }">
          <el-tag v-if="row.id === defaultPromptId" size="small" type="success">默认</el-tag>
          <el-button v-else link type="primary" size="small" @click="setDefaultPrompt(row.id)">设为默认</el-button>
        </template>
      </el-table-column>
      <el-table-column prop="name" label="名称" min-width="120" />
      <el-table-column label="有片段提示（摘要）" min-width="200" show-overflow-tooltip>
        <template #default="{ row }">
          {{ preview(row.prompt_rag) }}
        </template>
      </el-table-column>
      <el-table-column label="无片段提示" width="100" align="center">
        <template #default="{ row }">
          <el-tag v-if="row.prompt_no_kb" size="small" type="info">自定义</el-tag>
          <el-tag v-else size="small">内置</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="140" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
          <el-button link type="danger" @click="onDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dlgVisible" :title="dlgTitle" width="640px" destroy-on-close @closed="resetDlg">
      <el-form label-width="132px" size="small">
        <el-form-item label="名称" required>
          <el-input v-model="form.name" placeholder="如：正式版 / 简洁版" />
        </el-form-item>
        <el-form-item label="有检索片段时" required>
          <el-input v-model="form.prompt_rag" type="textarea" :rows="8" placeholder="指导模型如何根据检索片段回答" />
        </el-form-item>
        <el-form-item label="无片段通用回答">
          <el-input
            v-model="formPromptNoKb"
            type="textarea"
            :rows="5"
            placeholder="留空则使用服务端内置默认（适用于「允许无知识库仍回答」时）"
          />
          <div v-if="editing && editing.prompt_no_kb" class="api-key-extra">
            <el-checkbox v-model="wantClearNoKb">改回内置默认（清除自定义无片段提示）</el-checkbox>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlgVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitDlg">保存</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import * as api from "@/api";
import type { SystemPromptPreset } from "@/api";

const loading = ref(false);
const saving = ref(false);
const rows = ref<SystemPromptPreset[]>([]);
const defaultPromptId = ref<string | null>(null);

const dlgVisible = ref(false);
const dlgTitle = ref("新建预设");
const editing = ref<SystemPromptPreset | null>(null);
const form = ref({ name: "", prompt_rag: "", prompt_no_kb: "" as string | null });
const formPromptNoKb = ref("");
const wantClearNoKb = ref(false);

function preview(s: string) {
  const t = (s || "").replace(/\s+/g, " ").trim();
  return t.length > 80 ? t.slice(0, 80) + "…" : t;
}

async function load() {
  loading.value = true;
  try {
    const p = await api.getChatRagProfile();
    rows.value = [...p.system_prompts].sort((a, b) => a.sort_order - b.sort_order);
    defaultPromptId.value = p.default_system_prompt_id || rows.value[0]?.id || null;
  } catch {
    rows.value = [];
  } finally {
    loading.value = false;
  }
}

function resetDlg() {
  editing.value = null;
  wantClearNoKb.value = false;
}

const DEFAULT_RAG_HINT =
  "你是企业知识库助手。仅根据下面「检索到的片段」回答用户问题；" +
  "若片段不足以回答，请明确说明并避免编造事实。用中文简洁回答，可使用 Markdown。";

function openCreate() {
  dlgTitle.value = "新建预设";
  editing.value = null;
  form.value = { name: "", prompt_rag: DEFAULT_RAG_HINT, prompt_no_kb: null };
  formPromptNoKb.value = "";
  wantClearNoKb.value = false;
  dlgVisible.value = true;
}

function openEdit(row: SystemPromptPreset) {
  dlgTitle.value = "编辑预设";
  editing.value = row;
  form.value = {
    name: row.name,
    prompt_rag: row.prompt_rag,
    prompt_no_kb: row.prompt_no_kb,
  };
  formPromptNoKb.value = row.prompt_no_kb ?? "";
  wantClearNoKb.value = false;
  dlgVisible.value = true;
}

async function submitDlg() {
  if (!form.value.name.trim()) {
    ElMessage.warning("请填写名称");
    return;
  }
  if (!form.value.prompt_rag.trim()) {
    ElMessage.warning("请填写「有检索片段时」的系统提示");
    return;
  }
  saving.value = true;
  try {
    if (editing.value) {
      const body: Parameters<typeof api.patchSystemPrompt>[1] = {
        name: form.value.name.trim(),
        prompt_rag: form.value.prompt_rag.trim(),
      };
      if (wantClearNoKb.value) {
        body.prompt_no_kb = null;
      } else if (formPromptNoKb.value.trim()) {
        body.prompt_no_kb = formPromptNoKb.value.trim();
      } else {
        body.prompt_no_kb = null;
      }
      await api.patchSystemPrompt(editing.value.id, body);
      ElMessage.success("已保存");
    } else {
      await api.createSystemPrompt({
        name: form.value.name.trim(),
        prompt_rag: form.value.prompt_rag.trim(),
        prompt_no_kb: formPromptNoKb.value.trim() || null,
      });
      ElMessage.success("已创建");
    }
    dlgVisible.value = false;
    await load();
  } finally {
    saving.value = false;
  }
}

async function onDelete(row: SystemPromptPreset) {
  try {
    await ElMessageBox.confirm(`确定删除预设「${row.name}」？`, "删除", { type: "warning" });
  } catch {
    return;
  }
  await api.deleteSystemPrompt(row.id);
  ElMessage.success("已删除");
  await load();
}

async function moveRow(index: number, delta: number) {
  const j = index + delta;
  if (j < 0 || j >= rows.value.length) return;
  const arr = [...rows.value];
  [arr[index], arr[j]] = [arr[j], arr[index]];
  rows.value = arr;
  await api.reorderSystemPrompts(arr.map((r) => r.id));
  ElMessage.success("顺序已更新");
  await load();
}

async function setDefaultPrompt(id: string) {
  defaultPromptId.value = id;
  await api.patchChatRagProfile({ default_system_prompt_id: id });
  ElMessage.success("已设为默认系统提示词");
}

onMounted(() => load());
</script>

<style scoped>
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.hint {
  font-size: 13px;
  color: var(--el-text-color-secondary);
  margin: 0 0 16px;
  line-height: 1.5;
}
.api-key-extra {
  margin-top: 6px;
}
</style>

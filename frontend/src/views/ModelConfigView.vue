<template>
  <el-card shadow="never">
    <template #header>
      <div class="toolbar">
        <span>模型配置</span>
        <el-button type="primary" @click="openCreate">新建预设</el-button>
      </div>
    </template>
    <p class="hint">
      预设按列表顺序排列：<strong>第一项</strong>为新建对话时的默认模型（也可单独指定「默认」）。知识查询中可选择此处配置的预设。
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
          <el-tag v-if="row.id === defaultPresetId" size="small" type="success">默认</el-tag>
          <el-button v-else link type="primary" size="small" @click="setDefaultPreset(row.id)">设为默认</el-button>
        </template>
      </el-table-column>
      <el-table-column prop="name" label="名称" min-width="120" />
      <el-table-column prop="model" label="模型" min-width="120" show-overflow-tooltip />
      <el-table-column label="类型" width="120">
        <template #default="{ row }">
          {{ row.provider === "ollama" ? "Ollama" : "OpenAI 兼容" }}
        </template>
      </el-table-column>
      <el-table-column label="密钥" width="72" align="center">
        <template #default="{ row }">
          <el-tag :type="row.api_key_set ? 'success' : 'info'" size="small">{{
            row.api_key_set ? "已填" : "无"
          }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="140" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
          <el-button link type="danger" @click="onDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dlgVisible" :title="dlgTitle" width="520px" destroy-on-close @closed="resetDlg">
      <el-form label-width="108px" size="small">
        <el-form-item label="名称" required>
          <el-input v-model="form.name" placeholder="如：生产 GPT4" />
        </el-form-item>
        <el-form-item label="类型">
          <el-select v-model="form.provider" style="width: 100%">
            <el-option label="OpenAI 兼容 API" value="openai_compatible" />
            <el-option label="Ollama（/v1）" value="ollama" />
          </el-select>
        </el-form-item>
        <el-form-item label="Base URL">
          <el-input v-model="formBaseUrl" clearable :placeholder="formBaseUrlPlaceholder" />
        </el-form-item>
        <el-form-item label="API Key">
          <el-input
            v-model="formApiKey"
            type="password"
            show-password
            clearable
            :placeholder="formApiKeyPlaceholder"
          />
          <div v-if="editing?.api_key_set" class="api-key-extra">
            <el-checkbox v-model="wantClearApiKey">清除已保存的密钥</el-checkbox>
          </div>
        </el-form-item>
        <el-form-item label="模型名" required>
          <el-input v-model="form.model" :placeholder="formModelPlaceholder" />
        </el-form-item>
        <el-form-item label="max_tokens">
          <el-input-number v-model="form.max_tokens" :min="64" :max="200000" :step="256" style="width: 100%" />
        </el-form-item>
        <el-form-item label="temperature">
          <el-slider v-model="form.temperature" :min="0" :max="2" :step="0.05" show-input />
        </el-form-item>
        <el-form-item label="top_p">
          <el-input-number v-model="formTopP" :min="0" :max="1" :step="0.05" :precision="2" style="width: 100%" />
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
import { computed, onMounted, ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import * as api from "@/api";
import type { LlmProvider, ModelPreset } from "@/api";

const loading = ref(false);
const saving = ref(false);
const rows = ref<ModelPreset[]>([]);
const defaultPresetId = ref<string | null>(null);

const dlgVisible = ref(false);
const dlgTitle = ref("新建预设");
const editing = ref<ModelPreset | null>(null);
const form = ref({
  name: "",
  provider: "openai_compatible" as LlmProvider,
  model: "gpt-4o-mini",
  max_tokens: 4096,
  temperature: 0.3,
  top_p: null as number | null,
});
const formBaseUrl = ref("");
const formTopP = ref<number | undefined>(undefined);
const formApiKey = ref("");
const wantClearApiKey = ref(false);

const formApiKeyPlaceholder = computed(() =>
  editing.value?.api_key_set ? "已保存密钥，留空不修改" : "可选"
);

const formBaseUrlPlaceholder = computed(() =>
  form.value.provider === "ollama"
    ? "如 http://127.0.0.1:11434（与 curl 根地址一致即可，后端会补 /v1）"
    : "留空则用服务端环境变量 OPENAI_BASE_URL"
);

const formModelPlaceholder = computed(() =>
  form.value.provider === "ollama"
    ? "与 ollama list 完全一致，含标签，如 llama3.2:3b、gemma3:4b"
    : "如 gpt-4o-mini"
);

async function load() {
  loading.value = true;
  try {
    const p = await api.getChatRagProfile();
    rows.value = [...p.model_presets].sort((a, b) => a.sort_order - b.sort_order);
    defaultPresetId.value = p.default_model_preset_id || rows.value[0]?.id || null;
  } catch {
    rows.value = [];
  } finally {
    loading.value = false;
  }
}

function resetDlg() {
  editing.value = null;
  formApiKey.value = "";
  wantClearApiKey.value = false;
}

function openCreate() {
  dlgTitle.value = "新建预设";
  editing.value = null;
  form.value = {
    name: "",
    provider: "openai_compatible",
    model: "gpt-4o-mini",
    max_tokens: 4096,
    temperature: 0.3,
    top_p: null,
  };
  formBaseUrl.value = "";
  formTopP.value = undefined;
  dlgVisible.value = true;
}

function openEdit(row: ModelPreset) {
  dlgTitle.value = "编辑预设";
  editing.value = row;
  form.value = {
    name: row.name,
    provider: row.provider,
    model: row.model,
    max_tokens: row.max_tokens,
    temperature: row.temperature,
    top_p: row.top_p,
  };
  formBaseUrl.value = row.base_url ?? "";
  formTopP.value = row.top_p ?? undefined;
  formApiKey.value = "";
  wantClearApiKey.value = false;
  dlgVisible.value = true;
}

async function submitDlg() {
  if (!form.value.name.trim() || !form.value.model.trim()) {
    ElMessage.warning("请填写名称与模型名");
    return;
  }
  form.value.top_p = formTopP.value ?? null;
  saving.value = true;
  try {
    if (editing.value) {
      const body: Parameters<typeof api.patchModelPreset>[1] = {
        name: form.value.name.trim(),
        provider: form.value.provider,
        base_url: formBaseUrl.value.trim() || null,
        model: form.value.model.trim(),
        max_tokens: form.value.max_tokens,
        temperature: form.value.temperature,
        top_p: form.value.top_p,
      };
      if (formApiKey.value.trim()) body.api_key = formApiKey.value.trim();
      else if (wantClearApiKey.value && editing.value.api_key_set) body.api_key = "";
      await api.patchModelPreset(editing.value.id, body);
      ElMessage.success("已保存");
    } else {
      await api.createModelPreset({
        name: form.value.name.trim(),
        provider: form.value.provider,
        base_url: formBaseUrl.value.trim() || null,
        api_key: formApiKey.value.trim() || undefined,
        model: form.value.model.trim(),
        max_tokens: form.value.max_tokens,
        temperature: form.value.temperature,
        top_p: form.value.top_p ?? undefined,
      });
      ElMessage.success("已创建");
    }
    dlgVisible.value = false;
    await load();
  } finally {
    saving.value = false;
  }
}

async function onDelete(row: ModelPreset) {
  try {
    await ElMessageBox.confirm(`确定删除预设「${row.name}」？`, "删除", { type: "warning" });
  } catch {
    return;
  }
  await api.deleteModelPreset(row.id);
  ElMessage.success("已删除");
  await load();
}

async function moveRow(index: number, delta: number) {
  const j = index + delta;
  if (j < 0 || j >= rows.value.length) return;
  const arr = [...rows.value];
  [arr[index], arr[j]] = [arr[j], arr[index]];
  rows.value = arr;
  await api.reorderModelPresets(arr.map((r) => r.id));
  ElMessage.success("顺序已更新");
  await load();
}

async function setDefaultPreset(id: string) {
  defaultPresetId.value = id;
  await api.patchChatRagProfile({ default_model_preset_id: id });
  ElMessage.success("已设为默认模型");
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

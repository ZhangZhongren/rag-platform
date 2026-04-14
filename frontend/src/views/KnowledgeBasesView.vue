<template>
  <el-card shadow="never">
    <template #header>
      <div class="toolbar">
        <span>知识库</span>
        <div class="filters">
          <el-button type="primary" @click="openCreate">新建知识库</el-button>
        </div>
      </div>
    </template>

    <el-table v-loading="loading" :data="rows" stripe>
      <el-table-column prop="name" label="名称" min-width="140" />
      <el-table-column prop="description" label="描述" min-width="180" show-overflow-tooltip />
      <el-table-column prop="status" label="状态" width="90" />
      <el-table-column label="向量库" width="100">
        <template #default="{ row }">
          <el-tag v-if="row.vector_store_status === 'online'" type="success" size="small">在线</el-tag>
          <el-tag v-else type="info" size="small">离线</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="id" label="ID" min-width="260" show-overflow-tooltip />
      <el-table-column label="操作" width="160" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="openConfig(row)">配置</el-button>
          <el-button link type="danger" @click="confirmDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-divider />

    <div class="section-title">新建对话 · 默认知识库顺序</div>
    <p class="kb-default-hint">
      自上而下为检索优先级，与知识查询中的多库顺序一致。保存后，在「知识查询」新建对话时将默认使用该顺序（仍可在单次对话设置中修改）。
    </p>
    <div v-for="(kid, idx) in defaultKbIds" :key="`${kid}-${idx}`" class="kb-def-row">
      <span class="kb-def-name">{{ kbLabel(kid) }}</span>
      <span class="kb-def-actions">
        <el-button :disabled="idx === 0" link type="primary" @click="moveDefaultKb(idx, -1)">上移</el-button>
        <el-button :disabled="idx === defaultKbIds.length - 1" link type="primary" @click="moveDefaultKb(idx, 1)">下移</el-button>
        <el-button link type="danger" @click="removeDefaultKb(idx)">移除</el-button>
      </span>
    </div>
    <el-select
      v-model="kbToAddDefault"
      filterable
      clearable
      placeholder="添加知识库到默认顺序"
      class="kb-def-add"
      @change="onAddDefaultKb"
    >
      <el-option v-for="k in kbsAvailableForDefault" :key="k.id" :label="k.name" :value="k.id" />
    </el-select>
    <div class="kb-def-save">
      <el-button type="primary" :loading="savingDefault" :disabled="!defaultKbIds.length" @click="saveDefaultKbOrder">
        保存默认顺序
      </el-button>
    </div>

    <el-dialog
      v-model="dlgCreate"
      title="新建知识库"
      width="920px"
      top="4vh"
      destroy-on-close
      class="kb-dialog"
      @closed="onCreateClosed"
    >
      <el-scrollbar max-height="72vh">
        <el-form :model="form" label-width="88px" class="kb-basic">
          <el-form-item label="名称" required>
            <el-input v-model="form.name" />
          </el-form-item>
          <el-form-item label="描述">
            <el-input v-model="form.description" type="textarea" :rows="2" />
          </el-form-item>
        </el-form>
        <div class="section-title">知识库配置</div>
        <PipelineConfigEditor
          v-if="dlgCreate && defaultTenantId"
          ref="pipelineCreateRef"
          :tenant-id="defaultTenantId"
          :kb-id="null"
          :show-save-button="false"
        />
        <el-alert v-else type="warning" :closable="false" show-icon title="正在解析默认租户，请稍候。" />
      </el-scrollbar>
      <template #footer>
        <el-button @click="dlgCreate = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="!defaultTenantId || !form.name.trim()" @click="submitCreate">
          创建
        </el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="dlgConfig"
      title="知识库配置"
      width="920px"
      top="4vh"
      destroy-on-close
      class="kb-dialog"
    >
      <el-scrollbar v-if="configKb" max-height="72vh">
        <PipelineConfigEditor
          :key="configKb.id"
          :tenant-id="configKb.tenant_id"
          :kb-id="configKb.id"
          :show-save-button="true"
        />
      </el-scrollbar>
      <template #footer>
        <el-button @click="dlgConfig = false">关闭</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import * as api from "@/api";
import type { KnowledgeBase } from "@/api";
import PipelineConfigEditor from "@/components/PipelineConfigEditor.vue";

const defaultTenantId = ref("");
const rows = ref<api.KnowledgeBase[]>([]);
const loading = ref(false);
const dlgCreate = ref(false);
const dlgConfig = ref(false);
const saving = ref(false);
const form = ref({ name: "", description: "" });
const configKb = ref<KnowledgeBase | null>(null);

const pipelineCreateRef = ref<InstanceType<typeof PipelineConfigEditor> | null>(null);

const defaultKbIds = ref<string[]>([]);
const kbToAddDefault = ref<string | null>(null);
const savingDefault = ref(false);

const kbsAvailableForDefault = computed(() => rows.value.filter((k) => !defaultKbIds.value.includes(k.id)));

function kbLabel(id: string) {
  return rows.value.find((k) => k.id === id)?.name ?? id.slice(0, 8);
}

async function loadDefaultKbOrder() {
  try {
    const p = await api.getChatRagProfile();
    if (p.default_kb_ids?.length) {
      defaultKbIds.value = [...p.default_kb_ids];
    } else if (rows.value.length) {
      defaultKbIds.value = [rows.value[0].id];
    }
  } catch {
    if (rows.value.length && !defaultKbIds.value.length) {
      defaultKbIds.value = [rows.value[0].id];
    }
  }
}

function moveDefaultKb(idx: number, delta: number) {
  const j = idx + delta;
  const arr = [...defaultKbIds.value];
  if (j < 0 || j >= arr.length) return;
  [arr[idx], arr[j]] = [arr[j], arr[idx]];
  defaultKbIds.value = arr;
}

function removeDefaultKb(idx: number) {
  defaultKbIds.value = defaultKbIds.value.filter((_, i) => i !== idx);
}

function onAddDefaultKb(id: string | null) {
  if (!id) return;
  if (!defaultKbIds.value.includes(id)) defaultKbIds.value = [...defaultKbIds.value, id];
  kbToAddDefault.value = null;
}

async function saveDefaultKbOrder() {
  if (!defaultKbIds.value.length) {
    ElMessage.warning("请至少保留一个知识库");
    return;
  }
  savingDefault.value = true;
  try {
    await api.patchChatRagProfile({ default_kb_ids: defaultKbIds.value });
    ElMessage.success("已保存默认知识库顺序");
  } finally {
    savingDefault.value = false;
  }
}

async function loadKbs() {
  loading.value = true;
  try {
    rows.value = await api.listKnowledgeBases();
  } catch {
    rows.value = [];
  } finally {
    loading.value = false;
  }
}

async function openCreate() {
  try {
    defaultTenantId.value = await api.resolveDefaultTenantId();
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : "无法解析默认租户");
    return;
  }
  form.value = { name: "", description: "" };
  dlgCreate.value = true;
}

function onCreateClosed() {
  form.value = { name: "", description: "" };
}

function openConfig(row: KnowledgeBase) {
  configKb.value = row;
  dlgConfig.value = true;
}

async function confirmDelete(row: KnowledgeBase) {
  try {
    await ElMessageBox.confirm(
      `确定删除知识库「${row.name}」吗？将删除其下文档与向量索引，且无法恢复。若该库在默认顺序中，也会自动移除。`,
      "删除知识库",
      { type: "warning", confirmButtonText: "删除", cancelButtonText: "取消" }
    );
  } catch {
    return;
  }
  try {
    await api.deleteKnowledgeBase(row.id);
    ElMessage.success("已删除知识库");
    defaultKbIds.value = defaultKbIds.value.filter((id) => id !== row.id);
    if (configKb.value?.id === row.id) {
      dlgConfig.value = false;
      configKb.value = null;
    }
    await loadKbs();
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : "删除失败");
  }
}

async function submitCreate() {
  if (!form.value.name.trim()) {
    ElMessage.warning("请填写名称");
    return;
  }
  saving.value = true;
  try {
    const kb = await api.createKnowledgeBase({
      name: form.value.name.trim(),
      description: form.value.description || null,
    });
    const ok = await pipelineCreateRef.value?.saveAllModules(kb.id, { quiet: true });
    if (!ok) {
      ElMessage.warning("知识库已创建，但知识库配置未全部保存成功，请稍后在「配置」中补全。");
      dlgCreate.value = false;
      await loadKbs();
      return;
    }
    ElMessage.success("已创建知识库并完成知识库配置");
    dlgCreate.value = false;
    await loadKbs();
  } finally {
    saving.value = false;
  }
}

onMounted(async () => {
  try {
    defaultTenantId.value = await api.resolveDefaultTenantId();
  } catch {
    defaultTenantId.value = "";
  }
  await loadKbs();
  await loadDefaultKbOrder();
});
</script>

<style scoped>
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}
.filters {
  display: flex;
  gap: 12px;
  align-items: center;
}
.kb-basic {
  max-width: 640px;
  margin-bottom: 8px;
}
.section-title {
  font-weight: 600;
  margin: 12px 0 8px;
  font-size: 14px;
}
.kb-default-hint {
  font-size: 13px;
  color: var(--el-text-color-secondary);
  margin: 0 0 12px;
  line-height: 1.5;
}
.kb-def-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 10px;
  margin-bottom: 6px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  font-size: 13px;
}
.kb-def-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  margin-right: 8px;
}
.kb-def-actions {
  flex-shrink: 0;
  white-space: nowrap;
}
.kb-def-add {
  width: 100%;
  max-width: 400px;
  margin-top: 8px;
}
.kb-def-save {
  margin-top: 12px;
}
</style>

<style>
.kb-dialog .el-dialog__body {
  padding-top: 8px;
}
</style>

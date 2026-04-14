<template>
  <el-card shadow="never">
    <template #header>
      <div class="toolbar">
        <span>用户管理</span>
        <el-button type="primary" @click="openCreate">新建用户</el-button>
      </div>
    </template>

    <el-table v-loading="loading" :data="rows" stripe>
      <el-table-column prop="username" label="用户名" min-width="140" />
      <el-table-column prop="role" label="角色" width="100">
        <template #default="{ row }">
          <el-tag v-if="row.role === 'admin'" type="danger" size="small">管理员</el-tag>
          <el-tag v-else type="info" size="small">普通用户</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="is_active" label="状态" width="90">
        <template #default="{ row }">
          <el-tag v-if="row.is_active" type="success" size="small">启用</el-tag>
          <el-tag v-else type="info" size="small">禁用</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="创建时间" min-width="180" />
    </el-table>

    <el-dialog v-model="dlg" title="新建普通用户" width="440px" @closed="resetForm">
      <el-form label-width="88px">
        <el-form-item label="用户名" required>
          <el-input v-model="form.username" maxlength="128" show-word-limit />
        </el-form-item>
        <el-form-item label="密码" required>
          <el-input v-model="form.password" type="password" show-password autocomplete="new-password" />
        </el-form-item>
        <p class="hint">密码至少 8 位；新建账号角色为「普通用户」。</p>
      </el-form>
      <template #footer>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="!canSubmit" @click="submit">创建</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { ElMessage } from "element-plus";
import * as api from "@/api";
import type { AuthUser } from "@/api";

const rows = ref<AuthUser[]>([]);
const loading = ref(false);
const dlg = ref(false);
const saving = ref(false);
const form = ref({ username: "", password: "" });

const canSubmit = computed(() => form.value.username.trim().length >= 2 && form.value.password.length >= 8);

async function load() {
  loading.value = true;
  try {
    rows.value = await api.listUsers();
  } finally {
    loading.value = false;
  }
}

function openCreate() {
  form.value = { username: "", password: "" };
  dlg.value = true;
}

function resetForm() {
  form.value = { username: "", password: "" };
}

async function submit() {
  if (!canSubmit.value) return;
  saving.value = true;
  try {
    await api.createUser({
      username: form.value.username.trim(),
      password: form.value.password,
    });
    ElMessage.success("已创建用户");
    dlg.value = false;
    await load();
  } finally {
    saving.value = false;
  }
}

onMounted(() => {
  load();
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
.hint {
  margin: 0 0 0 88px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
</style>

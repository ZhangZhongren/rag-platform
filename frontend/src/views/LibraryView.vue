<template>
  <div class="library-page">
    <div class="toolbar">
      <el-button type="primary" :disabled="!bootOk" @click="openCreateLib">新建文档库</el-button>
      <el-button type="success" :disabled="!bootOk || libraries.length === 0" @click="openUpload">上传文档</el-button>
    </div>

    <el-container class="split">
      <el-aside width="300px" class="tree-aside">
        <el-skeleton v-if="treeLoading" :rows="6" animated />
        <el-tree
          v-else-if="bootOk"
          :data="treeData"
          :props="{ label: 'label', children: 'children' }"
          node-key="id"
          highlight-current
          default-expand-all
          @node-click="onTreeNodeClick"
        >
          <template #default="{ node, data }">
            <span class="tree-node-row">
              <span class="tree-node-label">
                <span class="tree-node-title">{{ node.label }}</span>
                <el-tooltip
                  v-if="data.documentId && data.vectorSynced"
                  content="已向量化"
                  placement="top"
                  :show-after="200"
                >
                  <el-icon class="tree-vector-ok" aria-hidden="true"><CircleCheckFilled /></el-icon>
                </el-tooltip>
              </span>
              <span class="tree-node-actions">
                <el-tooltip v-if="isLibraryNode(data)" content="删除文档库" placement="right" :show-after="400">
                  <el-button
                    type="danger"
                    link
                    class="tree-del-btn"
                    :icon="Delete"
                    aria-label="删除文档库"
                    @click.stop="confirmDeleteLibrary(data)"
                  />
                </el-tooltip>
                <el-tooltip v-else-if="data.documentId" content="删除文档" placement="right" :show-after="400">
                  <el-button
                    type="danger"
                    link
                    class="tree-del-btn"
                    :icon="Delete"
                    aria-label="删除文档"
                    @click.stop="confirmDeleteDocument(data)"
                  />
                </el-tooltip>
              </span>
            </span>
          </template>
        </el-tree>
        <el-empty v-else :description="bootstrapError || '正在加载…'" />
      </el-aside>
      <el-main class="editor-main">
        <template v-if="!selectedDocumentId">
          <el-empty description="在左侧展开文档库并选择一篇文档进行编辑" />
        </template>
        <template v-else>
          <div class="editor-head">
            <div class="editor-title">
              <span class="filename">{{ doc?.filename }}</span>
              <el-tag v-if="doc" size="small" type="info">{{ doc.status }}</el-tag>
              <span v-if="doc?.vector_synced_at" class="sync-hint">已向量化 {{ doc.vector_synced_at }}</span>
              <el-tag v-else-if="doc" size="small" type="warning">向量未同步</el-tag>
            </div>
            <div class="editor-actions">
              <el-button :loading="saving" @click="saveDraft">保存</el-button>
              <el-button type="success" :loading="syncing" @click="syncVector">同步到向量库</el-button>
            </div>
          </div>
          <div class="editor-body">
            <p class="editor-tip">
              使用下方 Markdown 编辑器修改正文（块之间仍以空行分隔）；保存后需「同步到向量库」才会更新检索。
            </p>
            <div class="md-editor-wrap">
              <MdEditor
                v-model="mdBody"
                :id="mdEditorDomId"
                class="md-editor-fill"
                language="zh-CN"
                :preview="true"
                theme="light"
                preview-theme="default"
              />
            </div>
          </div>
        </template>
      </el-main>
    </el-container>

    <el-dialog v-model="createLibVisible" title="新建文档库" width="480px" @closed="resetCreateLib">
      <el-form label-width="88px">
        <el-form-item label="名称" required>
          <el-input v-model="createLibName" placeholder="例如：产品手册" maxlength="255" show-word-limit />
        </el-form-item>
        <el-form-item label="知识库" required>
          <el-select v-model="createLibKbId" filterable placeholder="选择关联知识库" style="width: 100%">
            <el-option v-for="k in tenantKbs" :key="k.id" :label="k.name" :value="k.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="createLibDesc" type="textarea" :rows="2" placeholder="可选" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createLibVisible = false">取消</el-button>
        <el-button type="primary" :loading="createLibLoading" :disabled="!canSubmitCreateLib" @click="submitCreateLib">
          创建
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="uploadVisible" title="上传并解析" width="640px" @closed="resetUpload">
      <el-form label-width="96px">
        <el-form-item label="文档库" required>
          <el-select v-model="uploadLibraryId" filterable placeholder="选择文档库" style="width: 100%">
            <el-option v-for="lib in libraries" :key="lib.id" :label="lib.name" :value="lib.id" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="uploadSource !== 'excel'" label="标题" required>
          <el-input v-model="uploadTitle" maxlength="255" show-word-limit placeholder="文档显示名称（将用作保存的文件名）" />
        </el-form-item>
        <el-form-item label="来源" required>
          <el-radio-group v-model="uploadSource">
            <el-radio label="file">上传文件</el-radio>
            <el-radio label="paste">粘贴内容</el-radio>
            <el-radio label="excel">Excel 批量</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="uploadSource === 'excel'" label="模版">
          <el-button type="primary" link @click="onDownloadExcelTemplate">下载模版（xlsx）</el-button>
          <span class="excel-hint">首行固定为「标题」「正文」列，从第 2 行起为数据；HTML 正文将走 Docling 解析。</span>
        </el-form-item>
        <el-form-item v-if="uploadSource === 'file'" label="文件" required>
          <el-upload :auto-upload="false" :limit="1" :on-change="onUploadPick" :on-remove="clearPickedFile" drag>
            <el-icon class="el-icon--upload"><upload-filled /></el-icon>
            <div class="el-upload__text">拖拽或点击选择</div>
          </el-upload>
        </el-form-item>
        <el-form-item v-else-if="uploadSource === 'paste'" label="正文" required>
          <el-input
            v-model="pasteContent"
            type="textarea"
            :rows="12"
            placeholder="可粘贴纯文本或 HTML。检测到 HTML 时将自动使用 Docling 转换；纯文本则按普通文本解析。"
          />
        </el-form-item>
        <el-form-item v-else label="Excel 文件" required>
          <el-upload
            :auto-upload="false"
            :limit="1"
            accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            :on-change="onUploadPick"
            :on-remove="clearPickedFile"
            drag
          >
            <el-icon class="el-icon--upload"><upload-filled /></el-icon>
            <div class="el-upload__text">仅支持 .xlsx，请使用下载的模版或同结构文件</div>
          </el-upload>
        </el-form-item>
      </el-form>
      <p v-if="uploadFeedback" class="hint">{{ uploadFeedback }}</p>
      <template #footer>
        <el-button @click="uploadVisible = false">关闭</el-button>
        <el-button type="primary" :loading="uploading" :disabled="!canSubmitUpload" @click="submitUpload">提交解析</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { CircleCheckFilled, Delete, UploadFilled } from "@element-plus/icons-vue";
import type { UploadFile } from "element-plus";
import { MdEditor } from "md-editor-v3";
import "md-editor-v3/lib/style.css";
import * as api from "@/api";
import type { DocumentDetail, DocumentLibrary, DocumentSummary, KnowledgeBase } from "@/api";

type BlockRow = Record<string, unknown> & { block_id?: string; text: string; block_type?: string };

interface TreeNode {
  id: string;
  label: string;
  libraryId?: string;
  documentId?: string;
  /** 已向量化（vector_synced_at 有值） */
  vectorSynced?: boolean;
  children?: TreeNode[];
}

const bootOk = ref(false);
const bootstrapError = ref<string | null>(null);
const libraries = ref<DocumentLibrary[]>([]);
const docsByLibrary = ref<Record<string, DocumentSummary[]>>({});
const tenantKbs = ref<KnowledgeBase[]>([]);
const treeLoading = ref(false);

const selectedLibraryId = ref<string | null>(null);
const selectedDocumentId = ref<string | null>(null);

const mdEditorDomId = computed(() =>
  selectedDocumentId.value ? `library-md-${selectedDocumentId.value}` : "library-md-empty"
);
const doc = ref<DocumentDetail | null>(null);
const mdBody = ref("");
const blockRows = ref<BlockRow[]>([]);
const saving = ref(false);
const syncing = ref(false);

const createLibVisible = ref(false);
const createLibName = ref("");
const createLibKbId = ref("");
const createLibDesc = ref("");
const createLibLoading = ref(false);

const uploadVisible = ref(false);
const uploadLibraryId = ref("");
const uploadTitle = ref("");
const uploadSource = ref<"file" | "paste" | "excel">("file");
const pickedUploadFile = ref<File | null>(null);
const pasteContent = ref("");
const uploading = ref(false);
const uploadFeedback = ref("");

const treeData = computed<TreeNode[]>(() =>
  libraries.value.map((lib) => ({
    id: `lib-${lib.id}`,
    label: lib.name,
    libraryId: lib.id,
    children: (docsByLibrary.value[lib.id] || []).map((d) => ({
      id: d.id,
      label: d.filename,
      documentId: d.id,
      libraryId: lib.id,
      vectorSynced: !!d.vector_synced_at,
    })),
  }))
);

const canSubmitCreateLib = computed(() => createLibName.value.trim().length > 0 && !!createLibKbId.value);

const uploadLibKbId = computed(() => {
  const lib = libraries.value.find((l) => l.id === uploadLibraryId.value);
  return lib?.kb_id ?? "";
});

const canSubmitUpload = computed(() => {
  if (!uploadLibraryId.value || !uploadLibKbId.value) return false;
  if (uploadSource.value === "excel") {
    const f = pickedUploadFile.value;
    return !!f && f.name.toLowerCase().endsWith(".xlsx");
  }
  if (!uploadTitle.value.trim()) return false;
  if (uploadSource.value === "file") return !!pickedUploadFile.value;
  return !!pasteContent.value.trim();
});

watch(uploadSource, (v) => {
  if (v === "file") pasteContent.value = "";
  else if (v === "paste") pickedUploadFile.value = null;
  else {
    pasteContent.value = "";
    pickedUploadFile.value = null;
  }
});

function blocksToMd(blocks: BlockRow[]): string {
  return blocks.map((b) => (typeof b.text === "string" ? b.text : "")).join("\n\n");
}

function mdToBlocks(md: string, prev: BlockRow[]): BlockRow[] {
  const rawParts = md.split(/\n\n+/);
  const out: BlockRow[] = [];
  for (let i = 0; i < rawParts.length; i++) {
    const text = rawParts[i] ?? "";
    const old = prev[i];
    out.push({
      ...old,
      block_id: typeof old?.block_id === "string" ? old.block_id : `block-${i}`,
      text,
      block_type: typeof old?.block_type === "string" ? old.block_type : "text",
    });
  }
  if (out.length === 0) {
    out.push({ block_id: "block-0", text: "", block_type: "text" });
  }
  return out;
}

async function loadTenantKbs() {
  tenantKbs.value = await api.listKnowledgeBases();
}

async function loadLibrariesAndDocs() {
  treeLoading.value = true;
  try {
    libraries.value = await api.listDocumentLibraries();
    const entries = await Promise.all(
      libraries.value.map(async (lib) => {
        const docs = await api.listDocumentsInLibrary(lib.id);
        return [lib.id, docs] as const;
      })
    );
    docsByLibrary.value = Object.fromEntries(entries);
  } finally {
    treeLoading.value = false;
  }
}

async function loadDocument(documentId: string) {
  const d = await api.getDocument(documentId);
  doc.value = d;
  const raw =
    d.draft_content && typeof d.draft_content === "object" ? (d.draft_content as { blocks?: unknown }).blocks : null;
  blockRows.value = Array.isArray(raw)
    ? (JSON.parse(JSON.stringify(raw)) as BlockRow[]).map((b) => ({
        ...b,
        text: typeof b.text === "string" ? b.text : "",
      }))
    : [];
  mdBody.value = blocksToMd(blockRows.value);
}

function isLibraryNode(data: TreeNode): boolean {
  return !!data.libraryId && !data.documentId;
}

async function confirmDeleteDocument(data: TreeNode) {
  const docId = data.documentId;
  if (!docId) return;
  const name = data.label || "该文档";
  try {
    await ElMessageBox.confirm(
      `确定删除文档「${name}」？将删除解析内容与分块，并清理知识库向量表中该文档的向量。`,
      "确认删除",
      {
        type: "warning",
        confirmButtonText: "删除",
        cancelButtonText: "取消",
      }
    );
  } catch {
    return;
  }
  await api.deleteDocument(docId);
  ElMessage.success("已删除");
  if (selectedDocumentId.value === docId) {
    selectedDocumentId.value = null;
    doc.value = null;
    mdBody.value = "";
    blockRows.value = [];
  }
  await loadLibrariesAndDocs();
}

async function confirmDeleteLibrary(data: TreeNode) {
  const libId = data.libraryId;
  if (!libId) return;
  const lib = libraries.value.find((l) => l.id === libId);
  const name = lib?.name ?? "该文档库";
  try {
    await ElMessageBox.confirm(
      `确定删除文档库「${name}」？其下文档及关系库中的分块将删除，并会同步清理该知识库向量表中对应文档的向量。`,
      "确认删除",
      {
        type: "warning",
        confirmButtonText: "删除",
        cancelButtonText: "取消",
      }
    );
  } catch {
    return;
  }
  await api.deleteDocumentLibrary(libId);
  ElMessage.success("已删除");
  if (selectedLibraryId.value === libId) {
    selectedLibraryId.value = null;
    selectedDocumentId.value = null;
    doc.value = null;
  }
  await loadLibrariesAndDocs();
}

function onTreeNodeClick(data: TreeNode) {
  if (data.documentId) {
    selectedLibraryId.value = data.libraryId ?? null;
    selectedDocumentId.value = data.documentId;
    loadDocument(data.documentId);
  } else if (data.libraryId) {
    selectedLibraryId.value = data.libraryId;
    selectedDocumentId.value = null;
    doc.value = null;
    mdBody.value = "";
    blockRows.value = [];
  }
}

async function saveDraft() {
  if (!doc.value) return;
  const base =
    doc.value.draft_content && typeof doc.value.draft_content === "object" ? { ...(doc.value.draft_content as object) } : {};
  const draft = { ...base, blocks: mdToBlocks(mdBody.value, blockRows.value) };
  saving.value = true;
  try {
    doc.value = await api.patchDocumentDraft(doc.value.id, draft);
    const raw =
      doc.value.draft_content && typeof doc.value.draft_content === "object"
        ? (doc.value.draft_content as { blocks?: unknown }).blocks
        : null;
    blockRows.value = Array.isArray(raw)
      ? (JSON.parse(JSON.stringify(raw)) as BlockRow[]).map((b) => ({
          ...b,
          text: typeof b.text === "string" ? b.text : "",
        }))
      : [];
    mdBody.value = blocksToMd(blockRows.value);
    ElMessage.success("已保存");
  } finally {
    saving.value = false;
  }
}

async function syncVector() {
  if (!doc.value) return;
  syncing.value = true;
  try {
    const r = await api.syncDocumentVector(doc.value.id);
    ElMessage.success(`已同步 ${r.chunk_count} 条向量`);
    await loadDocument(doc.value.id);
    await loadLibrariesAndDocs();
  } finally {
    syncing.value = false;
  }
}

function openCreateLib() {
  createLibName.value = "";
  createLibKbId.value = tenantKbs.value[0]?.id ?? "";
  createLibDesc.value = "";
  createLibVisible.value = true;
}

function resetCreateLib() {
  createLibName.value = "";
  createLibKbId.value = "";
  createLibDesc.value = "";
}

async function submitCreateLib() {
  if (!canSubmitCreateLib.value) return;
  createLibLoading.value = true;
  try {
    await api.createDocumentLibrary({
      name: createLibName.value.trim(),
      kb_id: createLibKbId.value,
      description: createLibDesc.value.trim() || null,
    });
    ElMessage.success("已创建文档库");
    createLibVisible.value = false;
    await loadLibrariesAndDocs();
  } finally {
    createLibLoading.value = false;
  }
}

function openUpload() {
  uploadLibraryId.value = selectedLibraryId.value || libraries.value[0]?.id || "";
  uploadTitle.value = "";
  uploadSource.value = "file";
  pickedUploadFile.value = null;
  pasteContent.value = "";
  uploadFeedback.value = "";
  uploadVisible.value = true;
}

function resetUpload() {
  pickedUploadFile.value = null;
  pasteContent.value = "";
  uploadTitle.value = "";
  uploadFeedback.value = "";
}

async function onDownloadExcelTemplate() {
  try {
    await api.downloadExcelTemplate();
    ElMessage.success("模版已开始下载");
  } catch {
    /* http 拦截器已提示 */
  }
}

function clearPickedFile() {
  pickedUploadFile.value = null;
}

function onUploadPick(uploadFileObj: UploadFile) {
  pickedUploadFile.value = uploadFileObj.raw ?? null;
}

async function submitUpload() {
  if (!canSubmitUpload.value) return;
  const lib = libraries.value.find((l) => l.id === uploadLibraryId.value);
  if (!lib) return;
  uploading.value = true;
  try {
    if (uploadSource.value === "excel") {
      const fd = new FormData();
      fd.append("tenant_id", await api.resolveDefaultTenantId());
      fd.append("kb_id", lib.kb_id);
      fd.append("library_id", uploadLibraryId.value);
      fd.append("file", pickedUploadFile.value!);
      const r = await api.importExcelIngestion(fd);
      uploadFeedback.value = `已提交 ${r.items.length} 条解析任务；跳过空行 ${r.skipped_empty_rows}。首条 task_id: ${r.items[0]?.task_id ?? "—"}`;
      ElMessage.success(`已批量提交 ${r.items.length} 条`);
      selectedLibraryId.value = uploadLibraryId.value;
      await loadLibrariesAndDocs();
      return;
    }
    const fd = new FormData();
    fd.append("tenant_id", await api.resolveDefaultTenantId());
    fd.append("kb_id", lib.kb_id);
    fd.append("library_id", uploadLibraryId.value);
    fd.append("title", uploadTitle.value.trim());
    if (uploadSource.value === "file") {
      fd.append("file", pickedUploadFile.value!);
    } else {
      fd.append("pasted_content", pasteContent.value);
    }
    const r = await api.uploadIngestion(fd);
    uploadFeedback.value = `task_id: ${r.task_id}；document_id: ${r.document_id}`;
    ElMessage.success("已提交解析任务");
    selectedLibraryId.value = uploadLibraryId.value;
    await loadLibrariesAndDocs();
  } finally {
    uploading.value = false;
  }
}

onMounted(async () => {
  bootstrapError.value = null;
  try {
    await api.resolveDefaultTenantId();
    bootOk.value = true;
    await loadTenantKbs();
    await loadLibrariesAndDocs();
  } catch (e) {
    bootOk.value = false;
    bootstrapError.value = e instanceof Error ? e.message : String(e);
  }
});
</script>

<style scoped>
.library-page {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 96px);
  min-height: 0;
}
.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}
.split {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: row;
  align-items: stretch;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  overflow: hidden;
  background: var(--el-bg-color);
}
.split :deep(.el-aside) {
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.split :deep(.el-main) {
  flex: 1;
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.tree-aside {
  border-right: 1px solid var(--el-border-color-lighter);
  padding: 12px;
  overflow: auto;
  background: var(--el-fill-color-blank);
}
.editor-main {
  padding: 16px 20px;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
}
.editor-main > * {
  min-height: 0;
}
.editor-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 8px;
  flex-shrink: 0;
}
.editor-body {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  overflow: hidden;
}
.md-editor-wrap {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  overflow: hidden;
}
.md-editor-fill {
  flex: 1;
  min-height: 0;
  height: 100% !important;
}
.md-editor-wrap :deep(.md-editor) {
  flex: 1;
  min-height: 0 !important;
  height: 100% !important;
  border-radius: 8px;
  display: flex;
  flex-direction: column;
}
.md-editor-wrap :deep(.md-editor-content) {
  flex: 1;
  min-height: 0;
}
.editor-title {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.filename {
  font-weight: 600;
  font-size: 15px;
}
.sync-hint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.editor-tip {
  font-size: 13px;
  color: var(--el-text-color-secondary);
  margin: 0;
  flex-shrink: 0;
}
.hint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  margin-top: 8px;
}
.excel-hint {
  display: block;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  margin-top: 6px;
  line-height: 1.45;
}
.tree-node-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  padding-right: 4px;
  box-sizing: border-box;
}
.tree-node-label {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 4px;
}
.tree-node-title {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.tree-vector-ok {
  flex-shrink: 0;
  color: var(--el-color-success);
  font-size: 14px;
}
.tree-node-actions {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.15s ease;
}
.tree-node-row:hover .tree-node-actions,
.tree-node-actions:focus-within {
  opacity: 1;
  pointer-events: auto;
}
.tree-del-btn {
  padding: 2px;
  margin: 0;
  height: 22px;
  width: 22px;
}
.tree-del-btn :deep(.el-icon) {
  font-size: 15px;
}
.tree-aside :deep(.el-tree-node__content) {
  height: auto;
  min-height: 28px;
}
</style>

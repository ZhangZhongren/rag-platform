<template>
  <div class="knowledge-chat">
    <aside class="chat-sidebar">
      <el-button type="primary" class="new-btn" :icon="Plus" @click="onNewChat">新建对话</el-button>
      <el-scrollbar class="hist-scroll">
        <div
          v-for="c in conversations"
          :key="c.id"
          class="hist-item"
          :class="{ active: c.id === currentId }"
          @click="selectConversation(c.id)"
        >
          <span class="hist-title">{{ c.title }}</span>
          <el-tooltip content="删除" placement="top">
            <span class="hist-del" @click.stop="onDeleteConversation(c.id)">
              <el-icon><Delete /></el-icon>
            </span>
          </el-tooltip>
        </div>
        <el-empty v-if="!conversations.length && !convLoading" description="暂无历史" :image-size="64" />
      </el-scrollbar>
      <div class="sidebar-settings">
        <el-button class="settings-btn" @click="openSettingsDialog">
          <el-icon class="settings-icon"><Setting /></el-icon>
          <span>设置</span>
        </el-button>
        <p v-if="settingsSummary" class="settings-summary">{{ settingsSummary }}</p>
      </div>
    </aside>
    <section class="chat-main">
      <div ref="scrollRef" class="messages">
        <template v-if="!currentId">
          <div class="empty-chat">
            <p v-if="!defaultKbIds.length">请先在「知识库」中创建知识库，并在左下角「设置」中配置后再开始对话。</p>
            <p v-else-if="chatBootstrapping">正在加载…</p>
            <p v-else-if="!readyToChat">请先在「模型配置」中添加模型预设，并在左下角「设置」中确认知识库顺序。</p>
            <p v-else>在下方输入问题开始对话；首次发送时将自动创建会话。</p>
          </div>
        </template>
        <template v-else>
          <div
            v-for="m in messages"
            :key="m.id"
            class="msg-row"
            :class="m.role === 'user' ? 'msg-row--user' : 'msg-row--assistant'"
          >
            <div class="msg-bubble">
              <div class="msg-body" :class="{ 'msg-body--pending': m.role === 'assistant' && m.streaming }">
                {{ m.content }}
              </div>
              <div v-if="m.role === 'assistant' && !m.streaming" class="msg-actions">
                <el-tooltip content="复制" placement="top">
                  <el-button :icon="DocumentCopy" circle size="small" @click="copyText(m.content)" />
                </el-tooltip>
                <el-tooltip content="点赞" placement="top">
                  <el-button
                    :type="m.liked === true ? 'primary' : 'default'"
                    :icon="CircleCheck"
                    circle
                    size="small"
                    @click="toggleLike(m)"
                  />
                </el-tooltip>
                <el-tooltip content="反馈不准确" placement="top">
                  <el-button :icon="WarningFilled" circle size="small" @click="openFeedback(m)" />
                </el-tooltip>
              </div>
            </div>
          </div>
        </template>
      </div>
      <div class="composer">
        <div class="composer-inner">
          <div v-if="imageSlots.length" class="image-strip">
            <div v-for="s in imageSlots" :key="s.id" class="image-chip">
              <div class="image-chip-thumb-wrap">
                <img v-if="!s.error" :src="s.previewUrl" alt="" class="image-chip-thumb" />
                <div v-else class="image-chip-err">失败</div>
                <el-icon v-if="s.loading" class="image-chip-loading is-loading"><Loading /></el-icon>
              </div>
              <span class="image-chip-caption" :title="s.error ? '识别失败' : s.text || ''">{{
                s.loading ? "识别中…" : s.error ? "识别失败" : truncateCaption(s.text)
              }}</span>
              <el-button
                type="danger"
                link
                size="small"
                class="image-chip-remove"
                aria-label="移除"
                @click="removeImageSlot(s.id)"
              >
                <el-icon><Close /></el-icon>
              </el-button>
            </div>
          </div>
          <div class="composer-row">
            <input
              ref="imageFileInputRef"
              type="file"
              accept="image/*"
              multiple
              class="composer-file-input"
              @change="onImageFileChange"
            />
            <el-tooltip content="上传图片（识别文字，不保存图片）" placement="top">
              <el-button :disabled="composerDisabled" :icon="Picture" circle @click="triggerImagePick" />
            </el-tooltip>
            <el-input
              ref="composerInputRef"
              v-model="input"
              type="textarea"
              :rows="3"
              class="composer-textarea"
              placeholder="输入问题；可先传图片识别文字，再补充说明。Enter 发送，Shift+Enter 换行；可 Ctrl+V 粘贴截图识别"
              :disabled="composerDisabled"
              @keydown="onKeydown"
              @paste="onComposerPaste"
            />
            <el-button type="primary" :loading="sending" :disabled="!canSend" @click="send"> 发送 </el-button>
          </div>
        </div>
      </div>
    </section>

    <el-dialog v-model="settingsVisible" title="对话设置" width="580px" destroy-on-close @closed="onSettingsClosed">
      <div class="dlg-section">
        <div class="dlg-label">知识库顺序（自上而下优先检索）</div>
        <div v-for="(kid, idx) in draftKbIds" :key="`${kid}-${idx}`" class="kb-order-row">
          <span class="kb-order-name">{{ kbName(kid) }}</span>
          <span class="kb-order-actions">
            <el-button :disabled="idx === 0" link type="primary" @click="moveKb(idx, -1)">上移</el-button>
            <el-button :disabled="idx === draftKbIds.length - 1" link type="primary" @click="moveKb(idx, 1)">下移</el-button>
            <el-button link type="danger" @click="removeKb(idx)">移除</el-button>
          </span>
        </div>
        <el-select
          v-model="kbToAdd"
          filterable
          clearable
          placeholder="添加知识库"
          class="kb-add-select"
          @change="onAddKb"
        >
          <el-option
            v-for="k in kbsAvailableToAdd"
            :key="k.id"
            :label="k.name"
            :value="k.id"
          />
        </el-select>
      </div>
      <div class="dlg-section">
        <div class="dlg-label">模型预设</div>
        <el-alert
          v-if="!modelPresets.length"
          type="warning"
          :closable="false"
          show-icon
          class="dlg-alert"
          title="请先在侧栏「模型配置」中添加至少一个模型预设，再在此选择。"
        />
        <template v-else>
          <el-select v-model="draftPresetId" filterable placeholder="选择模型预设" style="width: 100%" size="small">
            <el-option
              v-for="p in modelPresets"
              :key="p.id"
              :label="`${p.name}（${p.model}）`"
              :value="p.id"
            />
          </el-select>
          <p class="dlg-link">
            <router-link to="/model-config">管理模型配置</router-link>
            <span class="dlg-link-tip"> · 列表第一项为默认；也可在模型配置页指定「默认」。</span>
          </p>
        </template>
      </div>
      <div class="dlg-section">
        <div class="dlg-label">无知识命中时</div>
        <div class="dlg-switch-row">
          <el-switch v-model="draftAllowLlmWithoutKb" />
          <span class="dlg-switch-text">知识库完全未检索到相关片段时，仍使用大模型基于通用知识回答</span>
        </div>
        <p class="dlg-switch-hint">
          关闭时仅返回简短说明；开启后由模型作答，请在答案中自行辨别是否来自企业知识库。
        </p>
      </div>
      <template #footer>
        <el-button @click="settingsVisible = false">取消</el-button>
        <el-button type="primary" :loading="settingsSaving" @click="saveSettings">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="feedbackVisible" title="反馈不准确" width="520px" @closed="feedbackComment = ''">
      <p class="fb-hint">将记录您的问题、当前回答及检索片段，便于管理员改进知识库。</p>
      <el-input v-model="feedbackComment" type="textarea" :rows="3" placeholder="补充说明（可选）" />
      <template #footer>
        <el-button @click="feedbackVisible = false">取消</el-button>
        <el-button type="primary" :loading="feedbackLoading" @click="submitFeedback">提交</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { ElInput, ElMessage, ElMessageBox } from "element-plus";
import {
  Plus,
  DocumentCopy,
  CircleCheck,
  WarningFilled,
  Setting,
  Delete,
  Picture,
  Loading,
  Close,
} from "@element-plus/icons-vue";
import * as api from "@/api";
import type { ChatConversation, ChatMessage, LlmConfigResponse, LlmProvider, ModelPreset } from "@/api";

/** 流式生成中的助手消息会带 streaming；本地占位带 local */
type UiMessage = ChatMessage & { streaming?: boolean; local?: boolean };

type DraftLlm = {
  provider: LlmProvider;
  base_url: string | null;
  model: string;
  max_tokens: number;
  temperature: number;
  top_p: number | null;
};

function defaultDraftLlm(): DraftLlm {
  return {
    provider: "openai_compatible",
    base_url: null,
    model: "gpt-4o-mini",
    max_tokens: 4096,
    temperature: 0.3,
    top_p: null,
  };
}

function fromResponse(cfg: LlmConfigResponse): DraftLlm {
  return {
    provider: cfg.provider,
    base_url: cfg.base_url,
    model: cfg.model,
    max_tokens: cfg.max_tokens,
    temperature: cfg.temperature,
    top_p: cfg.top_p,
  };
}

function draftFromPreset(p: ModelPreset): DraftLlm {
  return {
    provider: p.provider,
    base_url: p.base_url,
    model: p.model,
    max_tokens: p.max_tokens,
    temperature: p.temperature,
    top_p: p.top_p,
  };
}

const scrollRef = ref<HTMLElement | null>(null);
const conversations = ref<ChatConversation[]>([]);
const currentId = ref<string | null>(null);
const messages = ref<UiMessage[]>([]);
const input = ref("");
const sending = ref(false);

/** 知识查询图片：仅本地预览 URL + Docling 识别结果，发送后清空 */
type ImageSlot = {
  id: string;
  previewUrl: string;
  text: string;
  loading: boolean;
  error?: boolean;
};
const imageSlots = ref<ImageSlot[]>([]);
const imageFileInputRef = ref<HTMLInputElement | null>(null);
const composerInputRef = ref<InstanceType<typeof ElInput> | null>(null);
const convLoading = ref(false);

const kbs = ref<api.KnowledgeBase[]>([]);

/** 用于「新建对话」的默认配置（保存设置或选择会话时更新） */
const defaultKbIds = ref<string[]>([]);
const defaultLlm = ref<DraftLlm>(defaultDraftLlm());
/** 当前用于摘要展示的默认模型预设 id（来自全局配置或当前对话） */
const defaultPresetId = ref<string | null>(null);
/** 新建对话时是否继承「无知识仍问大模型」 */
const defaultAllowLlmWithoutKb = ref(false);
const ragProfile = ref<api.ChatRagProfile | null>(null);

const settingsVisible = ref(false);
const settingsSaving = ref(false);
const draftKbIds = ref<string[]>([]);
const draftPresetId = ref("");
const draftAllowLlmWithoutKb = ref(false);

const kbToAdd = ref<string | null>(null);

const feedbackVisible = ref(false);
const feedbackLoading = ref(false);
const feedbackComment = ref("");
const feedbackAssistant = ref<UiMessage | null>(null);

/** 首次进入页面、加载知识库与对话列表时为 true */
const chatBootstrapping = ref(true);

const readyToChat = computed(() => {
  if (!defaultKbIds.value.length) return false;
  const pid = ragProfile.value?.default_model_preset_id || ragProfile.value?.model_presets[0]?.id;
  return !!pid;
});

/** 无会话时需配置就绪才可输入；已有会话时始终可输入（发送仍走后端校验） */
const composerDisabled = computed(() => sending.value || (!currentId.value && !readyToChat.value));

function buildOutgoingText(): string {
  const ok = imageSlots.value.filter((s) => s.text.trim() && !s.loading && !s.error);
  const imgParts = ok.map((s, idx) => `【图片${idx + 1}识别】\n${s.text.trim()}`);
  const userText = input.value.trim();
  const blocks: string[] = [];
  if (imgParts.length) blocks.push(imgParts.join("\n\n"));
  if (userText) blocks.push(userText);
  return blocks.join("\n\n");
}

const canSend = computed(() => {
  if (sending.value) return false;
  if (!currentId.value && !readyToChat.value) return false;
  if (imageSlots.value.some((s) => s.loading)) return false;
  return buildOutgoingText().trim().length > 0;
});

function truncateCaption(text: string, max = 36) {
  const t = (text || "").replace(/\s+/g, " ").trim();
  if (t.length <= max) return t || "…";
  return t.slice(0, max) + "…";
}

function revokeAndClearImageSlots() {
  for (const s of imageSlots.value) {
    try {
      URL.revokeObjectURL(s.previewUrl);
    } catch {
      /* ignore */
    }
  }
  imageSlots.value = [];
}

function removeImageSlot(id: string) {
  const s = imageSlots.value.find((x) => x.id === id);
  if (s) {
    try {
      URL.revokeObjectURL(s.previewUrl);
    } catch {
      /* ignore */
    }
  }
  imageSlots.value = imageSlots.value.filter((x) => x.id !== id);
}

function triggerImagePick() {
  imageFileInputRef.value?.click();
}

function isProcessableImageFile(file: File): boolean {
  if (file.type.startsWith("image/")) return true;
  if (!file.type || file.type === "application/octet-stream") return file.size > 0;
  return false;
}

/** 与选择文件上传共用：逐个请求识别并写入 imageSlots */
async function processImageFiles(files: readonly File[]) {
  for (const file of files) {
    if (!isProcessableImageFile(file)) continue;
    const id = `img-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
    const previewUrl = URL.createObjectURL(file);
    imageSlots.value.push({ id, previewUrl, text: "", loading: true });
    try {
      const r = await api.extractChatImage(file);
      const i = imageSlots.value.findIndex((x) => x.id === id);
      if (i >= 0) {
        imageSlots.value[i] = { ...imageSlots.value[i], text: r.text, loading: false };
      }
    } catch {
      const i = imageSlots.value.findIndex((x) => x.id === id);
      if (i >= 0) {
        imageSlots.value[i] = { ...imageSlots.value[i], loading: false, error: true, text: "" };
      }
    }
  }
}

async function onImageFileChange(ev: Event) {
  const el = ev.target as HTMLInputElement;
  const files = el.files;
  if (!files?.length) return;
  await processImageFiles(Array.from(files));
  el.value = "";
}

/** 剪贴板含图片时拦截默认行为并走识别；纯文本粘贴不受影响 */
function onComposerPaste(ev: ClipboardEvent) {
  const items = ev.clipboardData?.items;
  if (!items?.length) return;
  const imageFiles: File[] = [];
  for (let i = 0; i < items.length; i++) {
    const it = items[i];
    if (it.kind === "file" && it.type.startsWith("image/")) {
      const f = it.getAsFile();
      if (f) imageFiles.push(f);
    }
  }
  if (!imageFiles.length) return;
  ev.preventDefault();
  const plain = ev.clipboardData?.getData("text/plain") ?? "";
  if (plain) {
    const ta =
      ev.target instanceof HTMLTextAreaElement ? ev.target : composerInputRef.value?.textarea ?? null;
    if (ta) {
      const start = ta.selectionStart ?? 0;
      const end = ta.selectionEnd ?? 0;
      const v = input.value;
      input.value = v.slice(0, start) + plain + v.slice(end);
      void nextTick(() => {
        ta.selectionStart = ta.selectionEnd = start + plain.length;
      });
    } else {
      input.value += plain;
    }
  }
  void processImageFiles(imageFiles);
}

const kbsAvailableToAdd = computed(() => kbs.value.filter((k) => !draftKbIds.value.includes(k.id)));

const modelPresets = computed(() => ragProfile.value?.model_presets ?? []);

const settingsSummary = computed(() => {
  const ids = defaultKbIds.value;
  if (!ids.length) return "";
  const names = ids.map((id) => kbName(id)).join(" → ");
  const pr = ragProfile.value?.model_presets.find((p) => p.id === defaultPresetId.value);
  const modelLabel = pr ? `${pr.name}（${pr.model}）` : defaultLlm.value.model;
  return `${names} · ${modelLabel}`;
});

function kbName(id: string) {
  return kbs.value.find((k) => k.id === id)?.name ?? id.slice(0, 8);
}

async function loadKbs() {
  try {
    kbs.value = await api.listKnowledgeBases();
  } catch {
    /* http 已提示 */
  }
}

async function loadRagProfile() {
  try {
    ragProfile.value = await api.getChatRagProfile();
    const p = ragProfile.value;
    if (p.default_kb_ids?.length) {
      defaultKbIds.value = [...p.default_kb_ids];
    } else if (kbs.value.length && !defaultKbIds.value.length) {
      defaultKbIds.value = [kbs.value[0].id];
    }
    const pid = p.default_model_preset_id || p.model_presets[0]?.id;
    const pr = pid ? p.model_presets.find((x) => x.id === pid) || p.model_presets[0] : null;
    if (pr) {
      defaultLlm.value = draftFromPreset(pr);
      defaultPresetId.value = pr.id;
    }
  } catch {
    /* */
  }
}

async function loadConversations() {
  convLoading.value = true;
  try {
    conversations.value = await api.listChatConversations();
  } finally {
    convLoading.value = false;
  }
}

function syncDefaultsFromConversation(c: ChatConversation) {
  defaultKbIds.value = [...c.kb_ids];
  defaultAllowLlmWithoutKb.value = c.allow_llm_without_kb ?? false;
  if (c.model_preset_id && ragProfile.value) {
    const pr = ragProfile.value.model_presets.find((x) => x.id === c.model_preset_id);
    if (pr) {
      defaultLlm.value = draftFromPreset(pr);
      defaultPresetId.value = pr.id;
      return;
    }
  }
  defaultLlm.value = fromResponse(c.llm_config);
  defaultPresetId.value = c.model_preset_id;
}

async function openSettingsDialog() {
  await loadRagProfile();
  const c = currentId.value ? conversations.value.find((x) => x.id === currentId.value) : null;
  if (c) {
    draftKbIds.value = [...c.kb_ids];
    draftPresetId.value =
      c.model_preset_id ||
      ragProfile.value?.default_model_preset_id ||
      modelPresets.value[0]?.id ||
      "";
    draftAllowLlmWithoutKb.value = c.allow_llm_without_kb ?? false;
  } else {
    draftKbIds.value = [...defaultKbIds.value];
    draftPresetId.value =
      ragProfile.value?.default_model_preset_id || modelPresets.value[0]?.id || "";
    draftAllowLlmWithoutKb.value = defaultAllowLlmWithoutKb.value;
  }
  kbToAdd.value = null;
  settingsVisible.value = true;
}

function onSettingsClosed() {
  /* noop */
}

function moveKb(idx: number, delta: number) {
  const j = idx + delta;
  const arr = [...draftKbIds.value];
  if (j < 0 || j >= arr.length) return;
  [arr[idx], arr[j]] = [arr[j], arr[idx]];
  draftKbIds.value = arr;
}

function removeKb(idx: number) {
  draftKbIds.value = draftKbIds.value.filter((_, i) => i !== idx);
}

function onAddKb(id: string | null) {
  if (!id) return;
  if (!draftKbIds.value.includes(id)) draftKbIds.value = [...draftKbIds.value, id];
  kbToAdd.value = null;
}

async function saveSettings() {
  if (!draftKbIds.value.length) {
    ElMessage.warning("请至少保留一个知识库");
    return;
  }
  if (modelPresets.value.length && !draftPresetId.value) {
    ElMessage.warning("请选择模型预设");
    return;
  }
  if (!modelPresets.value.length) {
    ElMessage.warning("请先在「模型配置」中添加模型预设");
    return;
  }

  settingsSaving.value = true;
  try {
    if (currentId.value) {
      const updated = await api.patchChatConversation(currentId.value, {
        kb_ids: draftKbIds.value,
        model_preset_id: draftPresetId.value,
        allow_llm_without_kb: draftAllowLlmWithoutKb.value,
      });
      const i = conversations.value.findIndex((x) => x.id === updated.id);
      if (i >= 0) conversations.value[i] = updated;
      syncDefaultsFromConversation(updated);
    } else {
      defaultKbIds.value = [...draftKbIds.value];
      defaultAllowLlmWithoutKb.value = draftAllowLlmWithoutKb.value;
      const pr = modelPresets.value.find((p) => p.id === draftPresetId.value);
      if (pr) {
        defaultLlm.value = draftFromPreset(pr);
        defaultPresetId.value = pr.id;
      }
    }
    ElMessage.success("已保存");
    settingsVisible.value = false;
  } finally {
    settingsSaving.value = false;
  }
}

/** 用当前默认配置创建一条服务端会话（新建对话按钮与首次发送共用） */
async function createConversationFromDefaults(): Promise<ChatConversation | null> {
  await loadRagProfile();
  if (!defaultKbIds.value.length) {
    ElMessage.warning("请先在「知识库」中配置默认知识库顺序，或在对话设置中选择知识库");
    return null;
  }
  const pid = ragProfile.value?.default_model_preset_id || ragProfile.value?.model_presets[0]?.id;
  if (!pid) {
    ElMessage.warning("请先在「模型配置」中添加模型预设");
    return null;
  }
  try {
    return await api.createChatConversation({
      kb_ids: defaultKbIds.value,
      model_preset_id: pid,
      allow_llm_without_kb: defaultAllowLlmWithoutKb.value,
    });
  } catch {
    ElMessage.error("创建对话失败");
    return null;
  }
}

async function onNewChat() {
  const c = await createConversationFromDefaults();
  if (!c) return false;
  conversations.value = [c, ...conversations.value];
  currentId.value = c.id;
  messages.value = [];
  input.value = "";
  revokeAndClearImageSlots();
  syncDefaultsFromConversation(c);
  return true;
}

async function onDeleteConversation(id: string) {
  try {
    await ElMessageBox.confirm("确定删除该对话？删除后无法恢复。", "删除对话", {
      type: "warning",
      confirmButtonText: "删除",
      cancelButtonText: "取消",
    });
  } catch {
    return;
  }
  try {
    await api.deleteChatConversation(id);
  } catch {
    return;
  }
  const wasCurrent = currentId.value === id;
  conversations.value = conversations.value.filter((c) => c.id !== id);
  if (!wasCurrent) {
    ElMessage.success("已删除");
    return;
  }
  currentId.value = null;
  messages.value = [];
  input.value = "";
  revokeAndClearImageSlots();
  if (conversations.value.length) {
    await selectConversation(conversations.value[0].id);
  }
  ElMessage.success("已删除");
}

async function selectConversation(id: string) {
  revokeAndClearImageSlots();
  input.value = "";
  currentId.value = id;
  await loadRagProfile();
  const c = conversations.value.find((x) => x.id === id);
  if (c) syncDefaultsFromConversation(c);
  messages.value = await api.listChatMessages(id);
  await nextTick();
  scrollBottom();
}

function onKeydown(e: Event | KeyboardEvent) {
  if (!(e instanceof KeyboardEvent)) return;
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    send();
  }
}

async function send() {
  if (!canSend.value || sending.value) return;
  const text = buildOutgoingText().trim();
  if (!text) return;
  sending.value = true;
  let convId = currentId.value;
  try {
    if (!convId) {
      const c = await createConversationFromDefaults();
      if (!c) {
        sending.value = false;
        return;
      }
      convId = c.id;
      conversations.value = [c, ...conversations.value];
      currentId.value = c.id;
      messages.value = [];
      syncDefaultsFromConversation(c);
    }
    input.value = "";
    revokeAndClearImageSlots();

    const tempUser: UiMessage = {
      id: `local-user-${Date.now()}`,
      role: "user",
      content: text,
      liked: null,
      created_at: new Date().toISOString(),
      local: true,
    };
    const tempAsst: UiMessage = {
      id: `local-asst-${Date.now()}`,
      role: "assistant",
      content: "思考中…",
      liked: null,
      created_at: new Date().toISOString(),
      streaming: true,
      local: true,
    };
    messages.value.push(tempUser, tempAsst);
    await nextTick();
    scrollBottom();

    await api.sendChatMessageStream(convId, text, {
      onUser: (um) => {
        const i = messages.value.findIndex((m) => m.id === tempUser.id);
        if (i >= 0) {
          messages.value[i] = um;
        }
      },
      onChunk: (delta) => {
        const i = messages.value.findIndex((m) => m.id === tempAsst.id);
        if (i < 0) return;
        const cur = messages.value[i];
        const base = cur.content === "思考中…" ? "" : cur.content;
        messages.value[i] = { ...cur, content: base + delta, streaming: true };
        void nextTick(() => scrollBottom());
      },
      onDone: (am) => {
        const i = messages.value.findIndex((m) => m.id === tempAsst.id);
        if (i >= 0) messages.value[i] = am;
        else messages.value.push(am);
      },
    });
    await loadConversations();
    await nextTick();
    scrollBottom();
  } catch (e) {
    messages.value = messages.value.filter((m) => !m.local);
    const msg = e instanceof Error ? e.message : "发送失败";
    if (msg !== "未登录或令牌无效") {
      ElMessage.error(msg);
    }
  } finally {
    sending.value = false;
  }
}

function scrollBottom() {
  const el = scrollRef.value;
  if (el) el.scrollTop = el.scrollHeight;
}

async function copyText(t: string) {
  try {
    await navigator.clipboard.writeText(t);
    ElMessage.success("已复制");
  } catch {
    ElMessage.error("复制失败");
  }
}

async function toggleLike(m: ChatMessage) {
  const next = m.liked === true ? null : true;
  const updated = await api.likeChatMessage(m.id, next);
  const i = messages.value.findIndex((x) => x.id === m.id);
  if (i >= 0) messages.value[i] = updated;
}

function openFeedback(m: ChatMessage) {
  feedbackAssistant.value = m;
  feedbackVisible.value = true;
}

async function submitFeedback() {
  if (!feedbackAssistant.value || !currentId.value) return;
  const idx = messages.value.findIndex((x) => x.id === feedbackAssistant.value!.id);
  if (idx <= 0) {
    ElMessage.warning("找不到对应的问题消息");
    return;
  }
  const prev = messages.value[idx - 1];
  if (prev.role !== "user") {
    ElMessage.warning("消息顺序异常");
    return;
  }
  feedbackLoading.value = true;
  try {
    await api.submitChatFeedback({
      user_message_id: prev.id,
      assistant_message_id: feedbackAssistant.value.id,
      comment: feedbackComment.value.trim() || null,
    });
    ElMessage.success("感谢反馈");
    feedbackVisible.value = false;
  } finally {
    feedbackLoading.value = false;
  }
}

watch(currentId, () => nextTick(() => scrollBottom()));

onMounted(async () => {
  try {
    await loadKbs();
    await loadRagProfile();
    await loadConversations();
  } finally {
    chatBootstrapping.value = false;
  }
});
</script>

<style scoped>
.knowledge-chat {
  display: flex;
  height: 100%;
  min-height: 0;
  background: var(--el-bg-color);
}
.chat-sidebar {
  width: 280px;
  flex-shrink: 0;
  border-right: 1px solid var(--el-border-color-lighter);
  display: flex;
  flex-direction: column;
  background: var(--el-fill-color-blank);
}
.new-btn {
  margin: 12px;
  width: calc(100% - 24px);
}
.hist-scroll {
  flex: 1;
  min-height: 0;
  padding: 0 8px;
}
.hist-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 10px 12px;
  margin-bottom: 4px;
  border-radius: 8px;
  cursor: pointer;
  font-size: 13px;
  color: var(--el-text-color-regular);
}
.hist-item:hover {
  background: var(--el-fill-color-light);
}
.hist-item.active {
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
}
.hist-title {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.hist-del {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  border-radius: 6px;
  color: var(--el-text-color-secondary);
  opacity: 0;
  transition: opacity 0.15s ease, color 0.15s ease, background 0.15s ease;
}
.hist-item:hover .hist-del {
  opacity: 1;
}
.hist-del:hover {
  color: var(--el-color-danger);
  background: var(--el-fill-color);
}
.sidebar-settings {
  padding: 12px;
  border-top: 1px solid var(--el-border-color-lighter);
  flex-shrink: 0;
}
.settings-btn {
  width: 100%;
  justify-content: flex-start;
}
.settings-icon {
  margin-right: 6px;
  font-size: 18px;
}
.settings-summary {
  margin: 8px 0 0;
  font-size: 11px;
  line-height: 1.4;
  color: var(--el-text-color-secondary);
  word-break: break-all;
}
.dlg-section {
  margin-bottom: 16px;
}
.dlg-label {
  font-size: 13px;
  font-weight: 500;
  margin-bottom: 8px;
  color: var(--el-text-color-primary);
}
.kb-order-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 10px;
  margin-bottom: 6px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  font-size: 13px;
}
.kb-order-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  margin-right: 8px;
}
.kb-order-actions {
  flex-shrink: 0;
  white-space: nowrap;
}
.kb-add-select {
  width: 100%;
  margin-top: 8px;
}
.chat-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.messages {
  flex: 1;
  overflow: auto;
  padding: 20px 24px;
}
.empty-chat {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--el-text-color-secondary);
  font-size: 14px;
}
.msg-row {
  display: flex;
  margin-bottom: 16px;
}
.msg-row--user {
  justify-content: flex-end;
}
.msg-row--assistant {
  justify-content: flex-start;
}
.msg-bubble {
  max-width: min(720px, 92%);
  padding: 12px 14px;
  border-radius: 12px;
  font-size: 14px;
  line-height: 1.6;
}
.msg-row--user .msg-bubble {
  background: var(--el-color-primary-light-9);
  border: 1px solid var(--el-color-primary-light-7);
}
.msg-row--assistant .msg-bubble {
  background: var(--el-fill-color-light);
  border: 1px solid var(--el-border-color-lighter);
}
.msg-body {
  white-space: pre-wrap;
  word-break: break-word;
}
.msg-body--pending {
  color: var(--el-text-color-secondary);
  font-style: italic;
}
.msg-actions {
  display: flex;
  gap: 6px;
  margin-top: 8px;
  opacity: 0.85;
}
.composer {
  flex-shrink: 0;
  padding: 12px 16px 16px;
  border-top: 1px solid var(--el-border-color-lighter);
  background: var(--el-bg-color);
}
.composer-inner {
  display: flex;
  flex-direction: column;
  gap: 10px;
  width: 100%;
}
.image-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: flex-start;
  max-height: 120px;
  overflow-x: auto;
  overflow-y: hidden;
  padding-bottom: 2px;
}
.image-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  max-width: min(320px, 100%);
  padding: 6px 8px;
  border-radius: 10px;
  border: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-light);
  flex-shrink: 0;
}
.image-chip-thumb-wrap {
  position: relative;
  width: 48px;
  height: 48px;
  flex-shrink: 0;
  border-radius: 6px;
  overflow: hidden;
  background: var(--el-fill-color-dark);
}
.image-chip-thumb {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.image-chip-err {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  font-size: 11px;
  color: var(--el-color-danger);
}
.image-chip-loading {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(0, 0, 0, 0.35);
  color: #fff;
  font-size: 20px;
}
.image-chip-caption {
  flex: 1;
  min-width: 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.image-chip-remove {
  flex-shrink: 0;
  padding: 4px !important;
  min-height: auto !important;
}
.composer-row {
  display: flex;
  gap: 10px;
  align-items: flex-end;
  width: 100%;
}
.composer-textarea {
  flex: 1;
  min-width: 0;
}
.composer-file-input {
  position: absolute;
  width: 0;
  height: 0;
  opacity: 0;
  pointer-events: none;
}
.fb-hint {
  font-size: 13px;
  color: var(--el-text-color-secondary);
  margin: 0 0 12px;
}
.api-key-extra {
  margin-top: 6px;
}
.dlg-alert {
  margin-bottom: 12px;
}
.dlg-link {
  margin: 10px 0 0;
  font-size: 13px;
}
.dlg-link-tip {
  color: var(--el-text-color-secondary);
}
.dlg-switch-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  font-size: 13px;
  line-height: 1.5;
}
.dlg-switch-text {
  flex: 1;
  color: var(--el-text-color-regular);
}
.dlg-switch-hint {
  margin: 8px 0 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  line-height: 1.45;
}
</style>

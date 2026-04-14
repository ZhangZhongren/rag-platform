  <template>
    <div v-loading="loading" class="pipeline-editor">
      <el-tabs v-model="activeModule" type="border-card" class="pipe-tabs">
        <el-tab-pane
          v-for="mod in CONFIG_MODULES"
          :key="mod"
          :label="PIPELINE_MODULE_SPECS[mod].tabLabel"
          :name="mod"
        >
          <p v-if="PIPELINE_MODULE_SPECS[mod].hint" class="hint">{{ PIPELINE_MODULE_SPECS[mod].hint }}</p>
          <el-form label-width="160px" class="pipe-form">
            <el-form-item v-if="mod === 'indexing'" required>
              <template #label>
                <span class="label-with-help">
                  向量库类型
                  <el-tooltip
                    :content="PIPELINE_MODULE_SPECS[mod].providerDescription"
                    placement="top"
                    :show-after="300"
                  >
                    <span class="tip-mark" tabindex="0" role="button" aria-label="参数说明">?</span>
                  </el-tooltip>
                </span>
              </template>
              <el-select
                :model-value="drafts[mod].provider"
                placeholder="选择向量存储"
                filterable
                style="max-width: 360px"
                @update:model-value="(v: string) => onIndexingProviderChange(v)"
              >
                <el-option label="PostgreSQL (pgvector)" value="pgvector" />
                <el-option label="Milvus" value="milvus" />
              </el-select>
            </el-form-item>
            <el-form-item v-else required>
              <template #label>
                <span class="label-with-help">
                  Provider
                  <el-tooltip
                    :content="PIPELINE_MODULE_SPECS[mod].providerDescription"
                    placement="top"
                    :show-after="300"
                  >
                    <span class="tip-mark" tabindex="0" role="button" aria-label="参数说明">?</span>
                  </el-tooltip>
                </span>
              </template>
              <el-input v-model="drafts[mod].provider" placeholder="如 docling、bge" style="max-width: 360px" />
            </el-form-item>
            <el-form-item>
              <template #label>
                <span class="label-with-help">
                  版本
                  <el-tooltip
                    :content="PIPELINE_MODULE_SPECS[mod].versionDescription"
                    placement="top"
                    :show-after="300"
                  >
                    <span class="tip-mark" tabindex="0" role="button" aria-label="参数说明">?</span>
                  </el-tooltip>
                </span>
              </template>
              <el-input v-model="drafts[mod].version" placeholder="v1" style="max-width: 200px" />
            </el-form-item>
            <el-form-item>
              <template #label>
                <span class="label-with-help">
                  启用模块
                  <el-tooltip
                    :content="PIPELINE_MODULE_SPECS[mod].enabledDescription"
                    placement="top"
                    :show-after="300"
                  >
                    <span class="tip-mark" tabindex="0" role="button" aria-label="参数说明">?</span>
                  </el-tooltip>
                </span>
              </template>
              <el-switch v-model="drafts[mod].enabled" />
            </el-form-item>
            <template v-if="paramSpecsFor(mod).length">
              <el-divider content-position="left">参数</el-divider>
              <el-form-item v-for="p in paramSpecsFor(mod)" :key="p.key">
                <template #label>
                  <span class="label-with-help">
                    {{ p.label }}
                    <el-tooltip :content="p.description" placement="top" :show-after="300">
                      <span class="tip-mark" tabindex="0" role="button" aria-label="参数说明">?</span>
                    </el-tooltip>
                  </span>
                </template>
                <el-switch
                  v-if="p.kind === 'bool'"
                  :model-value="Boolean(drafts[mod].params[p.key])"
                  @update:model-value="(v: boolean) => (drafts[mod].params[p.key] = v)"
                />
                <el-input-number
                  v-else-if="p.kind === 'number'"
                  v-model="drafts[mod].params[p.key] as number"
                  :min="p.min"
                  :max="p.max"
                  :step="p.key === 'score_threshold' ? 0.01 : 1"
                  controls-position="right"
                  style="width: 220px"
                />
                <el-input
                  v-else-if="p.kind === 'string'"
                  v-model="drafts[mod].params[p.key] as string"
                  style="max-width: 480px"
                />
                <el-input
                  v-else-if="p.kind === 'password'"
                  v-model="drafts[mod].params[p.key] as string"
                  type="password"
                  show-password
                  autocomplete="new-password"
                  style="max-width: 360px"
                />
                <el-input
                  v-else
                  v-model="drafts[mod].params[p.key] as string"
                  type="textarea"
                  :rows="p.rows ?? 3"
                  style="max-width: 640px"
                />
              </el-form-item>
            </template>
            <template v-else>
              <el-divider content-position="left">参数</el-divider>
              <p class="muted">当前模块无预置参数字段；通常使用 noop 等占位 provider。</p>
            </template>
          </el-form>
        </el-tab-pane>
      </el-tabs>
      <div v-if="showSaveButton && kbId" class="footer-actions">
        <el-button type="primary" :loading="saving" :disabled="!tenantId" @click="() => saveAllModules()">
          保存配置
        </el-button>
      </div>
    </div>
  </template>

  <script setup lang="ts">
  import { ref, watch } from "vue";
  import { ElMessage } from "element-plus";
  import * as api from "@/api";
  import { CONFIG_MODULES, type ConfigModule } from "@/constants/configModules";
  import {
    PIPELINE_MODULE_SPECS,
    DEFAULT_MERGED_PIPELINE,
    draftFromPipelineModule,
    emptyDraft,
    fillParamDefaults,
    INDEXING_PRESET_MILVUS,
    INDEXING_PRESET_PG,
    indexingParametersForProvider,
    payloadFromDraft,
    normalizeParamValue,
    type ModuleDraft,
    type ParamSpec,
  } from "@/constants/pipelineForms";

  const props = withDefaults(
    defineProps<{
      tenantId: string;
      /** 为空时表示尚未创建知识库，使用内置默认流水线填充表单 */
      kbId: string | null;
      /** 是否显示底部「保存配置」（编辑已有知识库时为 true） */
      showSaveButton?: boolean;
    }>(),
    { showSaveButton: false }
  );

  const activeModule = ref<ConfigModule>("parser");
  const loading = ref(false);
  const saving = ref(false);

  function initDrafts(): Record<ConfigModule, ModuleDraft> {
    const o = {} as Record<ConfigModule, ModuleDraft>;
    for (const m of CONFIG_MODULES) o[m] = emptyDraft();
    return o;
  }

  const drafts = ref(initDrafts());

  function paramSpecsFor(mod: ConfigModule): ParamSpec[] {
    if (mod !== "indexing") return PIPELINE_MODULE_SPECS[mod].parameters;
    return indexingParametersForProvider(String(drafts.value.indexing.provider || "pgvector"));
  }

  function onIndexingProviderChange(v: string) {
    const p = String(v || "pgvector").toLowerCase() === "milvus" ? "milvus" : "pgvector";
    drafts.value.indexing.provider = p;
    const preset = p === "milvus" ? INDEXING_PRESET_MILVUS : INDEXING_PRESET_PG;
    drafts.value.indexing.params = { ...preset };
    fillParamDefaults("indexing", drafts.value.indexing, indexingParametersForProvider(p));
  }

  function hydrateFromPipe(pipe: Record<string, unknown>) {
    for (const mod of CONFIG_MODULES) {
      drafts.value[mod] = draftFromPipelineModule(mod, pipe[mod]);
      const spec =
        mod === "indexing"
          ? indexingParametersForProvider(String(drafts.value.indexing.provider || "pgvector"))
          : undefined;
      fillParamDefaults(mod, drafts.value[mod], spec);
    }
  }

  async function loadPipeline() {
    if (!props.tenantId) return;
    loading.value = true;
    try {
      if (props.kbId) {
        const pipe = (await api.getPipelineConfig(props.tenantId, props.kbId)) as Record<string, unknown>;
        hydrateFromPipe(pipe);
      } else {
        hydrateFromPipe(DEFAULT_MERGED_PIPELINE);
      }
    } finally {
      loading.value = false;
    }
  }

  watch(
    () => [props.tenantId, props.kbId] as const,
    () => {
      loadPipeline();
    },
    { immediate: true }
  );

  function normalizeDraftsForSave() {
    for (const mod of CONFIG_MODULES) {
      const d = drafts.value[mod];
      for (const p of paramSpecsFor(mod)) {
        const v = d.params[p.key];
        d.params[p.key] = normalizeParamValue(p.kind, v);
      }
    }
  }

  /**
   * 将六个模块的配置写入指定知识库。新建知识库时在创建成功后传入 `newKbId`。
   * @returns 是否全部成功
   */
  async function saveAllModules(overrideKbId?: string, opts?: { quiet?: boolean }): Promise<boolean> {
    const kb = overrideKbId ?? props.kbId;
    if (!props.tenantId || !kb) {
      ElMessage.warning("缺少知识库或租户上下文");
      return false;
    }
    normalizeDraftsForSave();
    for (const mod of CONFIG_MODULES) {
      const d = drafts.value[mod];
      if (!d.provider.trim()) {
        ElMessage.warning(`请填写「${PIPELINE_MODULE_SPECS[mod].tabLabel}」模块的 Provider`);
        return false;
      }
    }
    saving.value = true;
    try {
      for (const mod of CONFIG_MODULES) {
        const d = drafts.value[mod];
        await api.upsertConfigInstance({
          tenant_id: props.tenantId,
          kb_id: kb,
          module: mod,
          provider: d.provider.trim(),
          version: d.version.trim() || "v1",
          payload: payloadFromDraft(d),
          is_active: true,
        });
      }
      await api.validatePipeline({ tenant_id: props.tenantId, kb_id: kb });
      if (!opts?.quiet) {
        ElMessage.success("流水线配置已保存");
      }
      await loadPipeline();
      return true;
    } catch {
      return false;
    } finally {
      saving.value = false;
    }
  }

  defineExpose({ saveAllModules, loadPipeline });
  </script>

  <style scoped>
  .pipeline-editor {
    min-height: 120px;
  }
  .pipe-tabs {
    margin-top: 0;
  }
  .pipe-form {
    max-width: 880px;
  }
  .hint {
    color: var(--el-text-color-secondary);
    font-size: 13px;
    margin: 0 0 12px;
  }
  .muted {
    color: var(--el-text-color-secondary);
    font-size: 13px;
    margin: 0;
  }
  .footer-actions {
    margin-top: 16px;
    padding-top: 12px;
    border-top: 1px solid var(--el-border-color-lighter);
  }
  .label-with-help {
    display: inline-flex;
    align-items: center;
    gap: 4px;
  }
  .tip-mark {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 16px;
    height: 16px;
    border-radius: 50%;
    border: 1px solid var(--el-border-color);
    font-size: 11px;
    line-height: 1;
    color: var(--el-text-color-secondary);
    cursor: help;
    user-select: none;
    flex-shrink: 0;
  }
  .tip-mark:hover {
    color: var(--el-color-primary);
    border-color: var(--el-color-primary-light-5);
  }
  </style>

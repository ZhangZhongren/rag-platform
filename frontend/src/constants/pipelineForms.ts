import type { ConfigModule } from "./configModules";

/** 与后端 ModuleConfig.parameters 对应的表单字段类型 */
export type ParamKind = "bool" | "number" | "string" | "textarea" | "password";

/** 索引模块：字段仅在该向量后端展示；缺省表示两端共用（如 metric_type） */
export type VectorBackend = "pgvector" | "milvus";

export interface ParamSpec {
  key: string;
  label: string;
  kind: ParamKind;
  /** hover 问号提示的说明文案 */
  description: string;
  min?: number;
  max?: number;
  /** textarea 行数 */
  rows?: number;
  /** 仅 indexing 模块：限制表单项出现在 pgvector 或 Milvus */
  vectorBackend?: VectorBackend;
}

export interface ModuleFormSpec {
  /** Tab 标题 */
  tabLabel: string;
  /** 简短说明 */
  hint?: string;
  /** Provider 字段的悬浮说明 */
  providerDescription: string;
  /** 版本字段的悬浮说明 */
  versionDescription: string;
  /** 启用模块开关的悬浮说明 */
  enabledDescription: string;
  parameters: ParamSpec[];
}

/** 各流水线模块的表单定义（与默认 Pipeline 结构一致） */
export const PIPELINE_MODULE_SPECS: Record<ConfigModule, ModuleFormSpec> = {
  parser: {
    tabLabel: "解析",
    hint: "文档解析（如 PDF/Office）与版面抽取相关参数。",
    providerDescription: "解析器实现标识，需与后端已注册的解析适配器名称一致（如 docling）。",
    versionDescription: "该模块配置模式的版本号，用于区分不兼容的配置结构。",
    enabledDescription: "关闭后仍保留合并逻辑中的默认解析行为是否生效取决于后端实现；一般保持开启。",
    parameters: [
      {
        key: "extract_tables",
        label: "抽取表格",
        kind: "bool",
        description: "是否从版面中识别并导出表格结构，便于后续检索表格内容。",
      },
      {
        key: "extract_images",
        label: "抽取图片",
        kind: "bool",
        description: "是否保留或导出文档内图片；开启会增加解析耗时与存储。",
      },
      {
        key: "max_num_pages",
        label: "最大页数",
        kind: "number",
        min: 1,
        max: 100000,
        description: "单份文档最多处理的页数，用于防止超大 PDF 占用过多资源。",
      },
      {
        key: "max_file_size",
        label: "最大文件大小（字节）",
        kind: "number",
        min: 1024,
        max: 10737418240,
        description: "上传或解析时允许的文件体积上限（字节），超过则拒绝或截断。",
      },
    ],
  },
  chunking: {
    tabLabel: "分块",
    hint: "文本切分长度与重叠。",
    providerDescription: "分块策略标识，需与后端分块器一致（如按固定长度的 length）。",
    versionDescription: "分块配置模式版本。",
    enabledDescription: "是否对解析后的全文做切分；关闭可能导致后续流程异常，请谨慎。",
    parameters: [
      {
        key: "chunk_size",
        label: "块大小（字符）",
        kind: "number",
        min: 64,
        max: 16000,
        description: "每个文本块的目标长度（字符数）。越大上下文越完整，但向量粒度变粗。",
      },
      {
        key: "chunk_overlap",
        label: "块重叠",
        kind: "number",
        min: 0,
        max: 4000,
        description: "相邻块之间重复的字数，减少边界句被切断导致的召回丢失。",
      },
    ],
  },
  embedding: {
    tabLabel: "嵌入",
    hint: "向量化模型与推理参数。",
    providerDescription: "嵌入模型适配器名（如 bge、openai），须与后端注册一致。",
    versionDescription: "嵌入模块配置版本。",
    enabledDescription: "是否执行向量化；索引流水线通常必须开启。",
    parameters: [
      {
        key: "model_name",
        label: "模型名",
        kind: "string",
        description: "HuggingFace 或内部注册的模型名称，用于加载权重与分词器。",
      },
      {
        key: "model_path",
        label: "模型路径",
        kind: "string",
        description: "本地或容器内权重目录路径；空则可能仅从缓存或远程拉取。",
      },
      {
        key: "device",
        label: "设备",
        kind: "string",
        description: "推理设备：cpu、cuda、cuda:0 或 auto（由框架自动选择）。",
      },
      {
        key: "batch_size",
        label: "批大小",
        kind: "number",
        min: 1,
        max: 512,
        description: "每批送入模型的文本条数；越大吞吐越高，显存占用越大。",
      },
      {
        key: "max_length",
        label: "最大长度",
        kind: "number",
        min: 32,
        max: 8192,
        description: "单条输入的最大 token 长度，超长会被截断。",
      },
      {
        key: "normalize",
        label: "L2 归一化",
        kind: "bool",
        description: "是否对输出向量做 L2 归一化，便于用余弦相似度与阈值比较。",
      },
      {
        key: "query_instruction",
        label: "查询侧指令",
        kind: "textarea",
        rows: 3,
        description: "拼接在查询文本前的提示语，部分双语模型（如 BGE）用其区分查询与段落编码。",
      },
      {
        key: "passage_instruction",
        label: "段落侧指令",
        kind: "textarea",
        rows: 2,
        description: "拼接在段落/文档块前的提示语；不需要可留空。",
      },
    ],
  },
  indexing: {
    tabLabel: "索引",
    hint: "先选择向量库类型，再填写对应连接与索引参数。",
    providerDescription: "向量存储后端标识：pgvector（Postgres）或 milvus；与下方「向量库类型」一致。",
    versionDescription: "索引模块配置版本。",
    enabledDescription: "是否将向量化结果写入向量库；关闭则无法检索。",
    parameters: [
      {
        key: "table_name_template",
        label: "表名模板（pgvector）",
        kind: "string",
        description: "存储向量的表名模板，通常含租户与知识库占位符，避免多库表名冲突。",
        vectorBackend: "pgvector",
      },
      {
        key: "collection_name_template",
        label: "Collection 名模板（Milvus）",
        kind: "string",
        description: "Milvus Collection 名称模板，支持 {tenant_id}、{kb_id}。",
        vectorBackend: "milvus",
      },
      {
        key: "metric_type",
        label: "距离度量",
        kind: "string",
        description: "COSINE / L2 / IP；需与嵌入是否归一化及后端支持一致。",
      },
      {
        key: "multi_vector_enabled",
        label: "多路向量（title/body/summary）",
        kind: "bool",
        description:
          "每个逻辑块用标题线、全文、摘要片段分别嵌入并入库；检索按逻辑块合并最高分。约 3 倍向量行，需重新同步文档。",
      },
      {
        key: "ann_index_enabled",
        label: "启用 ANN 索引（pgvector）",
        kind: "bool",
        description: "是否在 Postgres 上创建 ANN 索引；小数据量时可关闭。",
        vectorBackend: "pgvector",
      },
      {
        key: "index_type",
        label: "向量索引类型（Milvus）",
        kind: "string",
        description: "IVF_FLAT、HNSW 或 AUTOINDEX（需服务端支持）；与建索引/检索参数相关。",
        vectorBackend: "milvus",
      },
      {
        key: "milvus_nlist",
        label: "IVF nlist",
        kind: "number",
        min: 4,
        max: 65536,
        description: "IVF_FLAT 建索引的聚类中心数。",
        vectorBackend: "milvus",
      },
      {
        key: "milvus_nprobe",
        label: "检索 nprobe",
        kind: "number",
        min: 1,
        max: 1024,
        description: "IVF 检索时探测的聚类数，越大召回略好、延迟略高。",
        vectorBackend: "milvus",
      },
      {
        key: "milvus_ef",
        label: "HNSW ef",
        kind: "number",
        min: 8,
        max: 512,
        description: "HNSW 检索时的动态候选规模（index_type 为 HNSW 时生效）。",
        vectorBackend: "milvus",
      },
      {
        key: "pgvector_host",
        label: "Postgres 主机",
        kind: "string",
        description: "独立向量库 Postgres 主机；留空则使用应用默认数据库（与元数据同库）。",
        vectorBackend: "pgvector",
      },
      {
        key: "pgvector_port",
        label: "Postgres 端口",
        kind: "number",
        min: 1,
        max: 65535,
        description: "默认 5432。",
        vectorBackend: "pgvector",
      },
      {
        key: "pgvector_user",
        label: "Postgres 用户",
        kind: "string",
        description: "独立向量库用户名。",
        vectorBackend: "pgvector",
      },
      {
        key: "pgvector_password",
        label: "Postgres 密码",
        kind: "password",
        description: "独立向量库密码。",
        vectorBackend: "pgvector",
      },
      {
        key: "pgvector_database",
        label: "Postgres 库名",
        kind: "string",
        description: "独立向量库数据库名。",
        vectorBackend: "pgvector",
      },
      {
        key: "pgvector_schema",
        label: "向量表 Schema",
        kind: "string",
        description: "存放向量表的 schema；留空则用应用默认（如 rag）。",
        vectorBackend: "pgvector",
      },
      {
        key: "milvus_host",
        label: "Milvus 主机",
        kind: "string",
        description: "Milvus 服务地址，如 127.0.0.1 或 Docker 服务名。",
        vectorBackend: "milvus",
      },
      {
        key: "milvus_port",
        label: "Milvus 端口",
        kind: "number",
        min: 1,
        max: 65535,
        description: "默认 19530。",
        vectorBackend: "milvus",
      },
      {
        key: "milvus_user",
        label: "Milvus 用户名",
        kind: "string",
        description: "启用认证时填写；否则可留空。",
        vectorBackend: "milvus",
      },
      {
        key: "milvus_password",
        label: "Milvus 密码",
        kind: "password",
        description: "启用认证时填写。",
        vectorBackend: "milvus",
      },
      {
        key: "milvus_database",
        label: "Milvus 数据库名",
        kind: "string",
        description: "多 DB 场景下的逻辑库名，默认 default（Milvus 2.5+）。",
        vectorBackend: "milvus",
      },
    ],
  },
  retrieval: {
    tabLabel: "检索",
    hint: "召回阶段默认参数（可与检索 API 覆盖）。",
    providerDescription: "检索策略标识（如纯向量 vector），对应后端检索适配器。",
    versionDescription: "检索模块配置版本。",
    enabledDescription: "是否启用该流水线中的检索步骤；一般保持开启。",
    parameters: [
      {
        key: "top_k",
        label: "Top K",
        kind: "number",
        min: 1,
        max: 200,
        description: "默认从向量库取回的候选条数；检索 API 可覆盖此默认值。",
      },
      {
        key: "score_threshold",
        label: "分数阈值",
        kind: "number",
        min: 0,
        max: 1,
        description: "低于该相似度分数的候选可被过滤；0 表示不过滤（具体语义以后端为准）。",
      },
      {
        key: "query_rewriter",
        label: "查询改写",
        kind: "string",
        description: "noop：不改写；llm_multi：默认补全模型将长问句拆成多条短查询，多角度检索（需 OPENAI_API_KEY 等）。",
      },
      {
        key: "multi_query_per_top_k",
        label: "每子查询召回条数",
        kind: "number",
        min: 1,
        max: 200,
        description: "多子查询时，每条子查询在向量库中取回的候选上限，再合并去重。",
      },
      {
        key: "llm_rewrite_max_queries",
        label: "改写最多子句数",
        kind: "number",
        min: 1,
        max: 8,
        description: "llm_multi 时最多拆成几条检索子句。",
      },
      {
        key: "llm_rewrite_min_chars",
        label: "改写触发最短字符",
        kind: "number",
        min: 10,
        max: 2000,
        description: "问题短于该长度时不调用 LLM 改写，直接检索。",
      },
      {
        key: "context_compressor",
        label: "上下文压缩",
        kind: "string",
        description:
          "noop：不压缩；llm：重排后用默认模型对片段去冗余、提炼关键句。需同时开启下方「重排」模块（可用 noop 占位仅走流水线）。",
      },
      {
        key: "compress_max_chunks",
        label: "压缩参与片段数",
        kind: "number",
        min: 1,
        max: 24,
        description: "llm 压缩时最多送入模型的前 N 条候选。",
      },
    ],
  },
  rerank: {
    tabLabel: "重排",
    hint: "重排序模型；noop 表示不重排。",
    providerDescription: "重排模型适配器（如 noop 表示不重排，或跨编码器等）。",
    versionDescription: "重排模块配置版本。",
    enabledDescription: "是否对召回结果做二次排序；noop 时关闭可减少延迟。",
    parameters: [],
  },
};

export interface ModuleDraft {
  provider: string;
  version: string;
  enabled: boolean;
  /** 扁平参数，与后端 payload 合并进 parameters 的字段一致 */
  params: Record<string, unknown>;
}

export function emptyDraft(): ModuleDraft {
  return {
    provider: "",
    version: "v1",
    enabled: true,
    params: {},
  };
}

/** 从合并后的流水线 JSON 填入草稿 */
export function draftFromPipelineModule(mod: ConfigModule, block: unknown): ModuleDraft {
  const d = emptyDraft();
  if (!block || typeof block !== "object") return d;
  const m = block as Record<string, unknown>;
  d.provider = typeof m.provider === "string" ? m.provider : "";
  d.version = typeof m.version === "string" ? m.version : "v1";
  d.enabled = typeof m.enabled === "boolean" ? m.enabled : true;
  const p = m.parameters;
  if (p && typeof p === "object" && !Array.isArray(p)) {
    d.params = { ...(p as Record<string, unknown>) };
  }
  return d;
}

/** 后端 resolver：payload 顶层 enabled，其余键合并进 parameters */
export function payloadFromDraft(draft: ModuleDraft): Record<string, unknown> {
  const out: Record<string, unknown> = {
    enabled: draft.enabled,
    ...draft.params,
  };
  return out;
}

/** 索引模块：按当前向量后端筛选参数字段 */
export function indexingParametersForProvider(provider: string): ParamSpec[] {
  const prov = String(provider || "pgvector").toLowerCase() === "milvus" ? "milvus" : "pgvector";
  return PIPELINE_MODULE_SPECS.indexing.parameters.filter(
    (x) => !x.vectorBackend || x.vectorBackend === prov
  );
}

/** pgvector 索引参数预设（切换向量库类型时恢复） */
export const INDEXING_PRESET_PG: Record<string, unknown> = {
  table_name_template: "kb_{tenant_id}_{kb_id}_embeddings",
  metric_type: "COSINE",
  multi_vector_enabled: false,
  ann_index_enabled: false,
  pgvector_host: "",
  pgvector_port: 5432,
  pgvector_user: "",
  pgvector_password: "",
  pgvector_database: "",
  pgvector_schema: "",
};

/** Milvus 索引参数预设 */
export const INDEXING_PRESET_MILVUS: Record<string, unknown> = {
  collection_name_template: "kb_{tenant_id}_{kb_id}_vectors",
  metric_type: "COSINE",
  multi_vector_enabled: false,
  index_type: "IVF_FLAT",
  milvus_nlist: 1024,
  milvus_nprobe: 16,
  milvus_ef: 64,
  milvus_host: "",
  milvus_port: 19530,
  milvus_user: "",
  milvus_password: "",
  milvus_database: "default",
};

/** 补全表单未返回的键，避免输入框绑定 undefined */
export function fillParamDefaults(mod: ConfigModule, draft: ModuleDraft, parameters?: ParamSpec[]): void {
  const specs = parameters ?? PIPELINE_MODULE_SPECS[mod].parameters;
  for (const p of specs) {
    if (draft.params[p.key] !== undefined) continue;
    if (p.kind === "bool") draft.params[p.key] = false;
    else if (p.kind === "number") {
      if (p.key === "pgvector_port") draft.params[p.key] = 5432;
      else if (p.key === "milvus_port") draft.params[p.key] = 19530;
      else draft.params[p.key] = 0;
    } else draft.params[p.key] = "";
  }
}

/** 按字段类型把表单值写回 params（用于输入框字符串转数字等） */
export function normalizeParamValue(kind: ParamKind, raw: unknown): unknown {
  if (kind === "bool") return Boolean(raw);
  if (kind === "number") {
    if (raw === "" || raw === null || raw === undefined) return raw;
    const n = typeof raw === "number" ? raw : Number(raw);
    return Number.isFinite(n) ? n : raw;
  }
  if (kind === "string" || kind === "textarea" || kind === "password") {
    return raw === null || raw === undefined ? "" : String(raw);
  }
  return raw;
}

/**
 * 与后端 `PipelineConfig.default()` 一致的合并结果，用于新建知识库时尚无 kb_id 时的表单初值。
 */
export const DEFAULT_MERGED_PIPELINE: Record<string, unknown> = {
  parser: {
    provider: "docling",
    enabled: true,
    version: "v1",
    parameters: {
      extract_tables: true,
      extract_images: false,
      max_num_pages: 2000,
      max_file_size: 104857600,
    },
  },
  chunking: {
    provider: "length",
    enabled: true,
    version: "v1",
    parameters: {
      chunk_size: 800,
      chunk_overlap: 120,
    },
  },
  embedding: {
    provider: "bge",
    enabled: true,
    version: "v1",
    parameters: {
      model_name: "bge-base-zh-v1.5",
      model_path: "backend/models/bge-base-zh-v1.5",
      device: "auto",
      batch_size: 16,
      max_length: 512,
      normalize: true,
      query_instruction: "为这个句子生成表示以用于检索相关文章：",
      passage_instruction: "",
    },
  },
  indexing: {
    provider: "pgvector",
    enabled: true,
    version: "v1",
    parameters: {
      table_name_template: "kb_{tenant_id}_{kb_id}_embeddings",
      metric_type: "COSINE",
      multi_vector_enabled: false,
      ann_index_enabled: false,
      pgvector_host: "",
      pgvector_port: 5432,
      pgvector_user: "",
      pgvector_password: "",
      pgvector_database: "",
      pgvector_schema: "",
    },
  },
  retrieval: {
    provider: "vector",
    enabled: true,
    version: "v1",
    parameters: {
      top_k: 5,
      score_threshold: 0,
      query_rewriter: "noop",
      multi_query_per_top_k: 12,
      llm_rewrite_max_queries: 4,
      llm_rewrite_min_chars: 80,
      context_compressor: "noop",
      compress_max_chunks: 8,
    },
  },
  rerank: {
    provider: "noop",
    enabled: false,
    version: "v1",
    parameters: {},
  },
};

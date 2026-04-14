/** 与后端 MODULE_NAMES 一致 */
export const CONFIG_MODULES = [
  "parser",
  "chunking",
  "embedding",
  "indexing",
  "retrieval",
  "rerank",
] as const;

export type ConfigModule = (typeof CONFIG_MODULES)[number];

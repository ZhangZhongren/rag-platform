import { defineStore } from "pinia";
import { ref, watch } from "vue";
import * as api from "@/api";

export const useScopeStore = defineStore("scope", () => {
  const kbId = ref(localStorage.getItem("rag_admin_kb") ?? "");

  watch(kbId, (v) => {
    if (v) localStorage.setItem("rag_admin_kb", v);
    else localStorage.removeItem("rag_admin_kb");
  });

  async function loadKnowledgeBases() {
    return api.listKnowledgeBases();
  }

  return { kbId, loadKnowledgeBases };
});

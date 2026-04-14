import { computed, ref } from "vue";
import { defineStore } from "pinia";
import * as api from "@/api";
import type { AuthUser } from "@/api";

const TOKEN_KEY = "rag_access_token";

export const useAuthStore = defineStore("auth", () => {
  const token = ref(localStorage.getItem(TOKEN_KEY) ?? "");
  const user = ref<AuthUser | null>(null);

  const isAdmin = computed(() => user.value?.role === "admin");

  function setToken(accessToken: string) {
    token.value = accessToken;
    localStorage.setItem(TOKEN_KEY, accessToken);
  }

  function logout() {
    token.value = "";
    user.value = null;
    localStorage.removeItem(TOKEN_KEY);
  }

  async function fetchMe() {
    if (!token.value) {
      user.value = null;
      return;
    }
    user.value = await api.getMe();
  }

  return { token, user, isAdmin, setToken, logout, fetchMe };
});

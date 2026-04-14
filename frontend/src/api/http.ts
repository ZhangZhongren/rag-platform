import axios from "axios";
import { ElMessage } from "element-plus";

const http = axios.create({
  baseURL: "",
  timeout: 120000,
});

http.interceptors.request.use((config) => {
  const url = config.url ?? "";
  if (url.includes("/auth/login")) {
    return config;
  }
  const t = localStorage.getItem("rag_access_token");
  if (t) {
    config.headers.Authorization = `Bearer ${t}`;
  }
  return config;
});

http.interceptors.response.use(
  (r) => r,
  (err) => {
    const status = err.response?.status;
    const reqUrl = err.config?.url ?? "";
    if (status === 401 && !reqUrl.includes("/auth/login")) {
      localStorage.removeItem("rag_access_token");
      if (!window.location.pathname.endsWith("/login")) {
        const base = import.meta.env.BASE_URL || "/";
        window.location.href = new URL("login", `${window.location.origin}${base}`).pathname;
      }
    }
    const d = err.response?.data?.detail;
    let msg: string;
    if (typeof d === "string") msg = d;
    else if (Array.isArray(d)) msg = d.map((x: { msg?: string }) => x.msg ?? JSON.stringify(x)).join("; ");
    else msg = err.message ?? "请求失败";
    if (status !== 401 || reqUrl.includes("/auth/login")) {
      ElMessage.error(msg);
    }
    return Promise.reject(err);
  }
);

export default http;

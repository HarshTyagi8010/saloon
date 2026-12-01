const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface UserInfo {
  id: number;
  name: string;
  email: string;
  role: "customer" | "admin" | "staff";
  is_active?: boolean;
}

export interface ServiceOption {
  id: string;
  label: string;
  color?: string;
  gender?: string;
}

export interface ServiceDefinition {
  id: string;
  name: string;
  description: string;
  genders: string[];
  options: ServiceOption[];
}

export interface GenerationResult {
  id: number | string;
  service: string;
  provider?: string;
  status: "queued" | "running" | "done" | "failed";
  output_path?: string;
  image_data?: string;
  image_base64?: string;
  prompt_text?: string;
  error?: string;
  error_code?: "QUOTA_EXCEEDED" | "GENERATION_FAILED" | string;
  message?: string;
}

export interface JobDetails {
  id: number | string;
  gender: string;
  services: string[];
  status: "queued" | "running" | "done" | "failed";
  consent_at: string;
  created_at: string;
  generations: GenerationResult[];
}

export function getAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("glow_token");
}

export function setAuthToken(token: string): void {
  if (typeof window !== "undefined") {
    localStorage.setItem("glow_token", token);
  }
}

export function clearAuthToken(): void {
  if (typeof window !== "undefined") {
    localStorage.removeItem("glow_token");
    localStorage.removeItem("glow_user");
  }
}

export function getStoredUser(): UserInfo | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem("glow_user");
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

export function setStoredUser(user: UserInfo): void {
  if (typeof window !== "undefined") {
    localStorage.setItem("glow_user", JSON.stringify(user));
  }
}

async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const token = getAuthToken();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let errDetail = { code: "REQUEST_FAILED", message: `HTTP Error ${res.status}` };
    try {
      const body = await res.json();
      if (body.code && body.message) errDetail = body;
      else if (body.detail) {
        if (typeof body.detail === "object") errDetail = body.detail;
        else errDetail.message = String(body.detail);
      }
    } catch {}
    throw new Error(errDetail.message || "An error occurred");
  }

  return res.json() as Promise<T>;
}

export async function login(email: string, password: string): Promise<{ access_token: string; user: UserInfo }> {
  const data = await request<{ access_token: string; user: UserInfo }>("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  setAuthToken(data.access_token);
  setStoredUser(data.user);
  return data;
}

export async function register(name: string, email: string, password: string): Promise<{ access_token: string; user: UserInfo }> {
  const data = await request<{ access_token: string; user: UserInfo }>("/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, email, password }),
  });
  setAuthToken(data.access_token);
  setStoredUser(data.user);
  return data;
}

export async function ensureCustomerSession(): Promise<string> {
  let token = getAuthToken();
  if (token) {
    try {
      const res = await fetch(`${API_BASE}/auth/me`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        return token;
      }
    } catch {}
    clearAuthToken();
  }

  // Automatically create a local try-on guest account
  const rand = Math.floor(Math.random() * 1000000);
  const email = `guest_${rand}@glow.local`;
  const res = await register("Guest Client", email, "glowguest123");
  return res.access_token;
}

export async function getServices(): Promise<ServiceDefinition[]> {
  return request<ServiceDefinition[]>("/services");
}

export async function submitJob(formData: FormData): Promise<{ id: number; status: string; services: string[] }> {
  await ensureCustomerSession();
  try {
    return await request<{ id: number; status: string; services: string[] }>("/jobs", {
      method: "POST",
      body: formData,
    });
  } catch (err: any) {
    if (
      err?.message === "Authentication required" ||
      err?.message?.includes("AUTH_REQUIRED") ||
      err?.message?.includes("401")
    ) {
      clearAuthToken();
      await ensureCustomerSession();
      return await request<{ id: number; status: string; services: string[] }>("/jobs", {
        method: "POST",
        body: formData,
      });
    }
    throw err;
  }
}

export async function getJob(jobId: number): Promise<JobDetails> {
  return request<JobDetails>(`/jobs/${jobId}`);
}

export async function getJobResults(jobId: number): Promise<GenerationResult[]> {
  return request<GenerationResult[]>(`/jobs/${jobId}/results`);
}

// Admin APIs
export async function getAdminStats() {
  return request<{
    jobs_today: number;
    total_jobs: number;
    success_rate: number;
    provider_usage: Array<{ provider: string; count: number; estimated_cost: number }>;
    leads_by_status: { new: number; contacted: number; converted: number; lost: number };
  }>("/admin/stats");
}

export async function getAdminLeads() {
  return request<Array<{
    id: number;
    name: string;
    phone: string;
    email: string;
    source: string;
    status: "new" | "contacted" | "converted" | "lost";
    owner_id: number | null;
    notes: string;
    created_at: string;
  }>>("/admin/leads");
}

export async function updateLead(id: number, data: any) {
  return request(`/admin/leads/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export async function createLead(data: any) {
  return request("/admin/leads", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export async function deleteLead(id: number) {
  return request(`/admin/leads/${id}`, { method: "DELETE" });
}

export async function getAdminCustomers(query?: string) {
  const q = query ? `?q=${encodeURIComponent(query)}` : "";
  return request<Array<{
    id: number;
    user_id: number;
    name: string;
    email: string;
    phone: string;
    notes: string;
    created_at: string;
  }>>(`/admin/customers${q}`);
}

export async function getAdminUsers() {
  return request<Array<{
    id: number;
    name: string;
    email: string;
    role: string;
    is_active: boolean;
    created_at: string;
  }>>("/admin/users");
}

export async function updateUser(id: number, data: any) {
  return request(`/admin/users/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export async function getAdminProviders() {
  return request<Array<{
    id: number;
    provider: string;
    label: string;
    is_enabled: boolean;
    last_checked_at: string | null;
  }>>("/admin/providers");
}

export async function updateProvider(id: number, data: { is_enabled?: boolean; label?: string }) {
  return request(`/admin/providers/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export async function getAdminUsage() {
  return request<Array<{
    id: number;
    user_id: number;
    user_name: string;
    job_id: number;
    provider: string;
    units: number;
    cost_estimate: number;
    created_at: string;
  }>>("/admin/usage");
}

export async function getAdminJobs() {
  return request<Array<{
    id: number;
    user_id: number;
    gender: string;
    status: string;
    services: string[];
    consent_at: string;
    created_at: string;
    generations: Array<{
      id: number;
      service: string;
      provider: string;
      prompt: string;
      status: string;
      error: string;
      output_path: string;
    }>;
  }>>("/admin/jobs");
}

export async function triggerRetentionCleanup() {
  return request<{ ok: boolean; cleaned_photos: number }>("/admin/retention/cleanup", { method: "POST" });
}

export function getImageUrl(path: string): string {
  if (!path) return "";
  if (path.startsWith("http")) return path;
  return `${API_BASE}${path}`;
}

export async function fetchAuthenticatedImageBlob(path: string): Promise<string> {
  if (!path) return "";
  const token = getAuthToken();
  const url = path.startsWith("http") ? path : `${API_BASE}${path}`;
  const res = await fetch(url, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) throw new Error("Failed to load authenticated image");
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}


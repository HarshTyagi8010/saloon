"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  clearAuthToken,
  getAdminCustomers,
  getAdminJobs,
  getAdminLeads,
  getAdminProviders,
  getAdminStats,
  getAdminUsage,
  getAdminUsers,
  getStoredUser,
  login,
  triggerRetentionCleanup,
  updateLead,
  updateProvider,
  updateUser,
} from "@/lib/api";

type TabType = "dashboard" | "leads" | "customers" | "users" | "providers" | "usage" | "jobs";

export default function AdminDashboard() {
  const [activeTab, setActiveTab] = useState<TabType>("dashboard");
  const [currentUser, setCurrentUser] = useState<any>(null);
  const [authError, setAuthError] = useState<string | null>(null);

  // Login form state
  const [adminEmail, setAdminEmail] = useState("admin@glow.local");
  const [adminPass, setAdminPass] = useState("admin123");
  const [isLoggingIn, setIsLoggingIn] = useState(false);

  // Data states
  const [stats, setStats] = useState<any>(null);
  const [leads, setLeads] = useState<any[]>([]);
  const [customers, setCustomers] = useState<any[]>([]);
  const [customerSearch, setCustomerSearch] = useState("");
  const [users, setUsers] = useState<any[]>([]);
  const [providers, setProviders] = useState<any[]>([]);
  const [usage, setUsage] = useState<any[]>([]);
  const [jobs, setJobs] = useState<any[]>([]);
  const [refreshNotice, setRefreshNotice] = useState<string | null>(null);

  // Check auth and fetch initial data
  useEffect(() => {
    const user = getStoredUser();
    if (user && (user.role === "admin" || user.role === "staff")) {
      setCurrentUser(user);
      loadAllData();
    } else {
      // Attempt auto-login with local seed admin for smooth dev experience
      setIsLoggingIn(true);
      login("admin@glow.local", "admin123")
        .then((res) => {
          setCurrentUser(res.user);
          loadAllData();
        })
        .catch(() => {
          // Stay on login screen if seed credentials fail
        })
        .finally(() => setIsLoggingIn(false));
    }
  }, []);

  async function loadAllData() {
    try {
      const [s, l, c, u, p, usg, j] = await Promise.all([
        getAdminStats().catch(() => null),
        getAdminLeads().catch(() => []),
        getAdminCustomers().catch(() => []),
        getAdminUsers().catch(() => []),
        getAdminProviders().catch(() => []),
        getAdminUsage().catch(() => []),
        getAdminJobs().catch(() => []),
      ]);
      setStats(s);
      setLeads(l);
      setCustomers(c);
      setUsers(u);
      setProviders(p);
      setUsage(usg);
      setJobs(j);
    } catch (err: any) {
      console.warn("Error loading admin data:", err);
    }
  }

  async function handleAdminLogin(e: React.FormEvent) {
    e.preventDefault();
    setIsLoggingIn(true);
    setAuthError(null);
    try {
      const res = await login(adminEmail, adminPass);
      if (res.user.role !== "admin" && res.user.role !== "staff") {
        throw new Error("Access restricted to admin and staff accounts.");
      }
      setCurrentUser(res.user);
      await loadAllData();
    } catch (err: any) {
      setAuthError(err.message || "Failed to log in.");
    } finally {
      setIsLoggingIn(false);
    }
  }

  function handleLogout() {
    clearAuthToken();
    setCurrentUser(null);
  }

  async function handleLeadStatusChange(leadId: number, newStatus: string) {
    try {
      await updateLead(leadId, { status: newStatus });
      setLeads((prev) =>
        prev.map((l) => (l.id === leadId ? { ...l, status: newStatus } : l))
      );
      showNotice(`Lead status updated to ${newStatus}`);
    } catch (err: any) {
      alert("Failed to update lead: " + err.message);
    }
  }

  async function handleProviderToggle(provId: number, currentEnabled: boolean) {
    try {
      const updated = await updateProvider(provId, { is_enabled: !currentEnabled });
      setProviders((prev) =>
        prev.map((p) => (p.id === provId ? { ...p, is_enabled: !currentEnabled, last_checked_at: new Date().toISOString() } : p))
      );
      showNotice("Provider status updated");
    } catch (err: any) {
      alert("Failed to toggle provider: " + err.message);
    }
  }

  async function handleUserToggleActive(userId: number, currentActive: boolean) {
    try {
      await updateUser(userId, { is_active: !currentActive });
      setUsers((prev) =>
        prev.map((u) => (u.id === userId ? { ...u, is_active: !currentActive } : u))
      );
      showNotice("User status updated");
    } catch (err: any) {
      alert("Failed to update user: " + err.message);
    }
  }

  async function handleRunCleanup() {
    try {
      const res = await triggerRetentionCleanup();
      showNotice(`Retention cleanup completed. Cleaned ${res.cleaned_photos} expired photos.`);
    } catch (err: any) {
      alert("Cleanup failed: " + err.message);
    }
  }

  function showNotice(msg: string) {
    setRefreshNotice(msg);
    setTimeout(() => setRefreshNotice(null), 3000);
  }

  // Filter customers by search
  const filteredCustomers = customers.filter(
    (c) =>
      c.name?.toLowerCase().includes(customerSearch.toLowerCase()) ||
      c.email?.toLowerCase().includes(customerSearch.toLowerCase()) ||
      c.phone?.toLowerCase().includes(customerSearch.toLowerCase())
  );

  // If not logged in as admin/staff
  if (!currentUser) {
    return (
      <main className="wrap flex items-center justify-center min-h-screen py-10">
        <div className="glass max-w-md w-full p-8 text-ink">
          <div className="flex justify-between items-center mb-6">
            <h1 className="text-2xl font-serif font-bold text-ink">Glow CRM Portal</h1>
            <Link href="/" className="text-xs text-rose hover:underline font-semibold">
              &larr; Try-On
            </Link>
          </div>
          <p className="text-xs text-muted mb-4">
            Sign in with an administrative or staff account to manage beauty leads, customers, and AI
            providers.
          </p>

          {authError && (
            <div className="p-3 mb-4 bg-rose/15 border border-rose/30 text-rose text-xs">
              {authError}
            </div>
          )}

          <form onSubmit={handleAdminLogin} className="flex flex-col gap-4">
            <div>
              <label className="text-xs font-semibold block mb-1">Email</label>
              <input
                type="text"
                value={adminEmail}
                onChange={(e) => setAdminEmail(e.target.value)}
                className="w-full text-sm p-2 bg-white/80 border border-ink/20 focus:outline-none"
                required
              />
            </div>
            <div>
              <label className="text-xs font-semibold block mb-1">Password</label>
              <input
                type="password"
                value={adminPass}
                onChange={(e) => setAdminPass(e.target.value)}
                className="w-full text-sm p-2 bg-white/80 border border-ink/20 focus:outline-none"
                required
              />
            </div>
            <button
              type="submit"
              disabled={isLoggingIn}
              className="py-2.5 bg-ink text-white font-semibold text-xs chamfer-sm hover:bg-ink/90 cursor-pointer mt-2"
            >
              {isLoggingIn ? "Authenticating…" : "Sign In to Admin CRM"}
            </button>
          </form>
          <div className="mt-4 pt-4 border-t border-ink/10 text-[11px] text-muted">
            Default credentials: <code className="text-ink">admin@glow.local / admin123</code>
          </div>
        </div>
      </main>
    );
  }

  return (
    <main className="wrap py-8">
      {/* Top Header */}
      <div className="flex flex-wrap justify-between items-center gap-4 mb-8">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-3xl font-serif font-bold text-ink m-0">Glow CRM</h1>
            <span className="text-xs px-2 py-0.5 bg-rose text-white uppercase font-mono font-bold tracking-wider">
              {currentUser.role}
            </span>
          </div>
          <p className="text-xs text-muted mt-1">
            Signed in as {currentUser.name} ({currentUser.email})
          </p>
        </div>

        <div className="flex gap-2">
          <button
            type="button"
            onClick={handleRunCleanup}
            title="Clean photos exceeding 24h retention"
            className="px-3 py-1.5 bg-paper border border-ink/30 text-ink text-xs font-semibold chamfer-sm hover:bg-white"
          >
            Run Retention Cleanup
          </button>
          <Link
            href="/"
            className="px-3 py-1.5 bg-ink text-white text-xs font-semibold chamfer-sm hover:bg-ink/90"
          >
            Customer Try-On &rarr;
          </Link>
          <button
            type="button"
            onClick={handleLogout}
            className="px-3 py-1.5 border border-rose/40 text-rose text-xs font-semibold chamfer-sm hover:bg-rose/10"
          >
            Sign Out
          </button>
        </div>
      </div>

      {refreshNotice && (
        <div className="p-3 mb-6 bg-gold/20 border border-gold/40 text-ink text-xs font-medium">
          {refreshNotice}
        </div>
      )}

      {/* Tabs */}
      <div className="tabs mb-6">
        {[
          ["dashboard", "Dashboard"],
          ["leads", "Leads Kanban"],
          ["customers", "Customers"],
          ["users", "Users & Roles"],
          ["providers", "Providers"],
          ["usage", "Usage & Costs"],
          ["jobs", "Jobs Log"],
        ].map(([id, label]) => (
          <button
            key={id}
            className={`tab ${activeTab === id ? "active" : ""}`}
            onClick={() => setActiveTab(id as TabType)}
          >
            {label}
          </button>
        ))}
      </div>

      {/* TAB 1: DASHBOARD */}
      {activeTab === "dashboard" && (
        <section>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
            <article className="glass card min-h-0 p-5">
              <span className="text-xs uppercase tracking-wider font-mono text-muted">
                Jobs Today
              </span>
              <strong className="text-3xl font-serif text-ink mt-2">
                {stats?.jobs_today ?? 0}
              </strong>
            </article>
            <article className="glass card min-h-0 p-5">
              <span className="text-xs uppercase tracking-wider font-mono text-muted">
                Success Rate
              </span>
              <strong className="text-3xl font-serif text-rose mt-2">
                {stats?.success_rate ?? 100}%
              </strong>
            </article>
            <article className="glass card min-h-0 p-5">
              <span className="text-xs uppercase tracking-wider font-mono text-muted">
                Total Generations
              </span>
              <strong className="text-3xl font-serif text-ink mt-2">
                {stats?.total_jobs ?? 0}
              </strong>
            </article>
            <article className="glass card min-h-0 p-5">
              <span className="text-xs uppercase tracking-wider font-mono text-muted">
                Total Leads
              </span>
              <strong className="text-3xl font-serif text-gold mt-2">
                {(stats?.leads_by_status?.new ?? 0) +
                  (stats?.leads_by_status?.contacted ?? 0) +
                  (stats?.leads_by_status?.converted ?? 0) +
                  (stats?.leads_by_status?.lost ?? 0)}
              </strong>
            </article>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {/* Provider Breakdown */}
            <div className="glass p-6">
              <h3 className="text-lg font-serif font-bold text-ink mb-4">
                Provider Usage & Cost Breakdown
              </h3>
              {stats?.provider_usage && stats.provider_usage.length > 0 ? (
                <div className="space-y-3">
                  {stats.provider_usage.map((p: any) => (
                    <div key={p.provider} className="p-3 bg-white/50 border border-ink/10">
                      <div className="flex justify-between items-center text-sm font-semibold capitalize mb-1">
                        <span>{p.provider}</span>
                        <span>${p.estimated_cost}</span>
                      </div>
                      <div className="text-xs text-muted flex justify-between">
                        <span>{p.count} generations</span>
                        <span>Avg $0.04/unit</span>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-muted">No usage recorded yet.</p>
              )}
            </div>

            {/* Leads Breakdown */}
            <div className="glass p-6">
              <h3 className="text-lg font-serif font-bold text-ink mb-4">Leads by Status</h3>
              <div className="grid grid-cols-2 gap-3">
                {["new", "contacted", "converted", "lost"].map((st) => (
                  <div key={st} className="p-3 bg-white/50 border border-ink/10">
                    <span className="text-xs uppercase font-mono text-muted capitalize block">
                      {st}
                    </span>
                    <strong className="text-2xl font-serif text-ink mt-1 block">
                      {stats?.leads_by_status?.[st] ?? 0}
                    </strong>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>
      )}

      {/* TAB 2: LEADS KANBAN */}
      {activeTab === "leads" && (
        <section>
          <div className="flex justify-between items-center mb-4">
            <h2 className="text-xl font-serif font-bold text-ink">Leads Kanban Pipeline</h2>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {(["new", "contacted", "converted", "lost"] as const).map((status) => {
              const columnLeads = leads.filter((l) => l.status === status);
              return (
                <div key={status} className="glass p-4 flex flex-col min-h-[450px]">
                  <div className="flex justify-between items-center mb-3 pb-2 border-b border-ink/10">
                    <h3 className="text-sm uppercase font-mono font-bold tracking-wider text-ink capitalize">
                      {status}
                    </h3>
                    <span className="text-xs px-2 py-0.5 bg-ink/10 font-bold">
                      {columnLeads.length}
                    </span>
                  </div>

                  <div className="space-y-3 flex-1 overflow-y-auto">
                    {columnLeads.map((lead) => (
                      <div
                        key={lead.id}
                        className="p-3 bg-white/70 border border-white/90 shadow-sm text-xs"
                      >
                        <strong className="text-sm font-serif block text-ink">{lead.name}</strong>
                        <div className="text-muted mt-1 space-y-0.5">
                          {lead.email && <p>&#9993; {lead.email}</p>}
                          {lead.phone && <p>&#9742; {lead.phone}</p>}
                          {lead.notes && <p className="italic mt-1 text-[11px]">&ldquo;{lead.notes}&rdquo;</p>}
                        </div>

                        {/* Status Mover Dropdown */}
                        <div className="mt-3 pt-2 border-t border-ink/10 flex justify-between items-center">
                          <span className="text-[10px] uppercase text-muted font-mono">Move to:</span>
                          <select
                            value={lead.status}
                            onChange={(e) => handleLeadStatusChange(lead.id, e.target.value)}
                            className="text-[11px] p-1 bg-white border border-ink/20 focus:outline-none"
                          >
                            <option value="new">New</option>
                            <option value="contacted">Contacted</option>
                            <option value="converted">Converted</option>
                            <option value="lost">Lost</option>
                          </select>
                        </div>
                      </div>
                    ))}
                    {columnLeads.length === 0 && (
                      <div className="text-center py-10 text-muted/60 text-xs italic">
                        No leads in this stage
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* TAB 3: CUSTOMERS */}
      {activeTab === "customers" && (
        <section className="glass p-6">
          <div className="flex flex-wrap justify-between items-center gap-4 mb-6">
            <h2 className="text-xl font-serif font-bold text-ink">Customer Directory</h2>
            <input
              type="text"
              placeholder="Search by name, email, phone…"
              value={customerSearch}
              onChange={(e) => setCustomerSearch(e.target.value)}
              className="text-xs p-2 bg-white/80 border border-ink/20 min-w-[260px] focus:outline-none"
            />
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-ink/20 pb-2 text-muted font-mono uppercase text-[11px]">
                  <th className="py-2">Customer</th>
                  <th className="py-2">Email</th>
                  <th className="py-2">Phone</th>
                  <th className="py-2">Notes</th>
                  <th className="py-2">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink/10">
                {filteredCustomers.map((c) => (
                  <tr key={c.id} className="hover:bg-white/40">
                    <td className="py-2.5 font-semibold text-ink">{c.name || "Customer"}</td>
                    <td className="py-2.5 text-muted">{c.email}</td>
                    <td className="py-2.5 text-muted">{c.phone || "—"}</td>
                    <td className="py-2.5 text-muted max-w-[240px] truncate">{c.notes || "—"}</td>
                    <td className="py-2.5 text-muted font-mono">
                      {new Date(c.created_at).toLocaleDateString()}
                    </td>
                  </tr>
                ))}
                {filteredCustomers.length === 0 && (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-muted">
                      No matching customers found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* TAB 4: USERS & ROLES */}
      {activeTab === "users" && (
        <section className="glass p-6">
          <h2 className="text-xl font-serif font-bold text-ink mb-4">User Accounts & Roles</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-ink/20 text-muted font-mono uppercase text-[11px]">
                  <th className="py-2">ID</th>
                  <th className="py-2">Name</th>
                  <th className="py-2">Email</th>
                  <th className="py-2">Role</th>
                  <th className="py-2">Active</th>
                  <th className="py-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink/10">
                {users.map((u) => (
                  <tr key={u.id} className="hover:bg-white/40">
                    <td className="py-2.5 font-mono text-muted">{u.id}</td>
                    <td className="py-2.5 font-semibold text-ink">{u.name}</td>
                    <td className="py-2.5 text-muted">{u.email}</td>
                    <td className="py-2.5">
                      <span className="px-2 py-0.5 font-mono uppercase text-[10px] bg-ink/10 font-bold">
                        {u.role}
                      </span>
                    </td>
                    <td className="py-2.5">
                      <span
                        className={`px-2 py-0.5 font-mono uppercase text-[10px] ${
                          u.is_active ? "bg-green-100 text-green-800" : "bg-red-100 text-red-800"
                        }`}
                      >
                        {u.is_active ? "Active" : "Disabled"}
                      </span>
                    </td>
                    <td className="py-2.5">
                      <button
                        type="button"
                        onClick={() => handleUserToggleActive(u.id, u.is_active)}
                        className="text-[11px] underline text-rose font-medium cursor-pointer"
                      >
                        {u.is_active ? "Deactivate" : "Activate"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* TAB 5: PROVIDERS */}
      {activeTab === "providers" && (
        <section className="glass p-6">
          <h2 className="text-xl font-serif font-bold text-ink mb-2">Image Provider Adapters</h2>
          <p className="text-xs text-muted mb-6">
            Secrets are configured only via server environment variables. The CRM displays and
            manages operational health and fallback availability.
          </p>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {providers.map((p) => (
              <div key={p.id} className="glass p-5 border border-white/80 flex flex-col justify-between">
                <div>
                  <div className="flex justify-between items-start mb-2">
                    <h3 className="text-base font-serif font-bold text-ink">{p.label}</h3>
                    <span
                      className={`text-[10px] font-mono px-2 py-0.5 uppercase font-bold ${
                        p.is_enabled ? "bg-emerald-100 text-emerald-800" : "bg-gray-200 text-gray-700"
                      }`}
                    >
                      {p.is_enabled ? "Enabled" : "Disabled"}
                    </span>
                  </div>
                  <p className="text-xs text-muted font-mono mb-4">Adapter: {p.provider}</p>
                  <p className="text-[11px] text-muted mb-4">
                    Last Health Check:{" "}
                    {p.last_checked_at
                      ? new Date(p.last_checked_at).toLocaleString()
                      : "Never"}
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => handleProviderToggle(p.id, p.is_enabled)}
                  className={`py-2 text-xs font-semibold chamfer-sm cursor-pointer ${
                    p.is_enabled
                      ? "bg-rose/10 text-rose hover:bg-rose/20"
                      : "bg-ink text-white hover:bg-ink/90"
                  }`}
                >
                  {p.is_enabled ? "Disable Provider" : "Enable Provider"}
                </button>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* TAB 6: USAGE */}
      {activeTab === "usage" && (
        <section className="glass p-6">
          <h2 className="text-xl font-serif font-bold text-ink mb-4">AI Usage & Cost Log</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-ink/20 text-muted font-mono uppercase text-[11px]">
                  <th className="py-2">Log ID</th>
                  <th className="py-2">User</th>
                  <th className="py-2">Job ID</th>
                  <th className="py-2">Provider</th>
                  <th className="py-2">Units</th>
                  <th className="py-2">Cost ($)</th>
                  <th className="py-2">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink/10">
                {usage.map((u) => (
                  <tr key={u.id} className="hover:bg-white/40">
                    <td className="py-2 font-mono text-muted">{u.id}</td>
                    <td className="py-2 font-semibold text-ink">{u.user_name}</td>
                    <td className="py-2 font-mono">#{u.job_id}</td>
                    <td className="py-2 font-mono uppercase">{u.provider}</td>
                    <td className="py-2">{u.units}</td>
                    <td className="py-2 font-semibold text-emerald-800">${u.cost_estimate}</td>
                    <td className="py-2 font-mono text-muted">
                      {new Date(u.created_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
                {usage.length === 0 && (
                  <tr>
                    <td colSpan={7} className="py-8 text-center text-muted">
                      No usage logs recorded yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* TAB 7: JOBS AUDIT LOG */}
      {activeTab === "jobs" && (
        <section className="glass p-6">
          <h2 className="text-xl font-serif font-bold text-ink mb-4">Generation Jobs & Prompts</h2>
          <div className="space-y-4">
            {jobs.map((j) => (
              <div key={j.id} className="p-4 bg-white/70 border border-white/90 text-xs">
                <div className="flex flex-wrap justify-between items-center gap-2 mb-2 pb-2 border-b border-ink/10">
                  <div>
                    <strong className="text-sm font-serif text-ink">Job #{j.id}</strong>
                    <span className="ml-2 text-muted uppercase font-mono text-[10px]">
                      {j.gender} &bull; {new Date(j.created_at).toLocaleString()}
                    </span>
                  </div>
                  <span
                    className={`px-2 py-0.5 font-mono uppercase text-[10px] font-bold ${
                      j.status === "done"
                        ? "bg-emerald-100 text-emerald-800"
                        : j.status === "failed"
                        ? "bg-red-100 text-red-800"
                        : "bg-gold/20 text-ink"
                    }`}
                  >
                    {j.status}
                  </span>
                </div>

                <div className="space-y-2 mt-3">
                  {j.generations?.map((g: any) => (
                    <div key={g.id} className="p-2.5 bg-paper/70 border border-ink/10">
                      <div className="flex justify-between items-center text-xs mb-1">
                        <strong className="capitalize text-ink">{g.service}</strong>
                        <span className="font-mono text-[11px] text-muted">
                          Provider: {g.provider || "Pending"} &bull; Status: {g.status}
                        </span>
                      </div>
                      <p className="font-mono text-[11px] text-muted bg-white/60 p-2 select-text leading-relaxed mt-1">
                        {g.prompt}
                      </p>
                      {g.error && <p className="text-rose text-[11px] mt-1 font-semibold">{g.error}</p>}
                    </div>
                  ))}
                </div>
              </div>
            ))}
            {jobs.length === 0 && (
              <div className="text-center py-10 text-muted">No jobs recorded yet.</div>
            )}
          </div>
        </section>
      )}
    </main>
  );
}

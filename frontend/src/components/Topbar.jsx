import { useLocation } from "react-router-dom";

import { useAuth } from "../hooks/useAuth";
import { NAV_ITEMS, ROLE_LABELS } from "../lib/constants";
import { initials } from "../lib/format";
import Icon from "./Icon";

function currentTitle(pathname, visibleItems) {
  if (pathname.startsWith("/workflows/")) return "Workflow timeline";
  const match = visibleItems.find((item) =>
    item.end ? pathname === item.to : pathname.startsWith(item.to),
  );
  return match?.label ?? "HR Workflow";
}

export default function Topbar({ onMenu }) {
  const { pathname } = useLocation();
  const { user, logout } = useAuth();
  const visibleItems = NAV_ITEMS.filter(
    (item) => !item.roles || (user?.role && item.roles.includes(user.role)),
  );

  return (
    <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
      <div className="flex items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <button
            type="button"
            className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden"
            onClick={onMenu}
            aria-label="Open navigation"
          >
            <Icon name="menu" />
          </button>
          <div>
            <p className="text-sm font-semibold text-slate-900">
              {currentTitle(pathname, visibleItems)}
            </p>
            <p className="text-xs text-slate-500">
              Approval-gated HR automation
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="hidden text-right sm:block">
            <p className="text-sm font-semibold text-slate-800">
              {user?.full_name}
            </p>
            <p className="text-xs text-slate-500">
              {ROLE_LABELS[user?.role] ?? user?.role}
            </p>
          </div>
          <span className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-100 text-sm font-bold text-brand-700">
            {initials(user?.full_name)}
          </span>
          <button
            type="button"
            className="btn-ghost"
            onClick={logout}
            title="Sign out"
          >
            <Icon name="logout" className="h-5 w-5" />
            <span className="hidden sm:inline">Sign out</span>
          </button>
        </div>
      </div>
    </header>
  );
}

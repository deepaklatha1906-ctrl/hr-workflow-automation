import { NavLink } from "react-router-dom";

import { APP_NAME, NAV_ITEMS } from "../lib/constants";
import { useAuth } from "../hooks/useAuth";
import Icon from "./Icon";

function NavItem({ item, onNavigate }) {
  return (
    <NavLink
      to={item.to}
      end={item.end}
      onClick={onNavigate}
      className={({ isActive }) =>
        [
          "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
          isActive
            ? "bg-brand-600 text-white shadow-sm"
            : "text-slate-300 hover:bg-slate-800 hover:text-white",
        ].join(" ")
      }
    >
      <Icon name={item.icon} className="h-5 w-5 shrink-0" />
      <span>{item.label}</span>
    </NavLink>
  );
}

export default function Sidebar({ open, onClose }) {
  const { user } = useAuth();
  const visibleItems = NAV_ITEMS.filter(
    (item) => !item.roles || (user?.role && item.roles.includes(user.role)),
  );
  return (
    <>
      <div
        className={`fixed inset-0 z-30 bg-slate-900/50 lg:hidden ${
          open ? "block" : "hidden"
        }`}
        aria-hidden="true"
        onClick={onClose}
      />
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-72 flex-col bg-slate-900 transition-transform lg:sticky lg:top-0 lg:h-screen lg:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between px-5 py-5">
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-500 text-sm font-black text-white">
              HR
            </span>
            <div>
              <p className="text-sm font-semibold text-white">{APP_NAME}</p>
              <p className="text-xs text-slate-400">Human-in-the-loop</p>
            </div>
          </div>
          <button
            type="button"
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
            onClick={onClose}
            aria-label="Close navigation"
          >
            <Icon name="close" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3">
          {visibleItems.map((item) => (
            <NavItem key={item.to} item={item} onNavigate={onClose} />
          ))}
        </nav>

        <div className="border-t border-slate-800 px-5 py-4">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            Build status
          </p>
          <p className="mt-2 text-xs text-slate-400">
            P7 complete: HR Operations, declarative handoffs, the offline
            evaluation harness and the audit trail. All four agents are live.
          </p>
        </div>
      </aside>
    </>
  );
}

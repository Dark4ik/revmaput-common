/* BoardUI DashboardSidebar, adapted to the portal's flat navigation and React Router.
 * The floating surface and selected navigation row styles come from BoardUI.
 * See ../../BOARDUI-LICENSE.txt.
 */
import type { ComponentType, ReactNode } from "react";
import { Link } from "react-router";
import { cx } from "@/utils/cx";

type IconComponent = ComponentType<{ className?: string; "aria-hidden"?: boolean | "true" | "false" }>;

export interface DashboardNavItem {
  key: string;
  label: string;
  icon: IconComponent;
  href: string;
}

export function DashboardSidebar({
  items, selected, current = "page", brand, className,
}: {
  items: readonly DashboardNavItem[];
  selected: string;
  current?: "page" | "location";
  brand: ReactNode;
  className?: string;
}) {
  return (
    <aside className={cx(
      "flex h-full w-[260px] shrink-0 flex-col overflow-y-auto rounded-3xl border border-border-button-white bg-background-secondary-default p-[5px] shadow-sidebar",
      className,
    )}>
      <div className="flex min-h-0 flex-col gap-5 px-1.5 pt-1.5">
        {brand}
        <nav className="flex w-full flex-col gap-1" aria-label="Разделы сервиса">
          {items.map(({ key, label, icon: Icon, href }) => {
            const isSelected = selected === key;
            return (
              <Link
                key={key}
                to={href}
                aria-current={isSelected ? current : undefined}
                className={cx(
                  "flex w-full items-center justify-between overflow-hidden rounded-2lg p-2",
                  "transition-[background-color] duration-300 ease-in-out",
                  isSelected
                    ? "bg-linear-to-b from-accent-500 to-accent-600 shadow-nav-selected"
                    : "hover:bg-background-secondary-hover",
                )}
              >
                <span className="flex min-w-0 items-center gap-2">
                  <Icon className={cx("size-5 shrink-0", isSelected ? "text-white" : "text-foreground-icon-secondary")} aria-hidden />
                  <span className={cx("text-body-medium whitespace-nowrap", isSelected ? "text-white" : "text-text-secondary")}>
                    {label}
                  </span>
                </span>
              </Link>
            );
          })}
        </nav>
      </div>
    </aside>
  );
}

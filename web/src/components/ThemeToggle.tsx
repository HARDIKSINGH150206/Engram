import { Moon, Sun } from "lucide-react";
import { useTheme } from "../lib/theme";
import { cx } from "../lib/cx";

export function ThemeToggle({ className }: { className?: string }) {
  const [theme, setTheme] = useTheme();
  const next = theme === "dark" ? "light" : "dark";
  return (
    <button
      type="button"
      onClick={() => setTheme(next)}
      aria-label={`Switch to ${next} theme`}
      title={`Switch to ${next} theme`}
      className={cx(
        "inline-flex size-9 items-center justify-center rounded-control text-muted transition-soft hover:bg-hover hover:text-fg-strong active:bg-raised",
        className,
      )}
    >
      {theme === "dark" ? <Sun className="size-4" strokeWidth={1.5} /> : <Moon className="size-4" strokeWidth={1.5} />}
    </button>
  );
}

import type { ButtonHTMLAttributes } from "react";

type Variant = "primary" | "secondary" | "ghost";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-brand text-on-brand hover:bg-brand-soft active:bg-ink font-medium",
  secondary: "border border-line-strong bg-paper text-ink-soft hover:border-ink-soft active:bg-dune",
  ghost: "text-ink-soft hover:bg-dune/50 active:bg-dune",
};

export function Button({
  variant = "secondary",
  className = "",
  type = "button",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      type={type}
      className={`press inline-flex h-ctl items-center gap-1.5 rounded-control px-3 text-label transition-[color,background-color,border-color,scale] duration-150 ease-out active:scale-[0.97] active:duration-(--dur-instant) disabled:cursor-not-allowed disabled:active:scale-100 disabled:opacity-50 ${VARIANTS[variant]} ${className}`}
      {...props}
    />
  );
}

/** Square icon-only button. `label` is required so it is never unnamed for screen readers. */
export function IconButton({
  label,
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { label: string }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={`press inline-flex size-ctl items-center justify-center rounded-control text-muted transition-[color,background-color,scale] duration-150 ease-out hover:bg-dune hover:text-ink-soft active:scale-[0.94] active:bg-dune active:duration-(--dur-instant) ${className}`}
      {...props}
    />
  );
}

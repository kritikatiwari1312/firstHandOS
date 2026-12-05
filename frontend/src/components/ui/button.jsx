import { forwardRef } from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva } from "class-variance-authority";
import { cn } from "../../lib/utils.js";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 rounded-[10px] font-semibold transition-colors disabled:opacity-45 disabled:pointer-events-none cursor-pointer",
  {
    variants: {
      variant: {
        default: "bg-[var(--mint)] text-[#04251b] hover:brightness-110 ![color:#04251b]",
        secondary: "bg-[var(--raise)] text-[var(--text)] border border-[var(--line)] hover:border-[var(--mint)]",
        ghost: "bg-transparent text-[var(--dim)] hover:text-[var(--text)]",
        danger: "bg-[#2a0f17] text-[var(--red)] border border-[var(--red)]",
      },
      size: {
        default: "px-4 py-2.5 text-[13px]",
        sm: "px-2.5 py-1.5 text-xs",
        lg: "px-5 py-3 text-[15px] w-full",
        icon: "h-10 w-10 p-0",
      },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

export const Button = forwardRef(function Button(
  { className, variant, size, asChild = false, ...props },
  ref,
) {
  const Comp = asChild ? Slot : "button";
  return <Comp className={cn(buttonVariants({ variant, size }), className)} ref={ref} {...props} />;
});

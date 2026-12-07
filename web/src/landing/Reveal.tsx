import { motion } from "framer-motion";
import type { ReactNode } from "react";

/** Fade and 8px rise once on scroll into view; MotionConfig reducedMotion="user" disables it. */
export function Reveal({ children, delay = 0, className }: { children: ReactNode; delay?: number; className?: string }) {
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, y: 8 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-48px" }}
      transition={{ duration: 0.22, delay, ease: [0.22, 1, 0.36, 1] }}
    >
      {children}
    </motion.div>
  );
}

/** Section header on the 12-column grid: label column + heading/intro column. */
export function SectionHeading({ label, title, children }: { label: string; title: ReactNode; children?: ReactNode }) {
  return (
    <Reveal className="grid-12 mb-16 gap-y-4">
      <p className="col-span-12 font-mono text-xs text-faint uppercase md:col-span-3">{label}</p>
      <div className="col-span-12 md:col-span-9 lg:col-span-7">
        <h2 className="font-display text-xl font-semibold text-fg-strong">{title}</h2>
        {children && <p className="mt-4 text-base text-muted">{children}</p>}
      </div>
    </Reveal>
  );
}

export function Section({ id, children, className }: { id?: string; children: ReactNode; className?: string }) {
  return (
    <section id={id} className={`scroll-mt-16 border-t border-line py-30 md:py-40 ${className ?? ""}`}>
      <div className="page">{children}</div>
    </section>
  );
}
